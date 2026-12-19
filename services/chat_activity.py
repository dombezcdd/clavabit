"""Бесплатная раздача за сообщения. Чаты и циклы изолированы, тексты не храним."""
import hashlib
import json
import random
import re
from datetime import datetime

from config import TZ, SPAM_SEC
from database.db import db
from services import work_access

PERIOD = 48 * 3600
REPORT = 6 * 3600
ENTRY, ROSE = 200, 500
LOOKALIKES = str.maketrans("aceopxy", "асеорху")


def setup():
    db.executescript("""
    CREATE TABLE IF NOT EXISTS activity_cycles(
        chat INTEGER PRIMARY KEY, start INTEGER NOT NULL, report INTEGER DEFAULT -1);
    CREATE TABLE IF NOT EXISTS activity_messages(
        chat INTEGER, mid INTEGER, uid INTEGER, mark BLOB, ts INTEGER,
        PRIMARY KEY(chat,mid), UNIQUE(chat,uid,mark));
    CREATE INDEX IF NOT EXISTS activity_last ON activity_messages(chat,uid,ts);
    CREATE TABLE IF NOT EXISTS activity_results(
        chat INTEGER, start INTEGER, eligible INTEGER, winners TEXT, sent INTEGER DEFAULT 0,
        PRIMARY KEY(chat,start));
    CREATE TABLE IF NOT EXISTS quote_votes(
        chat INTEGER, day TEXT, uid INTEGER, mid INTEGER, PRIMARY KEY(chat,day,uid));
    """)
    work_access.setup()


def prize(n):
    return "🌹 Роза" if n >= ROSE else "🧸 Мишка"


def cycle(chat, ts):
    """Фиксируем результат до отправки. Повторный запуск не меняет победителей."""
    row = db.execute("SELECT * FROM activity_cycles WHERE chat=?", (chat,)).fetchone()
    if row and ts < row["start"] + PERIOD:
        return row["start"]
    with db:
        db.execute("INSERT OR IGNORE INTO activity_cycles(chat,start) VALUES(?,?)", (chat, ts))
        start = db.execute("SELECT start FROM activity_cycles WHERE chat=?", (chat,)).fetchone()[0]
        if ts >= start + PERIOD:
            eligible = db.execute("SELECT uid, COUNT(*) n FROM activity_messages WHERE chat=? "
                                  "GROUP BY uid HAVING COUNT(*)>=?", (chat, ENTRY)).fetchall()
            picked = random.SystemRandom().sample(eligible, min(2, len(eligible)))
            winners = json.dumps([(p["uid"], p["n"]) for p in picked])
            db.execute("INSERT INTO activity_results(chat,start,eligible,winners) VALUES(?,?,?,?)",
                       (chat, start, len(eligible), winners))
            db.execute("DELETE FROM activity_messages WHERE chat=?", (chat,))
            start += ((ts - start) // PERIOD) * PERIOD
            db.execute("UPDATE activity_cycles SET start=?,report=-1 WHERE chat=?", (start, chat))
    return start


def record(chat, uid, mid, text, ts):
    # Вызывается после роутера команд, проверки осмысленности и фильтра спама.
    if text.lstrip().startswith(("/", "!", ".")) or re.search(r"https?://|t\.me/|www\.", text, re.I):
        return
    key = "".join(re.findall("[а-яa-z]", text.lower().replace("ё", "е"))).translate(LOOKALIKES)
    if len(key) < 4:
        return
    start = cycle(chat, ts)
    if ts < start:
        return
    digest = hashlib.blake2s(key.encode(), digest_size=16).digest()
    with db:
        work_access.record(chat, uid, mid, digest, ts)
        db.execute("INSERT OR IGNORE INTO activity_messages(chat,uid,mid,mark,ts) "
                   "SELECT ?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM activity_messages "
                   "WHERE chat=? AND uid=? AND ts>?)", (chat, uid, mid, digest, ts, chat, uid, ts - SPAM_SEC))


def progress(chat, uid):
    return db.execute("SELECT COUNT(*) FROM activity_messages WHERE chat=? AND uid=?", (chat, uid)).fetchone()[0]


def totals(chat):
    return db.execute("SELECT COUNT(*),COUNT(CASE WHEN n>=? THEN 1 END) FROM "
                      "(SELECT COUNT(*) n FROM activity_messages WHERE chat=? GROUP BY uid)", (ENTRY, chat)).fetchone()


def finish_time(start):
    return datetime.fromtimestamp(start + PERIOD, TZ).strftime("%d.%m в %H:%M")


def render_progress(count, end):
    from PIL import ImageDraw
    from services import flow_art as flow
    im = flow.flow_canvas("8654E0", None)
    d = ImageDraw.Draw(im)

    def label(x, y, text, s, color=flow.WHITE, a="ls"):
        d.text((x, y), text, font=flow._font(s, "Bold"), fill=color, anchor=a)

    label(57, 84, "Раздача  ·  48 часов", 36)
    label(50, 248, f"{count:,}".replace(",", " "), 105)
    label(57, 304, "сообщений учтено", 32, flow.GRAY)
    goal = ENTRY if count < ENTRY else ROSE
    label(58, 405, "Участие" if goal == ENTRY else "Роза", 27)
    label(941, 405, f"{count} / {goal}" if count < goal else "Порог пройден", 27, flow.WHITE, "rs")
    flow.progress_bar(d, min(count / goal, 1))
    label(57, 523, "Если выиграешь", 24, flow.GRAY)
    label(57, 584, "Роза" if count >= ROSE else "Мишка", 38)
    label(478, 523, "Итоги по Новосибирску", 24, flow.GRAY)
    label(478, 584, end, 38)
    return flow.jpeg(im)
