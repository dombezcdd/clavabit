"""Short-lived command failure notices and rate-limited owner alerts."""
import asyncio
import logging
import time
from datetime import datetime
from pathlib import Path

from config import ALLOWED, OWNER_ID, TZ
from database.state import state_get

log = logging.getLogger(__name__)
_recent = {}
_pending = set()
TTL = 15


async def _remove(message):
    await asyncio.sleep(TTL)
    try:
        await message.delete()
    except Exception as exc:
        log.warning("Удаление уведомления недоступно (%s)", type(exc).__name__)


async def report(update, bot, error, action="Обработка команды", *, alert=True):
    chat = getattr(update, "effective_chat", None)
    if not chat or (chat.id not in ALLOWED and chat.type != "private"):
        return
    query = getattr(update, "callback_query", None)
    if query:
        try:
            await query.answer("Не удалось выполнить команду. Попробуй чуть позже.", show_alert=True)
        except Exception:
            pass
    elif getattr(update, "effective_message", None):
        try:
            sent = await update.effective_message.reply_text(
                "⚠️ Не удалось выполнить команду. Попробуй чуть позже.")
            task = asyncio.create_task(_remove(sent))
            _pending.add(task)
            task.add_done_callback(_pending.discard)
        except Exception as exc:
            log.warning("Уведомление в чате недоступно (%s)", type(exc).__name__)
    if not alert:
        return
    # No incoming text, usernames, Telegram payloads, exception messages or tokens.
    try:
        owner = str(OWNER_ID or state_get("owner_id") or "")
        if not owner.isdecimal() or int(owner) <= 0:
            return
        frame = error.__traceback__
        source = ""
        while frame:
            filename = Path(frame.tb_frame.f_code.co_filename)
            if filename.parent.name in ("handlers", "services", "core", "database"):
                source = f"{filename.name} · строка {frame.tb_lineno}"
            frame = frame.tb_next
        kind = type(error).__name__
        key = (action, kind, source)
        now = time.monotonic()
        for old in list(_recent):
            if now - _recent[old] >= 300:
                del _recent[old]
        if key in _recent or len(_recent) >= 5:
            return
        _recent[key] = now
        notice = f"⚠️ Ошибка команды · {datetime.now(TZ):%d.%m %H:%M} МСК\n\n{action}\n{kind}"
        if source:
            notice += "\n" + source
        await bot.send_message(chat_id=int(owner), text=notice)
    except Exception as exc:
        log.warning("Уведомление владельцу недоступно (%s)", type(exc).__name__)
