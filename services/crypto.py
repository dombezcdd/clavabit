# -*- coding: utf-8 -*-
"""Мемкоины игроков: создание, покупка/продажа по кривой цены, переводы, обвалы и взлёты, адреса кошельков."""

import hashlib
import random
import re
import time

from database.db import db
from database.state import state_get, state_set

CREATE_COST = 300          # славКоин за создание монеты
MAX_COINS_PER_USER = 2
START_PRICE = 1.0
SLOPE = 0.01               # цена = START_PRICE + 2*SLOPE*выпущено
MAX_SUPPLY = 5000
HOLD_CAP = 500             # максимум одной монеты у игрока
SELL_FEE = 0.05
CREATOR_FEE = 0.02         # создатель получает с покупок
DAY_SPEND = 800            # лимит покупок монет за сутки
TRANSFER_FEE = 0.01
TRANSFER_DAY = 1000        # лимит переводов СК в сутки
SYM_RE = re.compile(r"^[A-Za-z0-9]{3,5}$")
RESERVED = {"SVD", "SPL", "SLM", "SLC", "SLB", "SOZ", "STS", "SYX", "SBX", "SBN", "SDG", "SPP", "SGM", "СК", "БАКС"}

BOOM_NEWS = [
    "🚀 {n} ({s}) разогнали инфлюенсеры: толпа скупает монету!",
    "🔥 Кит купил огромную партию {n} ({s}), цена улетает вверх",
    "📈 Листинг {n} ({s}) обсуждают во всех чатах, интерес огромный",
    "🐸 Мем про {n} ({s}) стал вирусным, хайп на максимуме",
]
CRASH_NEWS = [
    "📉 Киты слили {n} ({s}), цена рухнула",
    "💥 Паника вокруг {n} ({s}): все бегут из монеты",
    "⚠️ Слух о «заморозке» {n} ({s}) обвалил курс",
    "🧯 Хайп вокруг {n} ({s}) закончился, цена падает",
]


def init():
    db.execute("CREATE TABLE IF NOT EXISTS ccoins(sym TEXT PRIMARY KEY, name TEXT, creator INTEGER, supply REAL DEFAULT 0, "
               "created REAL, mult REAL DEFAULT 1, mult_until REAL DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS cholds(user_id INTEGER, sym TEXT, qty REAL DEFAULT 0, PRIMARY KEY(user_id,sym))")
    db.execute("CREATE TABLE IF NOT EXISTS cday(day TEXT, user_id INTEGER, kind TEXT, amt REAL, PRIMARY KEY(day,user_id,kind))")
    db.execute("CREATE TABLE IF NOT EXISTS waddr(user_id INTEGER PRIMARY KEY, addr TEXT UNIQUE)")
    db.commit()


def _today():
    from core.utils import today
    return today()


def _day_get(uid, kind):
    r = db.execute("SELECT amt FROM cday WHERE day=? AND user_id=? AND kind=?", (_today(), uid, kind)).fetchone()
    return r["amt"] if r else 0


def _day_add(uid, kind, v):
    db.execute("INSERT INTO cday(day,user_id,kind,amt) VALUES(?,?,?,?) ON CONFLICT(day,user_id,kind) DO UPDATE SET amt=amt+?",
               (_today(), uid, kind, v, v))


def address_of(uid):
    init()
    r = db.execute("SELECT addr FROM waddr WHERE user_id=?", (uid,)).fetchone()
    if r:
        return r["addr"]
    salt = state_get("wallet_salt")
    if not salt:
        salt = hashlib.sha256(str(random.random()).encode()).hexdigest()[:16]
        state_set("wallet_salt", salt)
    addr = "SK" + hashlib.sha256(f"{salt}{uid}".encode()).hexdigest()[:12].upper()
    db.execute("INSERT OR IGNORE INTO waddr(user_id,addr) VALUES(?,?)", (uid, addr))
    db.commit()
    return addr


def uid_by_addr(addr):
    init()
    r = db.execute("SELECT user_id FROM waddr WHERE addr=?", ((addr or "").strip().upper(),)).fetchone()
    return r["user_id"] if r else None


def _mult(c):
    return c["mult"] if (c["mult_until"] or 0) > time.time() else 1.0


def price(c):
    """Текущая цена одной монеты."""
    return round((START_PRICE + 2 * SLOPE * (c["supply"] or 0)) * _mult(c), 2)


def _cost(supply, n):
    return n * START_PRICE + SLOPE * ((supply + n) ** 2 - supply ** 2)


def coin(sym):
    init()
    return db.execute("SELECT * FROM ccoins WHERE sym=?", ((sym or "").upper(),)).fetchone()


def all_coins():
    init()
    return db.execute("SELECT * FROM ccoins ORDER BY supply DESC").fetchall()


def held(uid, sym):
    r = db.execute("SELECT qty FROM cholds WHERE user_id=? AND sym=?", (uid, sym)).fetchone()
    return r["qty"] if r else 0.0


def portfolio(uid):
    init()
    return db.execute("SELECT h.sym, h.qty, c.name FROM cholds h JOIN ccoins c ON c.sym=h.sym "
                      "WHERE h.user_id=? AND h.qty>0", (uid,)).fetchall()


def create(uid, sym, name):
    init()
    sym = (sym or "").upper()
    name = " ".join((name or "").split())[:20]
    if not SYM_RE.match(sym) or sym in RESERVED:
        return "bad", "Тикер: 3-5 латинских букв или цифр, не занятый акциями"
    if len(name) < 2:
        return "bad", "Нужно название монеты"
    if coin(sym):
        return "bad", "Такой тикер уже есть"
    if db.execute("SELECT COUNT(*) c FROM ccoins WHERE creator=?", (uid,)).fetchone()["c"] >= MAX_COINS_PER_USER:
        return "bad", f"Можно создать не больше {MAX_COINS_PER_USER} монет"
    u = db.execute("SELECT coins FROM users WHERE user_id=?", (uid,)).fetchone()
    if not u or (u["coins"] or 0) < CREATE_COST:
        return "bad", f"Создание стоит {CREATE_COST} славКоин"
    db.execute("UPDATE users SET coins=coins-? WHERE user_id=?", (CREATE_COST, uid))
    db.execute("INSERT INTO ccoins(sym,name,creator,created) VALUES(?,?,?,?)", (sym, name, uid, time.time()))
    db.commit()
    return "ok", (sym, name)


def buy(uid, sym, n):
    c = coin(sym)
    if not c:
        return "bad", "Нет такой монеты"
    n = int(n)
    if n < 1:
        return "bad", "Количество от 1"
    if (c["supply"] or 0) + n > MAX_SUPPLY:
        return "bad", "Выпуск монеты исчерпан"
    if held(uid, c["sym"]) + n > HOLD_CAP:
        return "bad", f"У одного игрока не больше {HOLD_CAP} штук одной монеты"
    cost = int(round(_cost(c["supply"] or 0, n) * _mult(c))) or 1
    fee = int(cost * CREATOR_FEE)
    if _day_get(uid, "buy") + cost > DAY_SPEND:
        return "bad", f"Лимит покупок монет в сутки: {DAY_SPEND} славКоин"
    u = db.execute("SELECT coins FROM users WHERE user_id=?", (uid,)).fetchone()
    if not u or (u["coins"] or 0) < cost:
        return "bad", f"Нужно {cost} славКоин"
    db.execute("UPDATE users SET coins=coins-? WHERE user_id=?", (cost, uid))
    if fee and c["creator"] != uid:
        db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (fee, c["creator"]))
    db.execute("UPDATE ccoins SET supply=supply+? WHERE sym=?", (n, c["sym"]))
    db.execute("INSERT INTO cholds(user_id,sym,qty) VALUES(?,?,?) ON CONFLICT(user_id,sym) DO UPDATE SET qty=qty+?",
               (uid, c["sym"], n, n))
    _day_add(uid, "buy", cost)
    db.commit()
    return "ok", cost


def sell(uid, sym, n):
    c = coin(sym)
    if not c:
        return "bad", "Нет такой монеты"
    n = int(n)
    have = held(uid, c["sym"])
    if n < 1 or n > have:
        return "bad", f"У тебя {have:g} шт."
    s = c["supply"] or 0
    gross = _cost(s - n, n) * _mult(c)
    pay = int(gross * (1 - SELL_FEE))
    db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (pay, uid))
    db.execute("UPDATE ccoins SET supply=supply-? WHERE sym=?", (n, c["sym"]))
    db.execute("UPDATE cholds SET qty=qty-? WHERE user_id=? AND sym=?", (n, uid, c["sym"]))
    db.commit()
    return "ok", pay


def transfer(uid, to, asset, n):
    """asset: 'СК', 'БАКС' или тикер монеты. -> (код, текст/число)"""
    init()
    asset = (asset or "").upper()
    try:
        n = int(n)
    except (TypeError, ValueError):
        return "bad", "Сумма должна быть целым числом"
    if n < 1:
        return "bad", "Сумма от 1"
    if to == uid:
        return "bad", "Нельзя переводить самому себе"
    if not db.execute("SELECT 1 FROM users WHERE user_id=?", (to,)).fetchone():
        return "bad", "Получатель не найден"
    fee = max(1, int(n * TRANSFER_FEE))
    if asset in ("СК", "SK", "COIN"):
        if _day_get(uid, "tr") + n > TRANSFER_DAY:
            return "bad", f"Лимит переводов в сутки: {TRANSFER_DAY} славКоин"
        have = db.execute("SELECT coins FROM users WHERE user_id=?", (uid,)).fetchone()["coins"] or 0
        if have < n + fee:
            return "bad", f"Нужно {n + fee} (сумма + комиссия {fee})"
        db.execute("UPDATE users SET coins=coins-? WHERE user_id=?", (n + fee, uid))
        db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (n, to))
        _day_add(uid, "tr", n)
    elif asset in ("БАКС", "BUCKS", "ЧИПЫ"):
        have = db.execute("SELECT chips FROM users WHERE user_id=?", (uid,)).fetchone()["chips"] or 0
        if have < n + fee:
            return "bad", f"Нужно {n + fee} (сумма + комиссия {fee})"
        db.execute("UPDATE users SET chips=chips-? WHERE user_id=?", (n + fee, uid))
        db.execute("UPDATE users SET chips=chips+? WHERE user_id=?", (n, to))
    else:
        c = coin(asset)
        if not c:
            return "bad", "Неизвестный актив"
        if held(uid, c["sym"]) < n:
            return "bad", f"У тебя {held(uid, c['sym']):g} шт."
        if held(to, c["sym"]) + n > HOLD_CAP:
            return "bad", "У получателя будет больше лимита этой монеты"
        db.execute("UPDATE cholds SET qty=qty-? WHERE user_id=? AND sym=?", (n, uid, c["sym"]))
        db.execute("INSERT INTO cholds(user_id,sym,qty) VALUES(?,?,?) ON CONFLICT(user_id,sym) DO UPDATE SET qty=qty+?",
                   (to, c["sym"], n, n))
    db.commit()
    return "ok", n


def event_roll():
    """Иногда запускает взлёт или обвал случайной монеты. -> текст новости или None"""
    init()
    coins = all_coins()
    if not coins or random.random() > 0.35:
        return None
    c = random.choice(coins)
    boom = random.random() < 0.5
    m = round(random.uniform(1.3, 1.8), 2) if boom else round(random.uniform(0.5, 0.75), 2)
    db.execute("UPDATE ccoins SET mult=?, mult_until=? WHERE sym=?", (m, time.time() + 3 * 3600, c["sym"]))
    db.commit()
    txt = random.choice(BOOM_NEWS if boom else CRASH_NEWS).format(n=c["name"], s=c["sym"])
    pct = int(round((m - 1) * 100))
    return f"{txt}\n{'+' if pct > 0 else ''}{pct}% на 3 часа"
