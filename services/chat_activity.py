"""Мишки за сообщения. Чаты и циклы изолированы, тексты не храним."""
import hashlib
import re
from datetime import datetime

from config import TZ, SPAM_SEC
from database.db import db
from services import work_access

PERIOD = 48 * 3600
REPORT = 6 * 3600
ENTRY = 300
LOOKALIKES = str.maketrans("aceopxy", "асеорху")


def setup():
    db.executescript("""
    CREATE TABLE IF NOT EXISTS activity_cycles(
        chat INTEGER PRIMARY KEY, start INTEGER NOT NULL, report INTEGER DEFAULT -1);
    CREATE TABLE IF NOT EXISTS activity_messages(
        chat INTEGER, mid INTEGER, uid INTEGER, mark BLOB, ts INTEGER,
        PRIMARY KEY(chat,mid), UNIQUE(chat,uid,mark));
    CREATE INDEX IF NOT EXISTS activity_last ON activity_messages(chat,uid,ts);
    CREATE TABLE IF NOT EXISTS activity_bears(
        chat INTEGER, start INTEGER, uid INTEGER, tier INTEGER, day TEXT,
        chat_sent INTEGER NOT NULL DEFAULT 0, owner_sent INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(chat,start,uid,tier), UNIQUE(chat,uid,day));
    CREATE INDEX IF NOT EXISTS activity_delivery ON activity_bears(chat,start)
        WHERE chat_sent=0 OR owner_sent=0;
    CREATE TABLE IF NOT EXISTS quote_votes(
        chat INTEGER, day TEXT, uid INTEGER, mid INTEGER, PRIMARY KEY(chat,day,uid));
    """)
    work_access.setup()


def day(ts):
    return datetime.fromtimestamp(ts, TZ).date().isoformat()


def earned(chat, start, uid):
    return db.execute("SELECT COUNT(*) FROM activity_bears WHERE chat=? AND start=? AND uid=?",
                      (chat, start, uid)).fetchone()[0]


def _grant(chat, start, uid, count, ts):
    if count < ENTRY:
        return
    tier = earned(chat, start, uid) + 1
    if tier <= 2 and count >= tier * ENTRY:
        db.execute("INSERT OR IGNORE INTO activity_bears(chat,start,uid,tier,day) VALUES(?,?,?,?,?)",
                   (chat, start, uid, tier, day(ts)))


def reconcile(chat, start, ts):
    # Учитываем прогресс после обновления и вторую цель после полуночи.
    with db:
        for uid, count in db.execute("SELECT uid, COUNT(*) FROM activity_messages WHERE chat=? "
                                     "GROUP BY uid HAVING COUNT(*)>=?", (chat, ENTRY)).fetchall():
            _grant(chat, start, uid, count, ts)


def cycle(chat, ts):
    row = db.execute("SELECT * FROM activity_cycles WHERE chat=?", (chat,)).fetchone()
    if row and ts < row["start"] + PERIOD:
        return row["start"]
    with db:
        db.execute("INSERT OR IGNORE INTO activity_cycles(chat,start) VALUES(?,?)", (chat, ts))
        start = db.execute("SELECT start FROM activity_cycles WHERE chat=?", (chat,)).fetchone()[0]
        if ts >= start + PERIOD:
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
        inserted = db.execute("INSERT OR IGNORE INTO activity_messages(chat,uid,mid,mark,ts) "
                   "SELECT ?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM activity_messages "
                   "WHERE chat=? AND uid=? AND ts>?)", (chat, uid, mid, digest, ts, chat, uid, ts - SPAM_SEC))
        if inserted.rowcount:
            _grant(chat, start, uid, progress(chat, uid), ts)


def progress(chat, uid):
    return db.execute("SELECT COUNT(*) FROM activity_messages WHERE chat=? AND uid=?", (chat, uid)).fetchone()[0]


def totals(chat):
    return db.execute("SELECT COUNT(*),COUNT(CASE WHEN n>=? THEN 1 END) FROM "
                      "(SELECT COUNT(*) n FROM activity_messages WHERE chat=? GROUP BY uid)", (ENTRY, chat)).fetchone()


def finish_time(start):
    return datetime.fromtimestamp(start + PERIOD, TZ).strftime("%d.%m в %H:%M")

