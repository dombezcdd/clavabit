"""Короткие окна по участнику и чату. Текст сообщений не сохраняется."""
from collections import deque
import re
import unicodedata
from core.antispam import is_meaningful
from database.db import db
from database.state import state_get, state_set

RULES = {"flood":"Флуд", "repeat":"Повторы", "sticker":"Стикеры", "gif":"GIF",
         "junk":"Накрутка", "ladder":"Лесенка", "raid":"Антинабег", "dm":"Отчёты в ЛС"}
events, series, arrivals, raids = {}, {}, {}, {}
last_cleanup = 0


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS guard_strikes_v223(
            chat INTEGER, uid INTEGER, stage INTEGER, quiet_until INTEGER,
            expires INTEGER, PRIMARY KEY(chat,uid))""")


def disabled(chat):
    raw = state_get(f"guard_off:{chat}")
    if raw is None:
        return {"ladder"} if state_get("antiladder_on") == "0" else set()
    return set(raw.split()) & RULES.keys()


def save(chat, off):
    state_set(f"guard_off:{chat}", " ".join(sorted(off)))
    if "raid" in off:
        raids.pop(chat, None)
        arrivals.pop(chat, None)


def join(chat, users, now):
    if "raid" in disabled(chat):
        return False
    recent = arrivals[chat] = {u:t for u,t in arrivals.get(chat, {}).items() if now-t < 660}
    for uid in users:
        recent[uid] = now
    if raids.get(chat, 0) <= now and sum(now-t < 60 for t in recent.values()) >= 8:
        raids[chat] = now + 600
        return True
    return False


_LIST = re.compile(r"^(?:[•*+\-–]|\d{1,3}[.)])\s+\S")
_IGNORABLE = re.compile("[\\u200b-\\u200f\\u2060\\ufeff\\ufe0f]")


_MENU_COMMANDS = frozenset({
    "работать", "моя работа", "отн", "профиль", "мой профиль", "мини игры",
    "мини-игры", "помощь", "команды", "настройки", "клан", "магазин", "магазин нфт", "магазин nft", "донат", "топ",
})
_URL = re.compile(r"^(?:https?://|t\.me/|www\.)", re.I)


def repeat_key(text, reply=False):
    clean = _IGNORABLE.sub("", unicodedata.normalize("NFKC", text)).casefold()
    if not clean or clean.startswith("/") or clean in _MENU_COMMANDS:
        return None
    words = re.findall(r"[^\W_]+",clean)
    if not words:
        return hash(clean)
    # Acknowledging a message is common in a busy discussion.
    if reply and len(words)==1 and len(words[0])<=6:
        return None
    if _URL.match(clean) or "://" in clean or "t.me/" in clean or any(ch.isdigit() for ch in clean):
        return hash(" ".join(clean.split()))
    return hash(" ".join(words))


def ladder_lines(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines)<5 or sum(bool(_LIST.match(x) or _URL.match(x)) for x in lines)>=len(lines)*.8:
        return False
    return sum(len(x.split())<=2 and len(x)<=12 for x in lines)>=.8*len(lines)


def detect(chat, uid, msg, now, off):
    global last_cleanup
    if now-last_cleanup > 60:
        last_cleanup = now
        for key in list(events):
            if now-events[key][-1][0] >= 60:
                del events[key]
        with db:
            db.execute("DELETE FROM guard_strikes_v223 WHERE expires<=?", (now,))
    text = (msg.text or msg.caption or "").strip()
    kind = "sticker" if msg.sticker else "gif" if msg.animation else "other"
    short = (msg.text and not msg.reply_to_message and len(text)<=20
             and len(text.split())<=2 and not text.startswith(("/", "."))
             and not _URL.match(text) and text.casefold() not in _MENU_COMMANDS)
    old, num, start = series.get(chat, (None, 0, now))
    if not short or old != uid or now-start >= 25:
        num, start = 0, now
    series[chat] = (uid, num+1 if short else 0, start)
    # Не превращаем одну публикацию альбома в несколько нарушений.
    history = events.setdefault((chat,uid), deque(maxlen=80))
    while history and now-history[0][0] >= 60:
        history.popleft()
    if msg.media_group_id and any(e[4] == msg.media_group_id for e in history):
        return
    norm = " ".join(text.casefold().split())
    key = repeat_key(text, bool(msg.reply_to_message))
    letters = re.sub("[^а-яёa-z]", "", norm)
    junk = (len(letters)>=8 and not is_meaningful(norm) and
            (len(set(letters))<=3 or re.fullmatch(r"(.{1,3})\1{2,}",letters)
             or letters in ("йцукенгшщзхъ","фывапролджэ","ячсмитьбю","qwertyuiop","asdfghjkl","zxcvbnm")))
    history.append((now,kind,key,bool(junk),msg.media_group_id))
    burst = [e for e in history if now-e[0]<10]
    if ("raid" not in off and raids.get(chat,0)>now and uid in arrivals.get(chat,{})
            and arrivals[chat][uid] >= raids[chat]-660 and len(burst)>=4):
        return "raid"
    if kind in ("sticker","gif") and kind not in off:
        if sum(e[1]==kind for e in burst) >= (5 if kind=="sticker" else 4):
            return kind
    if "repeat" not in off and key is not None and sum(e[2]==key for e in history)>=3:
        return "repeat"
    if "junk" not in off and junk and sum(e[3] and now-e[0]<30 for e in history)>=3:
        return "junk"
    if "flood" not in off and len(burst)>=7:
        return "flood"
    if "ladder" not in off and msg.text:
        if (short and num+1 >= 5) or ladder_lines(text):
            return "ladder"


def next_stage(chat, uid, now):
    row = db.execute("SELECT * FROM guard_strikes_v223 WHERE chat=? AND uid=?", (chat,uid)).fetchone()
    if not row or now >= row["expires"]:
        return 1
    if now < row["quiet_until"]:
        return 0
    return min(3, row["stage"]+1)


def record(chat, uid, stage, now, name, reason):
    until = now + (0, 0, 300, 1800)[stage]
    with db:
        db.execute("INSERT OR REPLACE INTO guard_strikes_v223 VALUES(?,?,?,?,?)",
                   (chat,uid,stage,until if stage>1 else now+15,
                    until + (0,21600,21600,86400)[stage]))
        if stage > 1:
            db.execute("""INSERT OR REPLACE INTO chat_mutes
                (chat_id,user_id,name,until,reason,by_name,created) VALUES(?,?,?,?,?,?,?)""",
                (chat,uid,name,until,reason,"Антиспам",now))
    reset_window(chat, uid)


def reset_window(chat, uid):
    # Один и тот же всплеск не должен считаться новым нарушением.
    events.pop((chat,uid),None)
    if series.get(chat,(None,))[0] == uid:
        series.pop(chat,None)
