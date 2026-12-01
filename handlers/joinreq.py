# -*- coding: utf-8 -*-
"""Заявки на вступление в канал/чат: бот принимает их сам и пишет новичку приветствие.
Бот должен быть админом канала с правом «Приглашать пользователей». В канале включи «Одобрять новых участников».
Команды владельца в личке бота: «заявки вкл», «заявки выкл», «заявки статус», «заявки текст ...»."""

import logging

from telegram.error import TelegramError

from config import HTML
from core.helpers import reply
from database.state import state_get, state_set

log = logging.getLogger("joinreq")
DEFAULT_TEXT = ("👋 Привет! Заявку в <b>{chat}</b> одобрили. Добро пожаловать!\n\n"
                "💬 Наш чат: @clavekchat · 📢 Канал: @clubClaveka")


def enabled():
    return state_get("joinreq_on") != "0"       # по умолчанию включено


async def on_join_request(update, context):
    r = update.chat_join_request
    if not r or not enabled():
        return
    try:
        await r.approve()
        n = int(state_get("joinreq_count") or 0) + 1
        state_set("joinreq_count", str(n))
    except TelegramError as ex:
        log.warning("approve failed: %r", ex)
        return
    text = (state_get("joinreq_text") or DEFAULT_TEXT).replace("{chat}", r.chat.title or "канал")
    try:
        await context.bot.send_message(r.user_chat_id, text, parse_mode=HTML)
    except Exception:
        pass          # пользователь мог закрыть личку, это не ошибка


async def handle_joinreq_admin(update, context, low, text):
    if not low.startswith("заявки"):
        return False
    if low in ("заявки вкл", "заявки выкл"):
        state_set("joinreq_on", "1" if low.endswith("вкл") else "0")
        await reply(update, "✅ Приём заявок включён" if low.endswith("вкл") else "⏸ Приём заявок выключен")
    elif low.startswith("заявки текст"):
        t = text.strip()[len("заявки текст"):].strip()
        state_set("joinreq_text", t)
        await reply(update, "✅ Приветствие сохранено. Название канала подставится вместо {chat}" if t else "✅ Вернул приветствие по умолчанию")
    else:
        await reply(update, f"📥 Приём заявок: {'включён ✅' if enabled() else 'выключен ⏸'}\n"
                            f"Принято: {state_get('joinreq_count') or 0}\n\n"
                            "Команды: «заявки вкл/выкл», «заявки текст ...» (пусто = по умолчанию)")
    return True
