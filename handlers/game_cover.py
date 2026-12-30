"""Анимированные обложки для чата и личного меню."""
import logging
from pathlib import Path
import re

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest

log = logging.getLogger(__name__)
VIDEO = Path(__file__).resolve().parents[1] / "assets" / "menus" / "minigames.mp4"
_file_ids = {}


async def show(msg, keyboard, fallback, *, video=None, caption=None):
    """Reuse the Telegram animation for each bot. Don't duplicate a timed-out send."""
    video = video or VIDEO
    bot_id = (msg.get_bot().id, video.name)
    options = {"reply_markup": keyboard}
    if caption:
        options["caption"] = caption
    cached = _file_ids.get(bot_id)
    try:
        if cached:
            try:
                return await msg.reply_animation(animation=cached, **options)
            except BadRequest as exc:
                if not any(key in str(exc).casefold() for key in ("file_id", "file id", "file identifier", "file reference", "file_reference")):
                    raise
                _file_ids.pop(bot_id, None)
        with video.open("rb") as stream:
            sent = await msg.reply_animation(animation=stream, **options)
        if sent.animation:
            _file_ids[bot_id] = sent.animation.file_id
        return sent
    except (OSError, BadRequest) as exc:
        log.warning("Не удалось отправить обложку (%s)", type(exc).__name__)
        return await fallback()


async def private(msg, fallback):
    from config import CHAT_TAG
    rows = [[B("Игры и правила", callback_data="gamesinfo:list")]]
    handle = (CHAT_TAG or "").strip().lstrip("@")
    if re.fullmatch(r"[a-zA-Z0-9_]{5,32}", handle):
        rows.append([B("Перейти в чат ↗", url="https://t.me/" + handle)])
    return await show(msg, K(rows), fallback)


async def rules(update, context):
    q = update.callback_query
    if not q.message or q.message.chat.type != "private" or q.message.chat.id != q.from_user.id:
        return await q.answer()
    await q.answer()
    from handlers.menu import games_help
    await games_help(q.message)
