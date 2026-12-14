"""Общий вывод персональных карточек. Снимок данных делаем в основном потоке."""
import asyncio

from telegram import InputMediaPhoto
from telegram.error import BadRequest, TelegramError
from config import HTML
from core.logger import log
from services.community import compact

_slots = asyncio.Semaphore(2)


async def present(update, caption, keyboard=None, render=None, args=(), *, edit=False, uid=None):
    msg = update.effective_message
    q = update.callback_query if edit else None
    who = update.effective_user.id
    photo = None
    if render and not compact(who) and (not q or msg.photo) and len(caption) <= 1024:
        try:
            from services.profile_flow import background
            async with _slots:
                bg = background(uid or who)
                photo = await asyncio.to_thread(render, *args, background=bg)
        except Exception:
            log.exception("Flow: не удалось создать карточку")
    kw = dict(parse_mode=HTML, reply_markup=keyboard)
    if q:
        try:
            if not msg.photo:
                return await q.edit_message_text(caption, **kw)
            if photo:
                media = InputMediaPhoto(photo, caption=caption, parse_mode=HTML)
                return await q.edit_message_media(media, reply_markup=keyboard)
            if not render and len(caption) <= 1024:
                return await q.edit_message_caption(caption=caption, **kw)
        except BadRequest as exc:
            if "not modified" in str(exc):
                return
        except TelegramError:
            log.warning("Flow: ошибка при обновлении карточки")
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except TelegramError:
            pass
    if photo is not None:
        from handlers.finance import _send_photo
        photo.seek(0)
        return await _send_photo(msg, photo, caption, reply_markup=keyboard)
    return await msg.reply_text(caption, **kw)
