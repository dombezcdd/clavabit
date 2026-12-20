"""Дневной лимит и ставка зависят от активности в чате."""
from datetime import datetime, timedelta

from config import SPAM_SEC, TZ
from database.db import db

REQUIRED = 30


def _bounds():
    start = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def setup():
    start, end = _bounds()
    with db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(job_tasks)")}
        if columns and "pay_pct" not in columns:
            # Previously accepted shifts were all at full pay.
            db.execute("ALTER TABLE job_tasks ADD COLUMN pay_pct INTEGER NOT NULL DEFAULT 100")
        db.execute("""CREATE TABLE IF NOT EXISTS work_messages(
            day INTEGER NOT NULL, chat INTEGER NOT NULL, uid INTEGER NOT NULL,
            mid INTEGER NOT NULL, mark BLOB NOT NULL, ts INTEGER NOT NULL,
            PRIMARY KEY(day,chat,uid,mark), UNIQUE(day,chat,mid))""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_work_day_user ON work_messages(day,chat,uid,ts)")
        # Reassign only qualifying records within the new local day before cleanup.
        db.execute("UPDATE OR IGNORE work_messages SET day=? WHERE day<>? AND ts>=? AND ts<?",
                   (start, start, start, end))
        db.execute("DELETE FROM work_messages WHERE day<>?", (start,))
        # Only migrate today's qualifying messages still present at first startup.
        db.execute("""INSERT OR IGNORE INTO work_messages(day,chat,uid,mid,mark,ts)
            SELECT ?,chat,uid,mid,mark,ts FROM activity_messages WHERE ts>=? AND ts<?
            AND NOT EXISTS (SELECT 1 FROM work_messages WHERE day=?)""", (start,start,end,start))


def count(chat, uid):
    start, _ = _bounds()
    return min(REQUIRED, db.execute(
        "SELECT COUNT(*) FROM work_messages WHERE day=? AND chat=? AND uid=?",
        (start, chat, uid)).fetchone()[0])


def record(chat, uid, mid, mark, ts):
    """Called in the existing message transaction after the chat filters."""
    start, end = _bounds()
    if not start <= ts < end:
        return
    db.execute("DELETE FROM work_messages WHERE day<?", (start,))
    n, last = db.execute("SELECT COUNT(*), MAX(ts) FROM work_messages WHERE day=? AND chat=? AND uid=?",
                         (start,chat,uid)).fetchone()
    if n < REQUIRED and (last is None or ts - last >= SPAM_SEC):
        db.execute("INSERT OR IGNORE INTO work_messages(day,chat,uid,mid,mark,ts) VALUES(?,?,?,?,?,?)",
                   (start,chat,uid,mid,mark,ts))


def terms(chat, uid):
    from services.jobs import MAX_SHIFTS_DAY
    return (MAX_SHIFTS_DAY, 100) if count(chat, uid) >= REQUIRED else (MAX_SHIFTS_DAY // 2, 50)


def salary(amount, pct):
    return max(1, amount * pct // 100)


def status(chat, uid):
    from services.jobs import MAX_SHIFTS_DAY
    from services.xp import progress
    n = count(chat, uid)
    limit, pct = terms(chat, uid)
    used = progress(uid)["shifts"]
    lines = [f"<b>Смены сегодня · {used} из {limit}</b>", "",
             f"Зачтено сообщений · <b>{n} из {REQUIRED}</b>",
             f"Ставка для новых смен · <b>{pct}%</b>", ""]
    if n < REQUIRED:
        left = REQUIRED - n
        word = "сообщений" if 11 <= left <= 14 else (
            "сообщение" if left % 10 == 1 else "сообщения" if left % 10 in (2,3,4) else "сообщений")
        lines.extend([f"До полной ставки и лимита в {MAX_SHIFTS_DAY} смен нужно ещё <b>{left} {word}</b>.",
                      "Завершённые смены уже входят в этот лимит."])
    else:
        lines.append(f"Полная ставка открыта. Остаток смен на сегодня · {max(0,limit-used)}.")
    lines.extend(["", "Ставка фиксируется в начале смены.", "⏳ Новый день начинается в 00:00 МСК."])
    return "\n".join(lines)
