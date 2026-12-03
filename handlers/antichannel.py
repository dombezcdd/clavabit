# -*- coding: utf-8 -*-
"""Запрет писать в чате от имени каналов (sender_chat). Исключения: анонимный админ (сам чат) и автопересылка поста из привязанного канала."""

from telegram.error import TelegramError

from config import ALLOWED
from core.helpers import reply
from core.logger import log
from database.state import state_get, state_set


def enabled():
    return state_get("antichannel_on") != "0"


async def on_channel_sender(update, context):
    msg, chat = update.effective_message, update.effective_chat
    if not msg or not chat or chat.id not in ALLOWED or chat.type == "private":
        return
    sc = getattr(msg, "sender_chat", None)
    if not sc or not enabled():
        return
    if sc.id == chat.id or getattr(msg, "is_automatic_forward", False):
        return
    try:
        await msg.delete()
    except TelegramError as e:
        log.warning("antichannel delete: %s", e)
        return
    try:
        m = await context.bot.send_message(
            chat.id, "🚫 Писать от имени канала нельзя. Отключи этот режим и пиши от своего аккаунта.")
        context.job_queue.run_once(lambda c: m.delete(), 15)
    except Exception:
        pass


async def handle_antichannel_admin(update, context, low):
    if not low.startswith("каналы в чате"):
        return False
    if low.endswith(" вкл") or low.endswith(" выкл"):
        state_set("antichannel_on", "1" if low.endswith("вкл") else "0")
    await reply(update, f"📢 Запрет сообщений от имени каналов: {'включён ✅' if enabled() else 'выключен ⏸'}\n"
                        "«каналы в чате вкл/выкл»")
    return True
