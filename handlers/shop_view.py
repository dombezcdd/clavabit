"""Витрина подарков. Цены и ограничения берём из сервиса покупок."""
from database.db import db
from services.economy import (_stars_col, coins_of, item_stars, name_stars, shop_price,
                              high_blocked, biz_blocked, BIZ_MAX_GIFT_STARS, HIGH_STARS)


def amount(n):
    suffix = "ов" if 11 <= n % 100 <= 14 else {1:"", 2:"а", 3:"а", 4:"а"}.get(n % 10, "ов")
    return f"{n:,}".replace(",", " ") + " славКоин" + suffix


def product(uid, it, balance):
    star = item_stars(it)
    name = " ".join(it["name"].split())
    if star and star != name_stars(name):
        name += f" · {star} ⭐"
    reason = ""
    if high_blocked(it):
        reason = f"Подарки от {HIGH_STARS} ⭐ временно недоступны"
    elif biz_blocked(uid,it):
        reason = f"С бизнесом можно до {BIZ_MAX_GIFT_STARS} ⭐" if star else "Номинал не указан"
    if not isinstance(it["price"],int) or not 1 <= it["price"] <= 10**15:
        return name,"Цена уточняется","Пока недоступен"
    price = shop_price(it)
    detail = amount(price)
    if not reason and balance < price:
        reason = "Не хватает " + amount(price-balance)
    return name, detail, reason

GIFTS = (("🧸 Мишка", ("мишк", "медвед", "медвеж", "🧸")),
         ("🌹 Роза", ("роза","розу","🌹")),
         ("💐 Цветы", ("цветы","букет","💐")))


def catalog():
    """Use actual shop ids and denominations. Never invent stock or prices."""
    _stars_col()
    rows = db.execute("SELECT * FROM shop_items WHERE active=1 ORDER BY id").fetchall()
    result = []
    for label, names in GIFTS:
        options = [it for it in rows if 1 <= item_stars(it) <= 50 and
                   any(tag in it["name"].casefold() for tag in names)]
        if options:
            result.append((label, options[0]))
    return result

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from handlers.game_cover import VIDEO, show


def panel(uid):
    balance = coins_of(uid)
    lines = ["💰 Баланс · " + amount(balance)]
    keys = []
    for label, item in catalog():
        _, detail, reason = product(uid, item, balance)
        title = f"{label} · {item_stars(item)} ⭐"
        lines.append(title + "\n" + detail + ("\n" + reason if reason else ""))
        keys.append(B(label, callback_data=f"shop:open:{uid}:{item['id']}"))
    if len(lines) == 1:
        lines.append("Сейчас нет доступных подарков. Загляни позже.")
    if keys:
        lines.append("Выбери подарок. Владелец отправит его после оформления заказа.")
    caption = "\n\n".join(lines)
    kb = K([keys]) if keys else None
    return caption, kb


async def storefront(update):
    msg = update.effective_message
    caption, kb = panel(update.effective_user.id)
    return await show(msg, kb, lambda: msg.reply_text(caption, reply_markup=kb),
                      video=VIDEO.with_name("shop.mp4"), caption=caption)

async def button(update, context):
    from config import ALLOWED
    from core.utils import disp, touch, owner_mention, link, esc
    from services.finance import GIFT_PAUSE_H, GIFT_VAT
    from services.economy import purchase_gift
    from telegram.error import BadRequest
    import time
    import secrets

    q = update.callback_query
    m, me = q.message, q.from_user
    parts = q.data.split(":")
    if not m or m.chat_id not in ALLOWED or len(parts)!=4 or parts[2]!=str(me.id):
        return await q.answer("Открой свой магазин командой «магазин».", show_alert=True)
    act, key = parts[1], parts[3]
    slot = (m.chat_id, m.message_id)
    now = time.monotonic()
    pending = context.user_data.setdefault("shop_confirm", {})
    for old in list(pending):
        if pending[old][0] <= now:
            del pending[old]

    async def edit(text, keyboard=None):
        try:
            if m.animation:
                await q.edit_message_caption(caption=text, reply_markup=keyboard)
            else:
                await q.edit_message_text(text, reply_markup=keyboard)
        except BadRequest as exc:
            if "message is not modified" not in str(exc).casefold():
                raise

    if act=="back":
        pending.pop(slot,None)
        await q.answer()
        return await edit(*panel(me.id))
    if act=="buy":
        ticket = pending.get(slot)
        if not ticket or ticket[1]!=key:
            return await q.answer("Подтверждение устарело. Открой магазин заново.", show_alert=True)
        del pending[slot]
        key = str(ticket[2])
    elif act!="open":
        return await q.answer()
    selected = next(((label,it) for label,it in catalog() if str(it["id"])==key),None)
    if not selected:
        await q.answer("Товар недоступен.",show_alert=True)
        return await edit(*panel(me.id))
    label, item = selected
    balance = coins_of(me.id)
    _, detail, reason = product(me.id,item,balance)
    if reason:
        await q.answer(reason,show_alert=True)
        return await edit(*panel(me.id))
    price = shop_price(item)
    snapshot = (item["id"],item["name"],item_stars(item),price)
    if act=="open":
        token = secrets.token_hex(6)
        pending[slot]=(now+180,token,*snapshot)
        await q.answer()
        title = f"{label} · {item_stars(item)} ⭐"
        caption = (f"{title}\n\nЦена · {detail}\nОстанется · {amount(balance-price)}"
                   f"\n\nСледующий подарок через {GIFT_PAUSE_H} ч. На этот срок налог на зарплату вырастет на {int(GIFT_VAT*100)} п. п."
                   "\n\nПодарок отправит владелец.")
        keyboard = K([[B("Подтвердить покупку",callback_data=f"shop:buy:{me.id}:{token}")],
                      [B("Назад",callback_data=f"shop:back:{me.id}:0")]])
        return await edit(caption,keyboard)
    if ticket[2:]!=snapshot:
        await q.answer("Цена или подарок изменились. Проверь ещё раз.",show_alert=True)
        return await edit(*panel(me.id))
    touch(me)
    try:
        oid, it, paid = purchase_gift(me.id,disp(me),item["id"],m.chat_id,m.message_id,expected=snapshot)
    except ValueError as exc:
        await q.answer(str(exc)[:190],show_alert=True)
        return await edit(*panel(me.id))
    notice = (f"✅ Заказ №{oid} · {label} · {item_stars(it)} ⭐\n"
              f"{link(me.id,disp(me))} · {esc(it['name'])}\n"
              f"Списано · {amount(paid)}\nОсталось · {amount(coins_of(me.id))}\n\n"
              f"{owner_mention()}, отправь подарок участнику.")
    from telegram.error import TelegramError
    try:
        await q.answer("Заказ оформлен")
    except TelegramError:
        pass
    try:
        await m.reply_text(notice,parse_mode="HTML")
    finally:
        await edit(f"✅ Заказ №{oid} · {label}\nПодарок отправит владелец.")
