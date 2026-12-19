"""Награды чата. Отзыв сохраняет выдачу для журнала."""
import time
from database.db import db

TIERS = {"обычная": "🏅", "редкая": "💎", "эпическая": "🔮", "легендарная": "🏆"}


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS profile_awards(
            id INTEGER PRIMARY KEY AUTOINCREMENT, chat INTEGER NOT NULL,
            msg INTEGER NOT NULL, recipient INTEGER NOT NULL, issuer INTEGER NOT NULL,
            issuer_name TEXT NOT NULL, tier TEXT NOT NULL, title TEXT NOT NULL,
            reason TEXT NOT NULL, created REAL NOT NULL, revoked REAL, revoked_by INTEGER,
            UNIQUE(chat,msg))""")
        db.execute("""CREATE INDEX IF NOT EXISTS idx_profile_awards_user
            ON profile_awards(chat,recipient,revoked,id)""")


def grant(chat, msg, uid, actor, name, tier, title, reason):
    if tier not in TIERS or not 1 <= len(title) <= 32 or not 1 <= len(reason) <= 120 or actor == uid:
        raise ValueError("invalid award")
    with db:
        cur = db.execute("""INSERT INTO profile_awards
            (chat,msg,recipient,issuer,issuer_name,tier,title,reason,created)
            VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(chat,msg) DO NOTHING""",
            (chat,msg,uid,actor,name[:40],tier,title,reason,time.time()))
        return cur.lastrowid if cur.rowcount else None


def find(chat, aid):
    return db.execute("SELECT * FROM profile_awards WHERE chat=? AND id=? AND revoked IS NULL",
                      (chat,aid)).fetchone()


def revoke(chat, aid, actor):
    with db:
        return db.execute("""UPDATE profile_awards SET revoked=?,revoked_by=?
            WHERE chat=? AND id=? AND revoked IS NULL""", (time.time(),actor,chat,aid)).rowcount


def collection(chat, uid, offset=0, limit=4):
    return db.execute("""SELECT * FROM profile_awards WHERE chat=? AND recipient=?
        AND revoked IS NULL ORDER BY id DESC LIMIT ? OFFSET ?""", (chat,uid,limit,offset)).fetchall()


def overview(chat, uid):
    count = db.execute("""SELECT COUNT(*) FROM profile_awards
        WHERE chat=? AND recipient=? AND revoked IS NULL""", (chat,uid)).fetchone()[0]
    return count, [r["tier"] for r in collection(chat, uid, limit=3)] if count else []
