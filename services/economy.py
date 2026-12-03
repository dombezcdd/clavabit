# -*- coding: utf-8 -*-
"""Монеты и цены."""

from config import SHOP_PRICE_MULT
from core.utils import urow
from database.db import db


# ============================ МОНЕТЫ, МАГАЗИН, ЖАЛОБЫ ============================
COIN = "славКоин"


BONUS_BASE = 20


BIZ_DAY_CAP = 400           # сколько славКоинов в сутки можно собрать с бизнеса (меняется: «лимит бизнеса N»)


def biz_cap():
    from database.state import state_get
    v = state_get("biz_day_cap")
    return int(v) if v and v.isdigit() and int(v) > 0 else BIZ_DAY_CAP


def biz_activity_mult(uid):
    """Доход бизнеса зависит от активности владельца в чате за вчера и сегодня. -> (множитель, заметка)"""
    from datetime import timedelta
    from config import FMT
    from core.utils import now
    n = now()
    days = (n.strftime(FMT), (n - timedelta(days=1)).strftime(FMT))
    r = db.execute("SELECT COALESCE(SUM(cnt),0) c FROM daily WHERE user_id=? AND day IN (?,?)", (uid, *days)).fetchone()
    c = r["c"] if r else 0
    if c >= 15:
        return 1.0, ""
    if c >= 5:
        return 0.75, f"💤 Мало активности в чате (сообщений за 2 дня: {c}): доход −25%. Пиши в чат, чтобы получать полный доход"
    return 0.4, f"💤 Ты почти не пишешь в чат (сообщений за 2 дня: {c}): доход −60%. Пиши в чат, чтобы получать полный доход"


def biz_day_take(uid, income):
    """Дневной лимит дохода бизнеса. -> (сколько можно получить, заметка)."""
    from core.utils import today
    db.execute("CREATE TABLE IF NOT EXISTS biz_day(user_id INTEGER, day TEXT, got INTEGER DEFAULT 0, PRIMARY KEY(user_id, day))")
    d = today()
    r = db.execute("SELECT got FROM biz_day WHERE user_id=? AND day=?", (uid, d)).fetchone()
    got = r["got"] if r else 0
    cap = biz_cap()
    left = cap - got
    if left <= 0:
        return 0, f"⛔ Дневной лимит дохода бизнеса исчерпан ({cap} {COIN}). Завтра доход снова пойдёт"
    take = min(income, left)
    db.execute("INSERT INTO biz_day(user_id, day, got) VALUES(?,?,?) ON CONFLICT(user_id, day) DO UPDATE SET got=got+?",
               (uid, d, take, take))
    note = f"⚠️ Дневной лимит бизнеса: получено {take} из {income} (лимит {cap}/сутки)" if take < income else ""
    return take, note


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
