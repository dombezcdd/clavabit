# -*- coding: utf-8 -*-
"""Монеты и цены."""

import re
import time

from config import SHOP_PRICE_MULT
from core.utils import urow
from database.db import db


# ============================ МОНЕТЫ, МАГАЗИН, ЖАЛОБЫ ============================
COIN = "славКоин"


BONUS_BASE = 20


def give_coins(uid, n, commit=True):
    if n > 0:
        try:
            from services.contest import adjust_income, note_earn
            n = adjust_income(uid, n)           # штраф победителя конкурса: −30% дохода
            note_earn(uid, n)
        except Exception:
            pass
    db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (n, uid))
    if commit:
        db.commit()


def coins_of(uid):
    r = urow(uid)
    return (r["coins"] or 0) if r else 0


SHOP_EXTRA = 15      # надбавка к цене каждого подарка в магазине


def shop_price(it):
    mult = SHOP_PRICE_MULT
    try:
        from services.events import ev_on
        if ev_on("shop"):
            mult *= 0.8
    except Exception:
        pass
    return max(1, int(it["price"] * mult)) + SHOP_EXTRA


BIZ_MAX_GIFT_STARS = 50     # владельцам бизнеса нельзя покупать подарки дороже этого (в звёздах)


def _stars_col():
    if not any(r[1] == "stars" for r in db.execute("PRAGMA table_info(shop_items)")):
        db.execute("ALTER TABLE shop_items ADD COLUMN stars INTEGER DEFAULT 0")


_STAR_UNIT = r"(?:[⭐🌟]\ufe0f?|зв[её]зд(?:а|ы|у)?\b)"


def name_stars(name):
    """Only an unambiguous Star label in the catalog name, never the coin price."""
    if not isinstance(name, str) or len(re.findall(_STAR_UNIT, name, re.I)) != 1:
        return 0
    # Accept both "Роза 25 ⭐" and "Роза ⭐25", including bracketed labels.
    sep = r"(?:^|[\s(\[·:|•])"
    end = r"\s*[\])]*\s*$"
    m = re.search(sep + r"([0-9]{1,9})\s*" + _STAR_UNIT + end, name, re.I)
    if not m:
        m = re.search(sep + r"[⭐🌟]\ufe0f?\s*([0-9]{1,9})" + end, name)
    if not m or re.search(r"(?:[0-9]|[.,/+\-–])\s*$", name[:m.start()]):
        return 0
    return int(m[1])


def item_stars(it):
    if it is None:
        return 0
    raw = it["stars"] if "stars" in it.keys() else None
    if raw is None or str(raw).strip() in ("", "0"):
        return name_stars(it["name"]) if "name" in it.keys() else 0
    m = re.fullmatch(r"\s*([0-9]{1,9})\s*(?:" + _STAR_UNIT + r")?\s*", str(raw), re.I)
    return int(m[1]) if m else 0


def _receipts():
    _stars_col()
    db.execute("""CREATE TABLE IF NOT EXISTS shop_receipt(
        order_id INTEGER PRIMARY KEY, product INTEGER NOT NULL, nominal INTEGER NOT NULL,
        source_chat INTEGER, source_message INTEGER, UNIQUE(source_chat,source_message))""")


def order_product(order_id, name):
    """New orders retain their exact product even if the shop later reuses a name."""
    _receipts()
    receipt = db.execute("SELECT product, nominal FROM shop_receipt WHERE order_id=?", (order_id,)).fetchone()
    if receipt:
        if receipt["nominal"] > 0:
            return {"stars": receipt["nominal"]}
        return db.execute("SELECT * FROM shop_items WHERE id=?", (receipt["product"],)).fetchone()
    rows = db.execute("SELECT * FROM shop_items WHERE name=?", (name,)).fetchall()
    if len({item_stars(row) for row in rows}) > 1:
        raise ValueError("У старого заказа несколько возможных номиналов. Попроси владельца проверить заказ.")
    return rows[0] if rows else {"name": name, "stars": 0}


HIGH_STARS = 100            # подарки от этой цены (в звёздах) можно временно запретить


def high_ban_on():
    """«запрет дорогих авто» (по умолчанию): подарки от 100⭐ недоступны, пока идёт конкурс; «вкл» — всегда; «выкл» — никогда."""
    from database.state import state_get
    mode = state_get("gift_ban") or "auto"
    if mode == "1":
        return True
    if mode == "0":
        return False
    try:
        from services.contest import active
        return active()
    except Exception:
        return False


def high_blocked(it):
    return it is not None and high_ban_on() and item_stars(it) >= HIGH_STARS


HIGH_MSG = f"🔒 На время конкурса подарки от {HIGH_STARS}⭐ недоступны. Выбери подарок подешевле или дождись итогов"


def biz_blocked(uid, it):
    """True, если у игрока есть бизнес, а подарок дороже лимита или цена в звёздах не указана
    (раньше неуказанная цена = 0 и лимит обходился)."""
    from services.jobs import has_business
    if not has_business(uid):
        return False
    st = item_stars(it) if it is not None else 0
    return st <= 0 or st > BIZ_MAX_GIFT_STARS


def purchase_gift(uid, name, product, chat, mid, *, expected=None):
    from services.finance import mark_gift_bought
    from core.durations import fmt_minutes
    _receipts()
    nested = db.in_transaction
    db.execute("SAVEPOINT gift_buy" if nested else "BEGIN IMMEDIATE")
    try:
        prior = db.execute("SELECT order_id FROM shop_receipt WHERE source_chat=? AND source_message=?",
                           (chat, mid)).fetchone()
        if prior:
            raise ValueError(f"Заказ №{prior[0]} уже создан. Повторного списания нет.")
        it = db.execute("SELECT * FROM shop_items WHERE id=? AND active=1", (product,)).fetchone()
        if not it:
            raise ValueError("Нет такого товара. Посмотри номера в «магазин».")
        if high_blocked(it):
            raise ValueError(HIGH_MSG)
        stars = item_stars(it)
        if not 1 <= stars <= 50:
            raise ValueError("В магазине доступны подарки с номиналом от 1 до 50 ⭐.")
        if biz_blocked(uid, it):
            if not stars:
                raise ValueError(f"У товара №{product} не указан номинал. Попроси владельца указать звёзды для этого товара.")
            raise ValueError(f"Номинал подарка · {stars} ⭐. Для владельцев бизнеса лимит {BIZ_MAX_GIFT_STARS} ⭐.")
        if not isinstance(it["price"], int) or not 1 <= it["price"] <= 10**15:
            raise ValueError("Владельцу нужно проверить цену товара в монетах.")
        price = shop_price(it)
        if expected is not None and expected != (it["id"], it["name"], stars, price):
            raise ValueError("Цена или подарок изменились. Проверь ещё раз.")
        now = time.time()
        user = db.execute("SELECT coins, gift_until FROM users WHERE user_id=?", (uid,)).fetchone()
        if user is None:
            raise ValueError("Не нашёл профиль. Напиши «баланс» и попробуй ещё раз.")
        left = (user["gift_until"] or 0) - now
        if left > 0:
            raise ValueError(f"После покупки действует пауза. Осталось {fmt_minutes(int(left // 60) + 1)}.")
        balance = user["coins"] or 0
        if balance < price:
            raise ValueError(f"Не хватает {price - balance} {COIN}. Цена · {price}, баланс · {balance}.")
        db.execute("UPDATE users SET coins=coins-? WHERE user_id=?", (price, uid))
        mark_gift_bought(uid)
        oid = db.execute("""INSERT INTO orders(user_id,name,item,price,created,status)
                            VALUES(?,?,?,?,?,'new')""", (uid, name, it["name"], price, now)).lastrowid
        db.execute("INSERT INTO shop_receipt(order_id,product,nominal,source_chat,source_message) VALUES(?,?,?,?,?)",
                   (oid, product, stars, chat, mid))
        if nested:
            db.execute("RELEASE gift_buy")
        else:
            db.commit()
    except BaseException:
        if nested:
            db.execute("ROLLBACK TO gift_buy")
            db.execute("RELEASE gift_buy")
        else:
            db.rollback()
        raise
    return oid, it, price
