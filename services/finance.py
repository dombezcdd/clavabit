# -*- coding: utf-8 -*-
"""Налоги, бизнес и биржа акций (вымышленные компании)."""

import math
import random
from services import market_view as market
import time

from core.utils import today, urow
from database.db import db
from database.state import state_get

# ---------- налоги и лимит на подарки ----------
SALARY_TAX = 0.05          # налог на зарплату
GIFT_VAT = 0.12            # НДС после покупки подарка: на время паузы зарплата ещё меньше
GIFT_PAUSE_H = 48          # после покупки подарка новые покупать нельзя столько часов


def gift_left(row):
    """Секунд до конца паузы после покупки подарка (0 если можно покупать)."""
    return max(0, int((row["gift_until"] or 0) - time.time())) if row else 0


def tax_rate(row):
    return SALARY_TAX + (GIFT_VAT if gift_left(row) > 0 else 0)


def mark_gift_bought(uid):
    db.execute("UPDATE users SET gift_until=? WHERE user_id=?", (time.time() + GIFT_PAUSE_H * 3600, uid))


# ---------- бизнес ----------
def biz_of(uid):
    return db.execute("SELECT * FROM business WHERE user_id=?", (uid,)).fetchone()


# ---------- биржа ----------
STOCKS = [   # (тикер, название, базовая цена, волатильность за тик, чувствительность к активности чата, алиасы)
    ("SVD", "Svidia", 180, 0.060, 0.5, ("свидиа", "нвидиа")),
    ("SPL", "Sapple", 150, 0.035, 0.3, ("сэппл", "сапл")),
    ("SLM", "Slamsung", 90, 0.040, 0.3, ("сламсунг",)),
    ("SLC", "SlavCoin", 40, 0.075, 1.5, ("славкоин", "славкоины")),
    ("SLB", "Slavbrries", 25, 0.055, 0.5, ("славберис", "славбриз")),
    ("SOZ", "SOzon", 70, 0.045, 0.8, ("созон", "озон")),
    ("STS", "Stesla", 200, 0.065, 0.4, ("стесла", "тесла")),
    ("SYX", "Syandex", 110, 0.040, 0.6, ("сяндекс", "яндекс")),
    ("SBX", "Starbax", 95, 0.040, 0.5, ("старбакс", "старбакс кофе")),
    ("SBN", "Sberbarn", 60, 0.030, 0.4, ("сбербарн", "сбер")),
    # мемкоины: дешёвые и очень нервные (движение за тик до ±1,8%)
    ("SDG", "DogeSlav", 6, 0.140, 2.0, ("догслав", "доге", "дог")),
    ("SPP", "PepeSlav", 3, 0.150, 2.2, ("пепеслав", "пепе", "лягушка")),
    ("SGM", "SigmaCoin", 12, 0.130, 1.8, ("сигмакоин", "сигма")),
]
MEME = 0.10                # волатильность от этого значения: мемкоин


def is_meme(vol):
    return vol >= MEME
STOCK_TICK_SEC = 2700      # цены обновляются раз в 45 минут
STOCK_FEE = 0.04           # комиссия при продаже
STOCK_DAY_LIMIT = 1000     # сколько славКоинов можно вложить в акции за сутки
STOCK_MAX_QTY = 60         # максимум акций одной компании у игрока
STOCK_ALERT = 0.08         # изменение за тик, после которого в чат приходит картинка
HIST_KEEP = 48


def init_stocks():
    market.setup()
    keep = {x[0] for x in STOCKS}
    for old in db.execute("SELECT * FROM stocks").fetchall():        # убрали компанию из списка: возвращаем стоимость акций
        if old["sym"] not in keep:
            for h in db.execute("SELECT * FROM holdings WHERE sym=?", (old["sym"],)).fetchall():
                db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (int(old["price"] * h["qty"]), h["user_id"]))
            db.execute("DELETE FROM holdings WHERE sym=?", (old["sym"],))
            db.execute("DELETE FROM stock_hist WHERE sym=?", (old["sym"],))
            db.execute("DELETE FROM stocks WHERE sym=?", (old["sym"],))
    for sym, name, base, vol, sens, _al in STOCKS:
        if not db.execute("SELECT 1 FROM stocks WHERE sym=?", (sym,)).fetchone():
            db.execute("INSERT INTO stocks(sym,name,price,prev,base,vol,sens,updated) VALUES(?,?,?,?,?,?,?,?)",
                       (sym, name, base, base, base, vol, sens, time.time()))
            db.execute("INSERT INTO stock_hist(sym,ts,price) VALUES(?,?,?)", (sym, time.time(), base))
    db.commit()


def find_stock(q):
    q = (q or "").strip().lower()
    if not q:
        return None
    al = {x[0]: x[5] for x in STOCKS}
    for s in db.execute("SELECT * FROM stocks").fetchall():
        if s["sym"].lower() == q or s["name"].lower() == q or q in al.get(s["sym"], ()):
            return s
    pref = [s for s in db.execute("SELECT * FROM stocks").fetchall() if len(q) >= 3 and s["name"].lower().startswith(q)]
    if len(pref) == 1:
        return pref[0]
    return None


def history(sym, n=HIST_KEEP):
    rows = db.execute("SELECT price FROM stock_hist WHERE sym=? ORDER BY ts DESC LIMIT ?", (sym, n)).fetchall()
    return [r["price"] for r in reversed(rows)]


def _market_state(key, value):
    # state_set commits immediately. These values belong to the same transaction as the quotes.
    db.execute("INSERT INTO state(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, str(value)))


def _activity_bias():
    """Отклонение числа сообщений от среднего за интервал."""
    total = db.execute("SELECT COALESCE(SUM(total),0) FROM users").fetchone()[0]
    last = float(state_get("stk_total") or total)
    avg = float(state_get("stk_avg") or 0)
    delta = max(0, total - last)
    _market_state("stk_total", total)
    _market_state("stk_avg", delta if avg == 0 else avg * .8 + delta * .2)
    return max(-1., min(1., (delta-avg)/(avg+10))) if avg else 0.


def tick_prices(force=False):
    """Один расчёт за 45 минут. Цена, история и отметка времени сохраняются вместе."""
    from services.market_prices import next_price
    from services import market_stories
    ts = time.time()
    if not force and ts - float(state_get("stk_tick") or 0) < STOCK_TICK_SEC:
        return []
    out = []
    with db:
        _market_state("stk_tick", ts)
        act = _activity_bias()
        stocks = db.execute("SELECT * FROM stocks").fetchall()
        closes = {}
        for s in stocks:
            symbol = s["sym"]
            h = db.execute("SELECT price FROM stock_hist WHERE sym=? ORDER BY ts DESC,rowid DESC LIMIT 1",
                           (symbol,)).fetchone()
            close = h["price"] if h else s["price"]
            closes[symbol] = close
        story = market_stories.begin(db, ts, closes)
        for s in stocks:
            symbol = s["sym"]
            close = closes[symbol]
            impact = story.effect(symbol) if story else 0.
            new = next_price(s, close, ts / STOCK_TICK_SEC, act, market.demand(symbol, ts), impact)
            db.execute("UPDATE stocks SET prev=?, price=?, updated=? WHERE sym=?", (close, new, ts, symbol))
            db.execute("INSERT INTO stock_hist(sym,ts,price) VALUES(?,?,?)", (symbol, ts, new))
            db.execute("DELETE FROM stock_hist WHERE sym=? AND ts<?", (symbol, ts-604800))
            out.append((s, close, new))
        market_stories.finish(db, story, {s["sym"]: new for s, _, new in out})
        market.report(out)
    return out


def spent_today(uid):
    r = db.execute("SELECT spent FROM stock_day WHERE user_id=? AND day=?", (uid, today())).fetchone()
    return r["spent"] if r else 0


def holding(uid, sym):
    return db.execute("SELECT * FROM holdings WHERE user_id=? AND sym=?", (uid, sym)).fetchone()


def admin_move(target, pct, up):
    """Владелец двигает цены: target — тикер/название или None (все). -> список (акция, старая, новая)."""
    out = []
    rows = [find_stock(target)] if target else db.execute("SELECT * FROM stocks").fetchall()
    for s in rows:
        if not s:
            continue
        k = pct if pct else random.uniform(0.10, 0.25)
        k = k * random.uniform(0.85, 1.15) if not pct and not target else k
        new = round(max(s["base"] * 0.2, min(s["base"] * 4, s["price"] * (1 + k if up else 1 - k))), 2)
        db.execute("UPDATE stocks SET prev=?, price=?, updated=? WHERE sym=?", (s["price"], new, time.time(), s["sym"]))
        db.execute("INSERT INTO stock_hist(sym,ts,price) VALUES(?,?,?)", (s["sym"], time.time(), new))
        out.append((s, float(s["price"]), new))
        from services.stock_news import remember
        remember(s["sym"], up)
    db.commit()
    return out


def admin_reset(target):
    """Вернуть цену акции (или всех) к исходной. -> список (акция, старая, новая)."""
    out = []
    rows = [find_stock(target)] if target else db.execute("SELECT * FROM stocks").fetchall()
    for s in rows:
        if not s:
            continue
        new = float(s["base"])
        db.execute("UPDATE stocks SET prev=?, price=?, updated=? WHERE sym=?", (s["price"], new, time.time(), s["sym"]))
        db.execute("INSERT INTO stock_hist(sym,ts,price) VALUES(?,?,?)", (s["sym"], time.time(), new))
        out.append((s, float(s["price"]), new))
    db.commit()
    return out


def pop_event():
    return ""


def buy_stock(uid, s, qty):
    """-> (ok, текст ошибки или стоимость)"""
    cost = (round(s["price"] * 100) * qty + 99) // 100
    row = urow(uid)
    h = holding(uid, s["sym"])
    have = h["qty"] if h else 0
    if qty < 1:
        return False, "Количество должно быть больше нуля"
    if have + qty > STOCK_MAX_QTY:
        return False, f"Максимум {STOCK_MAX_QTY} акций одной компании (у тебя {have})"
    if spent_today(uid) + cost > STOCK_DAY_LIMIT:
        return False, f"Лимит вложений в сутки: {STOCK_DAY_LIMIT} (сегодня уже {spent_today(uid)})"
    if (row["coins"] or 0) < cost:
        return False, f"Не хватает: нужно {cost}, у тебя {row['coins'] or 0}"
    with db:
        db.execute("UPDATE users SET coins=coins-? WHERE user_id=?", (cost, uid))
        db.execute("INSERT INTO holdings(user_id,sym,qty,cost) VALUES(?,?,?,?) "
                   "ON CONFLICT(user_id,sym) DO UPDATE SET qty=qty+?, cost=cost+?", (uid, s["sym"], qty, cost, qty, cost))
        db.execute("INSERT INTO stock_day(user_id,day,spent) VALUES(?,?,?) "
                   "ON CONFLICT(user_id,day) DO UPDATE SET spent=spent+?", (uid, today(), cost, cost))
        market.record(uid, s, qty, cost)
    return True, cost


def sell_stock(uid, s, qty):
    """-> (ok, (выручка после комиссии, прибыль, комиссия) или ошибка)"""
    h = holding(uid, s["sym"])
    if not h or h["qty"] < 1:
        return False, "У тебя нет акций этой компании"
    qty = min(qty, h["qty"])
    if qty < 1:
        return False, "Количество должно быть больше нуля"
    part_cost = h["cost"] * qty // h["qty"]
    with db:
        net, fee = market.settle(uid, s["price"], qty, STOCK_FEE)
        profit = net - part_cost
        db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (net, uid))
        if qty == h["qty"]:
            db.execute("DELETE FROM holdings WHERE user_id=? AND sym=?", (uid, s["sym"]))
        else:
            db.execute("UPDATE holdings SET qty=qty-?, cost=cost-? WHERE user_id=? AND sym=?", (qty, part_cost, uid, s["sym"]))
        db.execute("INSERT INTO investors(user_id,profit) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET profit=profit+?",
                   (uid, profit, profit))
        market.record(uid, s, -qty, net, fee, profit)
    return True, (net, profit, fee, qty)


_last_micro = [0.0]



def micro_tick(min_gap=4.0):
    """Мелкие движения цены между тиками (пока кто-то смотрит табло). Цены настоящие: по ним идут сделки."""
    now_ = time.time()
    if now_ - _last_micro[0] < min_gap:
        return False
    _last_micro[0] = now_
    for s in db.execute("SELECT * FROM stocks").fetchall():
        h = db.execute("SELECT price FROM stock_hist WHERE sym=? ORDER BY ts DESC,rowid DESC LIMIT 1", (s["sym"],)).fetchone()
        anchor = h["price"] if h else s["base"]
        phase = sum(i * ord(ch) for i, ch in enumerate(s["sym"], 1))
        new = round(anchor * (1 + 0.001 * math.sin(now_ / 45 + phase)), 2)
        db.execute("UPDATE stocks SET price=?, updated=? WHERE sym=?", (new, now_, s["sym"]))
    db.commit()
    return True
