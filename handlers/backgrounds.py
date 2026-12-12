"""Настройка только своей карточки в обычной личке с ботом."""
import asyncio
import re
import secrets
import time

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, MessageHandler, filters

from config import ALLOWED
from core.antispam import cooldown
from core.ranks import in_chat
from core.utils import touch
from services import profile_flow as flow
from services.flow_art import PRESETS, prepare_photo

DRAFT = "flow_draft"
CONSENT = "flow_photo_until"
# Не сохраняем загруженные файлы в user_data, БД или на диске до подтверждения.
_drafts = {}
_uploads = asyncio.Semaphore(2)


def register(app):
    private = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    command = filters.Regex(r"(?i)^(?:/start\s+flow|(?:/fon|фон)(?:\s+#[0-9a-f]{6})?)\s*$")
    upload = filters.CaptionRegex(r"(?i)^\s*фон\s*$")
    app.add_handler(MessageHandler(private & filters.TEXT & command, show))
    app.add_handler(MessageHandler(private & filters.PHOTO & upload, photo, block=False))
    app.add_handler(CallbackQueryHandler(button, pattern=r"^flow:"))


def _keyboard():
    colors = [B(label, callback_data="flow:" + key) for key, (label, _) in PRESETS.items()]
    return K([colors[:2], colors[2:],
              [B("Свой цвет", callback_data="flow:color"), B("Своё фото", callback_data="flow:photo")],
              [B("Вернуть Flow", callback_data="flow:reset")]])


async def _member(bot, uid):
    for cid in ALLOWED:
        if await in_chat(bot, cid, uid):
            return True
    return False


async def _me(update, context):
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.is_bot or msg.chat.type != "private" or msg.chat.id != user.id:
        return None
    if getattr(msg, "business_connection_id", None):
        return None
    if not await _member(context.bot, user.id):
        await msg.reply_text("Не удалось подтвердить участие в чате. Попробуй позже.")
        return None
    touch(user)
    return user.id


def _forget(uid, token=None):
    if token is None or _drafts.get(uid, (None,))[0] == token:
        _drafts.pop(uid, None)


async def _preview(msg, context, uid, value):
    _forget(uid)
    token = secrets.token_hex(6)
    if len(_drafts) >= 24:
        _forget(next(iter(_drafts)))
    _drafts[uid] = (token, value, time.monotonic() + 300)
    asyncio.get_running_loop().call_later(300, _forget, uid, token)
    kb = K([[B("Сохранить", callback_data="flow:save:" + token),
             B("Отмена", callback_data="flow:cancel:" + token)]])
    try:
        card = await flow.card(context.bot, uid, value)
        await msg.reply_photo(card, caption="Предпросмотр · выбор действует 5 минут", reply_markup=kb,
                              protect_content=True)
    except Exception:
        _forget(uid, token)
        await msg.reply_text("Предпросмотр недоступен. Фон не изменён.")


async def show(update, context):
    uid = await _me(update, context)
    if uid is None:
        return
    context.user_data.pop(DRAFT, None)
    context.user_data.pop(CONSENT, None)
    msg = update.message
    value = msg.text.strip().split()[-1]
    if value.startswith("#"):
        if not cooldown(("flow_preview", uid), 2):
            return await msg.reply_text("Подожди пару секунд.")
        return await _preview(msg, context, uid, (value[1:].upper(), None))
    await msg.reply_text("Фон профиля Flow\nВыбери оттенок волны или загрузи своё фото. "
                         "Перед сохранением ты увидишь карточку.", reply_markup=_keyboard())


async def button(update, context):
    q = update.callback_query
    await q.answer()
    uid = await _me(update, context)
    if uid is None:
        return
    msg = q.message
    action, _, token = q.data[5:].partition(":")
    context.user_data.pop(DRAFT, None)
    context.user_data.pop(CONSENT, None)
    if action in ("save", "cancel"):
        pending = _drafts.get(uid)
        if not pending or pending[0] != token or pending[2] <= time.monotonic():
            return await msg.reply_text("Этот вариант уже неактуален. Открой /fon ещё раз.")
        if action == "save":
            flow.save_background(uid, pending[1])
        _forget(uid)
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except TelegramError:
            pass
        return await msg.reply_text("Готово! Новый фон появится при следующем запросе профиля."
                                    if action == "save" else "Отменено. Фон не изменён.")
    if action == "color":
        return await msg.reply_text("Пришли цвет волны в формате «фон #8654E0».")
    if action == "photo":
        if not flow.uploads_enabled():
            return await msg.reply_text("Проверка фото пока не подключена. Выбери цвет или готовый фон.",
                                        reply_markup=_keyboard())
        context.user_data[CONSENT] = time.monotonic() + 300
        return await msg.reply_text(
            "Пришли одно горизонтальное фото с подписью «фон» в течение 5 минут. "
            "Лучше всего подходит размер 1000 × 460. Края обрежутся, текст будет слева.\n\n"
            "Без контента 18+. Отправляя фото, ты соглашаешься передать обрезанную картинку "
            "в OpenAI для проверки. Она появится в профиле только после сохранения. "
            "Чтобы отменить, отправь /fon.")
    if action in PRESETS or action == "reset":
        if not cooldown(("flow_preview", uid), 2):
            return await msg.reply_text("Подожди пару секунд.")
        choice = flow.DEFAULT if action == "reset" else (PRESETS[action][1], None)
        await _preview(msg, context, uid, choice)


async def photo(update, context):
    msg = update.message
    if msg.business_connection_id:
        return
    if context.user_data.pop(CONSENT, 0) <= time.monotonic():
        return await msg.reply_text("Сначала выбери /fon → «Своё фото».")
    ticket = secrets.token_hex(6)
    context.user_data[DRAFT] = ticket
    uid = await _me(update, context)
    if uid is None or context.user_data.get(DRAFT) != ticket:
        return
    options = [p for p in msg.photo if 160 <= min(p.width, p.height) and max(p.width,p.height) <= 1600
               and (p.file_size or 0) <= 4_000_000]
    if msg.media_group_id or not options:
        return await msg.reply_text("Нужно одно обычное фото, без альбома. Попробуй ещё раз через /fon.")
    if _uploads.locked() or not cooldown(("flow_photo", uid), 30):
        return await msg.reply_text("Подожди 30 секунд и повтори через /fon.")
    await msg.reply_text("Проверяю фото…")
    try:
        async with _uploads:
            file = await max(options, key=lambda p: p.width*p.height).get_file()
            if (file.file_size or 0) > 4_000_000:
                raise ValueError("file size")
            raw = await file.download_as_bytearray()
            img = await asyncio.to_thread(prepare_photo, raw)
            ok = await asyncio.wait_for(flow.allowed_photo(img), timeout=18)
    except Exception:
        ok = None
    if context.user_data.get(DRAFT) != ticket:
        return
    context.user_data.pop(DRAFT, None)
    if ok is None:
        return await msg.reply_text("Не удалось проверить фото. Фон не изменён. Попробуй позже через /fon.")
    if ok is not True:
        return await msg.reply_text("Фото не прошло проверку. Выбери другую картинку через /fon.")
    await _preview(msg, context, uid, (flow.DEFAULT[0], img))
