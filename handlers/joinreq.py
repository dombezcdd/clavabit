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


CHANNEL = "@clubClaveka"
CHANNEL_DESC = ("⭐ ONLY миллионеры ⭐\n"
                "🤖 Заявки принимаются автоматически: нажми «Подать заявку», и тебя сразу пустят.\n"
                "🐈‍⬛ Ссылка для друга: https://t.me/+dXGzjAR24l9jYTJh\n"
                "💬 Чат: @clavekchat\n"
                "🤝 Сотрудничество: @dulede @swagslave")
BOT_DESC = ("🎮 Игровой бот чата @clavekchat: славКоины, работа, бизнес, биржа, дуэли, мини-игры, питомцы, "
            "отношения и семья. Общайся в чате, играй и получай награды 🎁\n\n"
            "🤝 Приглашай друзей по партнёрской ссылке: каждые 5 друзей, подписавшихся на канал и чат, "
            "принесут тебе подарок от бота.\n\n"
            "Бот работает в чате @clavekchat. Поддержка и подарки: @bloya")
BOT_SHORT = "Игровой бот @clavekchat: работа, биржа, дуэли, подарки 🎁 Поддержка: @bloya"


async def apply_bot_description(bot):
    """Ставит описание бота (оно видно в пустом чате с ботом). Вызывается при запуске."""
    try:
        cur = await bot.get_my_description()
        if cur.description != BOT_DESC:
            await bot.set_my_description(BOT_DESC)
        cs = await bot.get_my_short_description()
        if cs.short_description != BOT_SHORT:
            await bot.set_my_short_description(BOT_SHORT)
    except Exception as ex:
        log.warning("bot description: %r", ex)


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
    if low.startswith("описание канала"):
        t = text.strip()[len("описание канала"):].strip() or CHANNEL_DESC
        try:
            await context.bot.set_chat_description(CHANNEL, t[:255])
            await reply(update, f"✅ Описание канала обновлено ({len(t[:255])}/255):\n\n{t[:255]}")
        except Exception as ex:
            await reply(update, f"Не вышло: {ex}\nБот должен быть админом канала с правом «Изменение профиля канала». "
                                f"Или вставь текст вручную:\n\n{CHANNEL_DESC}")
        return True
    if low == "описание бота":
        await apply_bot_description(context.bot)
        await reply(update, f"✅ Описание бота обновлено:\n\n{BOT_DESC}")
        return True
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
