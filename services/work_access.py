"""Дневной лимит и ставка зависят от активности в чате."""
from datetime import datetime, timedelta

from config import SPAM_SEC, TZ
from database.db import db

REQUIRED = 100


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
    lines = [f"💼 <b>Смены сегодня</b> · {used} из {limit}",
             f"💰 Ставка · {pct}% для новых смен",
             f"💬 Сообщения · {n}/{REQUIRED}"]
    if n < REQUIRED:
        lines.extend(["", f"После {REQUIRED} сообщений откроются полная ставка и до {MAX_SHIFTS_DAY} смен за день.",
                      "Уже отработанные смены входят в этот лимит."])
    lines.extend(["", "⏳ Новый день начинается в 00:00 МСК."])
    return "\n".join(lines)
