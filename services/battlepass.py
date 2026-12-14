# -*- coding: utf-8 -*-
"""Пасс сезона: 30 дней, 30 уровней, очки за квесты. Пасс личный (у каждого свой прогресс)."""

import time

from database.db import db

SEASON_DAYS = 30
LEVELS = 30
PTS_PER_LEVEL = 100
PTS_QUEST, PTS_ALL, PTS_VIP_QUEST = 20, 40, 30

db.executescript("""
CREATE TABLE IF NOT EXISTS bpass(
  user_id INTEGER, season INTEGER, pts INTEGER DEFAULT 0, claimed INTEGER DEFAULT 0,
  PRIMARY KEY(user_id, season));
""")
db.execute("""CREATE TABLE IF NOT EXISTS pass_daily(
   user_id INTEGER, day TEXT, action TEXT, PRIMARY KEY(user_id,day,action))""")
db.commit()


def season_id(ts=None):
    return int((ts or time.time()) // 86400) // SEASON_DAYS


def season_left_days():
    end = (season_id() + 1) * SEASON_DAYS * 86400
    return max(0, int((end - time.time() + 86399) // 86400))


def reward(lvl):
    if lvl == LEVELS:
        return ("vip", 3, "👑 VIP на 3 дня")
    if lvl in (10, 20):
        return ("badge", lvl, "🏅 " + ("Друг чата" if lvl == 10 else "Душа компании"))
    if lvl % 5 == 0:
        return ("coins", 3, "💰 3 славКоин")
    if lvl % 3 == 0:
        return ("xp", 60, "✨ 60 опыта")
    if lvl % 2 == 0:
        return ("xp", 40, "✨ 40 опыта")
    return ("coins", 1, "💰 1 славКоин")


def _row(uid):
    s = season_id()
    r = db.execute("SELECT * FROM bpass WHERE user_id=? AND season=?", (uid, s)).fetchone()
    if not r:
        db.execute("INSERT OR IGNORE INTO bpass(user_id,season) VALUES(?,?)", (uid, s))
        db.commit()
        r = db.execute("SELECT * FROM bpass WHERE user_id=? AND season=?", (uid, s)).fetchone()
    return r


def pass_add(uid, pts):
    r = _row(uid)
    db.execute("UPDATE bpass SET pts=pts+? WHERE user_id=? AND season=?", (pts, uid, r["season"]))
    db.commit()


def state(uid):
    """-> (очки, уровень, набор полученных уровней)"""
    r = _row(uid)
    lvl = min(LEVELS, r["pts"] // PTS_PER_LEVEL)
    got = {i for i in range(1, LEVELS + 1) if r["claimed"] >> (i - 1) & 1}
    return r["pts"], lvl, got


DAILY = {"quote": "Проголосуй за цитату"}


def completed(uid):
    from core.utils import today
    return {r[0] for r in db.execute("SELECT action FROM pass_daily WHERE user_id=? AND day=?", (uid,today()))}


def daily(uid, action):
    from core.utils import today
    if action not in DAILY:
        return False
    s = season_id()
    with db:
        day = today()
        db.execute("DELETE FROM pass_daily WHERE user_id=? AND day<?", (uid,day))
        inserted = db.execute("INSERT OR IGNORE INTO pass_daily VALUES(?,?,?)", (uid,day,action))
        if not inserted.rowcount:
            return False
        db.execute("INSERT INTO bpass(user_id,season,pts) VALUES(?,?,20) "
                   "ON CONFLICT(user_id,season) DO UPDATE SET pts=pts+20", (uid,s))
    return True


def claim_all(uid, expected=None):
    """Отмечаем уровни и выдаём награды одной транзакцией."""
    from services.economy import give_coins
    from services.season_style import grant
    from core.utils import today
    s = season_id()
    if expected is not None and s != expected:
        return []
    rewards = []
    with db:
        db.execute("UPDATE bpass SET pts=pts WHERE user_id=? AND season=?", (uid,s))
        row = db.execute("SELECT * FROM bpass WHERE user_id=? AND season=?", (uid,s)).fetchone()
        if not row or not db.execute("SELECT 1 FROM users WHERE user_id=?", (uid,)).fetchone():
            return []
        mask = row["claimed"]
        for level in range(1, min(LEVELS,row["pts"]//PTS_PER_LEVEL)+1):
            bit = 1 << (level-1)
            if mask & bit:
                continue
            kind, amount, description = reward(level)
            if kind == "coins":
                give_coins(uid,amount,commit=False)
            elif kind == "xp":
                db.execute("UPDATE users SET xp=COALESCE(xp,0)+? WHERE user_id=?", (amount,uid))
            elif kind == "badge":
                db.execute("INSERT OR IGNORE INTO flow_badges(uid,badge,day) VALUES(?,?,?)",
                           (uid,f"season_{s}_{level}",today()))
            elif kind == "vip":
                db.execute("UPDATE users SET vip_until=MAX(COALESCE(vip_until,0),?)+? WHERE user_id=?",
                           (time.time(),amount*86400,uid))
            extra = grant(uid, s, level)
            if extra:
                description += " + " + extra
            mask |= bit
            rewards.append(f"{level} · {description}")
        db.execute("UPDATE bpass SET claimed=? WHERE user_id=? AND season=?", (mask,uid,s))
    return rewards
