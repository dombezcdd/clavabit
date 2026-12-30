"""Личная покупка тега для основного чата."""
import logging
import re
import time

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K, LabeledPrice
from telegram.error import TelegramError

from config import CHAT_ID, OWNER_ID, OWNER_USERNAME
from core.utils import is_owner
from database.db import db
from database.state import state_get
from services import member_tags as tags

log = logging.getLogger(__name__)
PREFIX = "mytag:"
SUPPORT = "Помощь с оплатой · @" + OWNER_USERNAME.lstrip("@") + ". Укажи номер заказа."


def prices(edit=False):
    return K([[B(f"{label} · {tags.price(key)} ⭐",
                 callback_data=PREFIX+("edit:" if edit else "buy:")+key)]
              for key, (label, _, _) in tags.TERMS.items()] +
             [[B("Назад", callback_data=PREFIX+"home")]])


async def menu(update, context):
    m = update.effective_message
    if update.effective_chat.type != "private":
        return await m.reply_text("Открой личку бота и напиши «донат».")
    context.user_data.pop("tag_step", None)
    rows = [[B("Мой тег ↗", url=f"https://t.me/{context.bot.username}?start=mytag")],
            [B("Пополнить звёздики", callback_data=PREFIX+"packs")]]
    if is_owner(update.effective_user):
        rows.append([B("Изменить цены", callback_data=PREFIX+"prices")])
    await m.reply_text("⭐ Донат\n\nТег виден в профиле бота и рядом с именем в основном чате. "
                       "Оплата в Telegram Stars.", reply_markup=K(rows))


async def terms(update, context):
    context.user_data.pop("tag_step", None)
    uid = update.effective_user.id
    active = tags.current(uid)
    if active:
        return await update.effective_message.reply_text(
            f"Твой тег · {active}\nВ профиле и основном чате.")
    if tags.busy(uid):
        return await update.effective_message.reply_text(
            "У тебя уже есть тег или незавершённый платёж. Помощь в /paysupport.")
    await update.effective_message.reply_text("Мой тег · выбери срок\n\nДо 16 символов без эмодзи. "
        "Только для своего аккаунта. Без автопродления.", reply_markup=prices())


async def callback(update, context):
    q = update.callback_query
    if not q.message or q.message.chat.type != "private" or q.message.chat.id != q.from_user.id:
        return await q.answer("Открой личку бота.")
    await q.answer()
    context.user_data.pop("tag_step", None)
    act, _, term = q.data.removeprefix(PREFIX).partition(":")
    if act == "home":
        return await menu(update, context)
    if act == "packs":
        from handlers.payments import show_packs
        return await show_packs(update, context)
    if act in ("prices","edit") and not is_owner(q.from_user):
        return
    if act == "prices":
        return await q.message.reply_text("Выбери цену для изменения.", reply_markup=prices(True))
    if act not in ("buy","edit") or term not in tags.TERMS:
        return
    context.user_data["tag_step"] = (act, term, time.time()+600)
    prompt = ("Введи новую цену в Telegram Stars." if act == "edit" else
              "Напиши свой тег. Подойдут буквы, цифры, пробел и дефис. До 16 символов.")
    await q.message.reply_text(f"{tags.TERMS[term][0]} · {tags.price(term)} ⭐\n\n{prompt}\n\nДля выхода напиши «отмена».")


async def eligible(bot, uid):
    if not hasattr(bot, "set_chat_member_tag"):
        raise ValueError("Теги временно недоступны. Оплата отключена.")
    me = await bot.get_chat_member(CHAT_ID, bot.id)
    if not getattr(me, "can_manage_tags", False):
        raise ValueError("Боту нужно право управлять тегами в группе. Счёт не выставлен.")
    member = await bot.get_chat_member(CHAT_ID, uid)
    if member.status != "member":
        raise ValueError("Тег доступен обычным участникам основного чата.")
    return getattr(member, "tag", None) or ""


async def private_text(update, context):
    m, me = update.effective_message, update.effective_user
    if update.effective_chat.type != "private":
        return False
    raw = m.text.strip()
    low = raw.casefold()
    if low in ("донат", "⭐ донат"):
        await menu(update, context)
        return True
    step = context.user_data.get("tag_step")
    if step and time.time() >= step[2]:
        context.user_data.pop("tag_step", None)
        step = None
    if step and raw.startswith(("📋","🎮","💞","💼","🛠","🤝","ℹ","⚙")):
        context.user_data.pop("tag_step", None)
        return False
    if step and low == "отмена":
        context.user_data.pop("tag_step", None)
        await m.reply_text("Отменено.")
        return True
    command = re.fullmatch(r"цена тег (7д|30д|навсегда) ([0-9]{1,5})", low)
    try:
        if command or (step and step[0] == "edit"):
            if not is_owner(me):
                return False
            term, amount = command.groups() if command else (step[1], raw)
            if not re.fullmatch("[0-9]{1,5}", amount):
                raise ValueError("Введи цену целым числом или напиши «отмена».")
            tags.set_price(term, int(amount))
            context.user_data.pop("tag_step", None)
            await m.reply_text(f"Цена сохранена · {tags.TERMS[term][0]} · {int(amount)} ⭐", reply_markup=prices(True))
            return True
        if not step:
            return False
        term = step[1]
        tag = tags.validate(raw)
        previous = await eligible(context.bot, me.id)
        if previous == tag:
            raise ValueError("Такой тег уже стоит в чате. Выбери другой.")
        order = tags.create(me.id, CHAT_ID, term, tag, previous)
        context.user_data.pop("tag_step", None)
        await context.bot.send_invoice(chat_id=me.id, title="Личный тег · "+tag,
             description="В профиле и основном чате · "+tags.TERMS[term][0]+
                 ". Заменит текущий тег. Счёт действует 15 минут. Помощь в /paysupport.",
             payload=PREFIX+order["token"], provider_token="", currency="XTR",
             start_parameter="mytag", prices=[LabeledPrice("Личный тег", order["xtr"])])
    except ValueError as exc:
        await m.reply_text(str(exc))
    except TelegramError:
        await m.reply_text("Не получилось проверить группу или отправить счёт. Попробуй позже.")
    return True


async def precheckout(q):
    ok = tags.checkout(q.invoice_payload.removeprefix(PREFIX), q.from_user.id,
                       q.currency, q.total_amount, CHAT_ID)
    if ok:
        return await q.answer(ok=True)
    await q.answer(ok=False, error_message="Счёт устарел или цена изменилась. Открой «донат» заново.")


async def tell(bot, uid, text):
    try:
        if uid:
            await bot.send_message(int(uid), text)
            return True
    except (ValueError, TelegramError):
        log.warning("Не удалось доставить уведомление о теге")
    return False


async def owner(bot, text):
    return await tell(bot, OWNER_ID or state_get("owner_id"), text)


async def support(update, context):
    await update.effective_message.reply_text(SUPPORT)


async def receipt(bot, order, retry=False):
    status = {"active":"Тег установлен", "refunded":"Оплата возвращена",
              "review":"Нужна проверка платежа"}[order["status"]]
    detail = (f"{status} · заказ {order['token'][:8]}\nТег «{order['tag']}» · "
              f"{tags.TERMS[order['term']][0]} · {order['xtr']} ⭐")
    if order["status"] == "review":
        detail_owner = detail+f"\nПлатёж · {order['charge']}"
    else:
        detail_owner = detail
    if await owner(bot, detail_owner+f"\nПокупатель · ID {order['uid']}"):
        with db:
            db.execute("UPDATE member_tag_orders SET notified=1 WHERE token=?", (order["token"],))
    if not retry:
        await tell(bot, order["uid"], detail+"\n"+SUPPORT)


async def refund(bot, uid, charge):
    try:
        return await bot.refund_star_payment(uid, charge)
    except TelegramError:
        return False


async def paid(update, context):
    bot = context.bot
    uid = update.effective_user.id
    sp = update.effective_message.successful_payment
    token = sp.invoice_payload.removeprefix(PREFIX)
    charge = sp.telegram_payment_charge_id
    decision = tags.receive(token, uid, sp.currency, sp.total_amount, charge, CHAT_ID)
    if decision == "duplicate":
        return
    if decision == "unmatched":
        done = await refund(bot, uid, charge)
        with db:
            db.execute("UPDATE member_tag_returns SET status=? WHERE charge=?",
                       ("refunded" if done else "review", charge))
        status = "Возврат выполнен" if done else "Нужно проверить возврат"
        await owner(bot, f"{status} · ID {uid} · платёж {charge}")
        return await tell(bot, uid, status+". "+SUPPORT)
    order = tags.get(token)
    try:
        previous = await eligible(bot, uid)
        installed = previous == order["previous"] and await bot.set_chat_member_tag(CHAT_ID,uid,order["tag"])
    except (TelegramError, ValueError):
        installed = False
    if installed:
        tags.activate(order)
    else:
        await reconcile(bot, order)
    await receipt(bot, tags.get(token))


async def reconcile(bot, order):
    # При таймауте Telegram мог применить тег до обрыва связи.
    try:
        member = await bot.get_chat_member(order["chat"], order["uid"])
        if getattr(member,"tag",None) == order["tag"]:
            tags.activate(order)
            return
    except TelegramError:
        pass
    done = await refund(bot, order["uid"], order["charge"])
    tags.transition(order["token"], "applying", "refunded" if done else "review")


async def tick(bot):
    now = int(time.time())
    with db:
        db.execute("DELETE FROM member_tag_orders WHERE status='new' AND created<=?", (now-900,))
        db.execute("UPDATE member_tag_orders SET status='expired' WHERE status='checkout' AND checked<=?", (now-900,))
    for order in db.execute("""SELECT * FROM member_tag_orders WHERE
          (status='active' AND ends>0 AND ends<=? AND checked<?) OR
          (status='applying' AND checked<?) ORDER BY checked LIMIT 10""",
          (now, now-60, now-120)).fetchall():
        if order["status"] == "applying":
            await reconcile(bot, order)
            await receipt(bot, tags.get(order["token"]))
            continue
        try:
            member = await bot.get_chat_member(order["chat"],order["uid"])
            if member.status == "member" and getattr(member,"tag",None) == order["tag"]:
                await bot.set_chat_member_tag(order["chat"],order["uid"],order["previous"])
        except TelegramError:
            with db:
                db.execute("UPDATE member_tag_orders SET checked=? WHERE token=?", (now,order["token"]))
            if order["checked"] < order["ends"]:
                await owner(bot, f"Не удалось снять тег · ID {order['uid']}. Проверь права бота.")
            log.warning("Не удалось снять тег, повторим позже")
            continue
        tags.transition(order["token"], "active", "ended")

    if now // 300 != getattr(tick, "last", None):
        for row in db.execute("""SELECT * FROM member_tag_returns WHERE status='pending'
                AND created<? LIMIT 5""", (now-120,)).fetchall():
            if await owner(bot, f"Проверь возврат · ID {row['uid']} · платёж {row['charge']}"):
                with db:
                    db.execute("UPDATE member_tag_returns SET status='review' WHERE charge=?",
                               (row["charge"],))
        tick.last = now // 300
        for row in db.execute("""SELECT * FROM member_tag_orders WHERE notified=0
           AND status IN ('active','refunded','review') AND checked < ?
           ORDER BY checked DESC LIMIT 5""", (now-60,)).fetchall():
            await receipt(bot, row, retry=True)
