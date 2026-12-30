"""Two human decisions, one atomic handover."""
from html import escape
from datetime import datetime
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as KB
from telegram.error import TelegramError

from config import ALLOWED
from database.db import db
from services import clan_transfer as transfers
from services.clan_hq import MSK

PATTERN = r"^cgive:(?:confirm|accept|decline|cancel):[a-zA-Z0-9_-]{16}$"


def _key(offer, action, label):
    return B(label, callback_data=f"cgive:{action}:{offer.token}")


def _player(uid):
    row = db.execute("SELECT name, username FROM users WHERE user_id=?", (uid,)).fetchone()
    title = ("@"+row[1] if row[1] else row[0]) if row else None
    label = " ".join((title or "Участник").split())[:42]
    return f'<a href="tg://user?id={uid}">{escape(label)}</a> · {uid}'


def _deadline(offer):
    return datetime.fromtimestamp(offer.expires, MSK).strftime("%H:%M:%S МСК")


async def prompt(update, target, clan):
    msg = update.effective_message
    uid = update.effective_user.id
    offer = transfers.start(db, update.effective_chat.id, uid, target)
    text = (f"<b>Передать клан «{escape(clan)}»?</b>\n\n"
            f"Новый глава · {_player(target)}\n\n"
            "После принятия ты станешь обычным участником и потеряешь права главы. "
            "Вернуть их сможет только новый глава.\n\n"
            f"Оба подтверждения нужны до {_deadline(offer)}.")
    await msg.reply_text(text,parse_mode="HTML",reply_markup=KB([[
        _key(offer,"confirm","Подтвердить передачу"),_key(offer,"cancel","Отмена")]]))


async def callback(update, context):
    q = update.callback_query
    chat = update.effective_chat.id
    if chat not in ALLOWED or q.from_user.is_bot:
        return await q.answer("Действие недоступно.", show_alert=True)
    _,action,token = q.data.split(":")
    try:
        offer = transfers.decide(db,chat,q.from_user.id,token,action)
    except ValueError as exc:
        return await q.answer(str(exc), show_alert=True)
    try:
        await q.answer()
    except TelegramError:
        pass
    clan = escape(db.execute("SELECT name FROM clans WHERE id=?", (offer.cid,)).fetchone()[0])
    kb = None
    if action == "confirm":
        text = (f"<b>Клан «{clan}»</b>\n\n{_player(offer.member)}, принять права главы?\n"
                f"До твоего согласия кланом управляет прежний глава.\n\nОтвет до {_deadline(offer)}.")
        kb = KB([[_key(offer,"accept","Принять клан"), _key(offer,"decline","Отказаться")],
                 [_key(offer,"cancel","Отозвать предложение")]])
    elif action == "accept":
        text = f"<b>Клан «{clan}» передан</b>\n\nНовый глава · {_player(offer.member)}"
    else:
        text = ("Глава отменил передачу." if action == "cancel" else "Участник отказался.") + " Права не изменились."
    try:
        await q.edit_message_text(text,reply_markup=kb,parse_mode="HTML")
    except TelegramError:
        await q.message.reply_text(text,reply_markup=kb,parse_mode="HTML")
