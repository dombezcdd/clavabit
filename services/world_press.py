"""Городская газета и памятный герб недели. Все даты по Москве."""
import json
import logging
import time
from datetime import datetime, timedelta

from services.world import MSK, PROJECTS, _MUTEX, snapshot

log = logging.getLogger(__name__)
MODES = {"peace": "Песочница", "pvp": "PvP"}


def _exists(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()


def _setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS world_honors(
        chat INTEGER NOT NULL, week TEXT NOT NULL, mode TEXT NOT NULL,
        uid INTEGER NOT NULL, country TEXT NOT NULL, score INTEGER NOT NULL,
        PRIMARY KEY(chat,week,mode))""")
    db.execute("""CREATE TABLE IF NOT EXISTS world_press(
        chat INTEGER PRIMARY KEY, payload TEXT NOT NULL)""")


def honors(db, chat, uid):
    """Только чтение. Эта отметка не становится предметом инвентаря."""
    if not _exists(db, "world_honors"):
        return []
    rows = db.execute("SELECT week,mode,country,score FROM world_honors "
                      "WHERE chat=? AND uid=? ORDER BY week DESC,mode", (chat, uid))
    return [f"Герб «Страна недели» · {name} · {MODES[mode]} · {week} · {score}/100"
            for week, mode, name, score in rows]


def _award(db, chat, journal, previous, countries):
    # В одной лиге нужны два участника с наблюдениями за все семь дней.
    for mode, title in MODES.items():
        leaders = []
        for key, days in journal.get("scores", {}).items():
            c = countries.get(key)
            if not c or c["mode"] != mode or len(days) != 7:
                continue
            total = sum(day[0] for day in days.values())
            happy = sum(day[1] for day in days.values())
            leaders.append((total, happy, -c["created"], -c["id"], key))
        if len(leaders) < 2:
            continue
        total, _, _, _, key = max(leaders)
        c = countries[key]
        score = round(total / 35)
        recorded = db.execute(
            "INSERT INTO world_honors(chat,week,mode,uid,country,score) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(chat,week,mode) DO NOTHING",
            (chat, previous, mode, c["founder"], c["name"], score))
        if recorded.rowcount:
            journal["events"].append(f"{title} · лидер недели «{c['name']}», качество жизни {score}/100.")


def _observe(db, chat, journal, s, local):
    date = local.date()
    day = date.isoformat()
    monday = date - timedelta(days=date.weekday())
    previous = (monday - timedelta(days=7)).isoformat()
    start = datetime.combine(monday, datetime.min.time(), tzinfo=MSK).timestamp()
    countries = s["countries"]
    if journal.get("day") != day:
        journal.update(day=day, events=[], prev={})
    if journal.get("week") != monday.isoformat():
        if date == monday and journal.get("week") == previous:
            _award(db, chat, journal, previous, countries)
        journal.update(week=monday.isoformat(), scores={})

    for key, c in countries.items():
        if c["created"] <= start:
            # Последнее наблюдение дня, а не число действий или сумма вложений.
            quality = c["happy"] + c["water"] + c["eco"] + c["power"] + (100 - c["crime"])
            journal["scores"].setdefault(key, {})[day] = [quality, c["happy"]]
        before = journal["prev"].get(key)
        current = [len(c["built"]), c["president"], bool(c["election"])]
        journal["prev"][key] = current
        if not before or len(journal["events"]) >= 5:
            continue
        if current[0] > before[0]:
            title = PROJECTS[c["built"][-1]][0]
            journal["events"].append(f"{c['name']} · открылся объект «{title}».")
        elif before[1] != current[1]:
            journal["events"].append(f"{c['name']} · сменился президент.")
        elif not before[2] and current[2]:
            journal["events"].append(f"{c['name']} · начались выборы.")


def _digest(journal, s, quiet, local, ts):
    if s.get("digest") is not True or local.hour != 20 or journal.get("sent", "") >= journal["day"]:
        return None
    start, stop = quiet
    if (start <= 20 < stop if start <= stop else 20 >= start or 20 < stop):
        return None
    from services.world_story import headlines
    lines = list(dict.fromkeys(journal["events"] + headlines(s, ts)))[:5]
    if not lines:
        return None
    # Маркер будет зафиксирован до обращения к Telegram, даже при таймауте отправки.
    journal["sent"] = journal["day"]
    return f"🗞 Новости мира · {local:%d.%m}\n\n" + "\n".join(f"• {line}" for line in lines)


def _prepare(db, chat, quiet, ts):
    local = datetime.fromtimestamp(ts, MSK)
    with _MUTEX:
        if db.in_transaction:
            return None
        db.execute("BEGIN IMMEDIATE")
        try:
            _setup(db)
            row = db.execute("SELECT payload FROM world_press WHERE chat=?", (chat,)).fetchone()
            original = row[0] if row else "{}"
            journal = json.loads(original)
            if journal.get("day", "") > local.date().isoformat():
                # При откате часов не сбрасываем суточные отметки и не повторяем выпуск.
                db.rollback()
                return None
            # snapshot не создаёт игрока. Служебный uid не используется для действий.
            state = snapshot(db, chat, 1, now=ts)
            _observe(db, chat, journal, state, local)
            text = _digest(journal, state, quiet, local, ts)
            data = json.dumps(journal, ensure_ascii=False, separators=(",", ":"))
            if data != original:
                db.execute("INSERT INTO world_press(chat,payload) VALUES(?,?) "
                           "ON CONFLICT(chat) DO UPDATE SET payload=excluded.payload", (chat, data))
            db.commit()
        except BaseException:
            db.rollback()
            raise
    return text


async def _tick(bot, db, allowed, quiet, ts=None):
    with _MUTEX:
        if db.in_transaction or not _exists(db, "world_state"):
            return
        chats = [chat for chat in set(allowed) if type(chat) is int and chat
                 and db.execute("SELECT 1 FROM world_state WHERE chat=?", (chat,)).fetchone()]
    for chat in chats:
        try:
            # Во время отправки соседнему чату могло закончиться окно рассылки.
            text = _prepare(db, chat, quiet, int(time.time()) if ts is None else ts)
        except Exception:
            log.exception("Не удалось обновить мир чата %s", chat)
            continue
        if text:
            try:
                await bot.send_message(chat_id=chat, text=text, parse_mode=None, disable_notification=True)
            except Exception as exc:
                log.warning("Газета мира чата %s · отправка без повтора · %s", chat, type(exc).__name__)


async def world_tick(bot):
    from config import ALLOWED, QUIET_HOURS
    from database.db import db
    await _tick(bot, db, ALLOWED, QUIET_HOURS)
