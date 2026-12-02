# -*- coding: utf-8 -*-
"""Монеты и цены."""

from config import SHOP_PRICE_MULT
from core.utils import urow
from database.db import db


# ============================ МОНЕТЫ, МАГАЗИН, ЖАЛОБЫ ============================
COIN = "славКоин"


BONUS_BASE = 20


def give_coins(uid, n, commit=True):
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
    from database.db import db
    try:
        db.execute("ALTER TABLE shop_items ADD COLUMN stars INTEGER DEFAULT 0")
        db.commit()
    except Exception:
        pass


def item_stars(it):
    """Цена подарка в звёздах (0 — владелец ещё не указал)."""
    try:
        return int(it["stars"] or 0)
    except Exception:
        return 0


def biz_blocked(uid, it):
    """True, если у игрока есть бизнес, а подарок дороже лимита или цена в звёздах не указана
    (раньше неуказанная цена = 0 и лимит обходился)."""
    from services.jobs import has_business
    if not has_business(uid):
        return False
    st = item_stars(it) if it is not None else 0
    return st <= 0 or st > BIZ_MAX_GIFT_STARS
