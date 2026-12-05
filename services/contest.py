# -*- coding: utf-8 -*-
"""Конкурс каждые 3 дня (участие добровольное, по кнопке): 3 победителя по очкам = заработанные славКоины за период + 2 за каждое сообщение (до 300).
Считается прирост, а не баланс, поэтому выигрывают и новички. Владелец не участвует, повторно подряд не побеждает.
У победителей монеты обнуляются, а доход снижается на 30% на 3 дня. Подарки победителям выдаёт владелец вручную."""

import time

from database.db import db
from database.state import state_get, state_set

PERIOD_D = 3
WINNERS = 3
PENALTY_PCT = 30
PENALTY_D = 3
MSG_W, MSG_CAP = 2, 300
MIN_SCORE = 30                      # меньше этого очков не считается (нужна хоть какая-то активность)

_pen = {}                           # user_id -> до какого времени действует штраф
_loaded = [False]


def _init():
    db.execute("CREATE TABLE IF NOT EXISTS contest_earn(cid INTEGER, user_id INTEGER, amt INTEGER DEFAULT 0, PRIMARY KEY(cid, user_id))")
    db.execute("CREATE TABLE IF NOT EXISTS contest_snap(cid INTEGER, user_id INTEGER, total INTEGER, PRIMARY KEY(cid, user_id))")
    db.execute("CREATE TABLE IF NOT EXISTS contest_adj(cid INTEGER, user_id INTEGER, delta INTEGER DEFAULT 0, PRIMARY KEY(cid, user_id))")
    db.execute("CREATE TABLE IF NOT EXISTS contest_join(cid INTEGER, user_id INTEGER, ts REAL, PRIMARY KEY(cid, user_id))")
    db.execute("CREATE TABLE IF NOT EXISTS contest_pen(user_id INTEGER PRIMARY KEY, until REAL)")
    db.execute("CREATE TABLE IF NOT EXISTS contest_win(cid INTEGER, user_id INTEGER, name TEXT, score INTEGER, PRIMARY KEY(cid, user_id))")


def _cid():
    return int(state_get("contest_id") or 0)


def active():
    return state_get("contest_on") != "0" and _cid() > 0 and float(state_get("contest_end") or 0) > time.time()


def note_earn(uid, n):
    """Вызывается из give_coins: учитывает заработок в текущем конкурсе."""
    cid = _cid()
    if cid <= 0 or n <= 0 or state_get("contest_end") is None:
        return
    _init()
    db.execute("INSERT INTO contest_earn(cid, user_id, amt) VALUES(?,?,?) ON CONFLICT(cid, user_id) DO UPDATE SET amt=amt+?",
               (cid, uid, n, n))


def adjust_income(uid, n):
    """−30% дохода у победителей конкурса на время штрафа."""
    if not _loaded[0]:
        _init()
        for r in db.execute("SELECT user_id, until FROM contest_pen").fetchall():
            _pen[r["user_id"]] = r["until"]
        _loaded[0] = True
    until = _pen.get(uid)
    if until and until > time.time():
        return max(1, int(n * (100 - PENALTY_PCT) / 100))
    return n


def clean_name(n):
    """Убирает «зальго»-символы (комбинирующие знаки), которые ломают оформление списков."""
    import unicodedata
    t = "".join(ch for ch in (n or "") if unicodedata.category(ch) not in ("Mn", "Me", "Cf"))
    t = " ".join(t.split())
    return t[:30] if t.strip() else "участник"


def _is_owner(uid):
    from config import OWNER_ID
    oid = str(OWNER_ID) if OWNER_ID else (state_get("owner_id") or "")
    return str(uid) == str(oid)


def _baseline(uid, cid):
    """Очки считаются с этого момента: фиксируем текущее число сообщений и обнуляем заработок."""
    row = db.execute("SELECT total FROM users WHERE user_id=?", (uid,)).fetchone()
    db.execute("INSERT OR REPLACE INTO contest_snap(cid, user_id, total) VALUES(?,?,?)", (cid, uid, (row["total"] or 0) if row else 0))
    db.execute("DELETE FROM contest_earn WHERE cid=? AND user_id=?", (cid, uid))
    db.execute("DELETE FROM contest_adj WHERE cid=? AND user_id=?", (cid, uid))


def join(uid, cid=None):
    """Участие: сообщения и заработок до нажатия кнопки не засчитываются, у всех счёт идёт с момента вступления."""
    _init()
    cid = cid or _cid()
    cur = db.execute("INSERT OR IGNORE INTO contest_join(cid, user_id, ts) VALUES(?,?,?)", (cid, uid, time.time()))
    if cur.rowcount:
        _baseline(uid, cid)
    db.commit()


def rebase_all(cid=None):
    """Владелец: пересчитать у всех участников очки с нуля (с текущего момента)."""
    _init()
    cid = cid or _cid()
    ids = [r["user_id"] for r in db.execute("SELECT user_id FROM contest_join WHERE cid=?", (cid,)).fetchall()]
    for uid in ids:
        _baseline(uid, cid)
    db.commit()
    return len(ids)


def leave(uid, cid=None):
    _init()
    db.execute("DELETE FROM contest_join WHERE cid=? AND user_id=?", (cid or _cid(), uid))
    db.commit()


def joined(uid, cid=None):
    _init()
    return db.execute("SELECT 1 FROM contest_join WHERE cid=? AND user_id=?", (cid or _cid(), uid)).fetchone() is not None


def joined_count(cid=None):
    _init()
    return db.execute("SELECT COUNT(*) c FROM contest_join WHERE cid=?", (cid or _cid(),)).fetchone()["c"]


def adjust(uid, delta, cid=None):
    """Накопительная корректировка очков (спам: минус, вернуть: сброс)."""
    _init()
    cid = cid or _cid()
    if cid <= 0:
        return
    db.execute("INSERT INTO contest_adj(cid, user_id, delta) VALUES(?,?,?) ON CONFLICT(cid, user_id) DO UPDATE SET delta=delta+?",
               (cid, uid, delta, delta))
    db.commit()


def reset_adjust(uid, cid=None):
    _init()
    db.execute("DELETE FROM contest_adj WHERE cid=? AND user_id=?", (cid or _cid(), uid))
    db.commit()


def score_of(uid, cid=None):
    """Очки одного участника (без исключений) или None, если участника нет."""
    cid = cid or _cid()
    for r in scores(cid, include_all=True):
        if r[0] == uid:
            return r
    return None


def scores(cid=None, include_all=False):
    """[(user_id, name, очки, заработано, сообщений)] по убыванию."""
    _init()
    cid = cid or _cid()
    out = []
    snap = {r["user_id"]: r["total"] for r in db.execute("SELECT user_id, total FROM contest_snap WHERE cid=?", (cid,)).fetchall()}
    earn = {r["user_id"]: r["amt"] for r in db.execute("SELECT user_id, amt FROM contest_earn WHERE cid=?", (cid,)).fetchall()}
    adj = {r["user_id"]: r["delta"] for r in db.execute("SELECT user_id, delta FROM contest_adj WHERE cid=?", (cid,)).fetchall()}
    in_ = {r["user_id"] for r in db.execute("SELECT user_id FROM contest_join WHERE cid=?", (cid,)).fetchall()}
    last_win = {r["user_id"] for r in db.execute(
        "SELECT user_id FROM contest_win WHERE cid=?", (cid - 1,)).fetchall()}
    for u in db.execute("SELECT user_id, name, total, registered FROM users").fetchall():
        uid = u["user_id"]
        if not include_all and (_is_owner(uid) or not u["registered"] or uid in last_win or uid not in in_):
            continue
        msgs = max(0, (u["total"] or 0) - snap.get(uid, u["total"] or 0))
        e = earn.get(uid, 0)
        sc = e + MSG_W * min(msgs, MSG_CAP) + adj.get(uid, 0)
        if sc >= MIN_SCORE or include_all:
            out.append((uid, u["name"] or "?", sc, e, msgs))
    out.sort(key=lambda r: r[2], reverse=True)
    return out


def start_new(now_ts=None):
    """Открывает набор: фиксирует снимок сообщений. -> (cid, end_ts)"""
    _init()
    cid = _cid() + 1
    t = now_ts or time.time()
    end = t + PERIOD_D * 86400
    for u in db.execute("SELECT user_id, total FROM users").fetchall():
        db.execute("INSERT OR REPLACE INTO contest_snap(cid, user_id, total) VALUES(?,?,?)", (cid, u["user_id"], u["total"] or 0))
    state_set("contest_id", str(cid))
    state_set("contest_start", str(t))
    state_set("contest_end", str(end))
    state_set("contest_mid", "0")
    db.commit()
    return cid, end


def finish():
    """Подводит итог: выбирает победителей, обнуляет им монеты, включает штраф. -> (cid, [(uid, name, score, coins_before)])"""
    _init()
    cid = _cid()
    top = scores(cid)[:WINNERS]
    res = []
    until = time.time() + PENALTY_D * 86400
    for uid, name, sc, e, msgs in top:
        row = db.execute("SELECT coins FROM users WHERE user_id=?", (uid,)).fetchone()
        before = (row["coins"] or 0) if row else 0
        db.execute("UPDATE users SET coins=0 WHERE user_id=?", (uid,))
        db.execute("INSERT OR REPLACE INTO contest_pen(user_id, until) VALUES(?,?)", (uid, until))
        db.execute("INSERT OR REPLACE INTO contest_win(cid, user_id, name, score) VALUES(?,?,?,?)", (cid, uid, name, sc))
        _pen[uid] = until
        res.append((uid, name, sc, before))
    db.commit()
    state_set("contest_end", "0")
    return cid, res
