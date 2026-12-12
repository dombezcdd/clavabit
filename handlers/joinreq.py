# -*- coding: utf-8 -*-
"""Заявки на вступление в канал/чат: бот принимает их сам и пишет новичку приветствие.
Бот должен быть админом канала с правом «Приглашать пользователей». В канале включи «Одобрять новых участников».
Команды владельца в личке бота: «заявки вкл канал», «заявки выкл», «заявки статус», «заявки текст ...»."""

import logging

from telegram.error import TelegramError

from config import CHANNEL, CHAT_ID, TEST_CHAT_ID, HTML
from core.utils import esc
from core.helpers import reply
from database.state import state_get, state_set

log = logging.getLogger("joinreq")
DEFAULT_TEXT = ("👋 Привет! Заявку в <b>{chat}</b> одобрили. Добро пожаловать!\n\n"
                "💬 Наш чат: @clavekchat · 📢 Канал: @clubClaveka")


CHANNEL_DESC = ("⭐ ONLY миллионеры ⭐\n"
                "🤖 Для вступления нажми «Подать заявку».\n"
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


def targets():
    result = {"канал": CHANNEL, "чат": CHAT_ID}
    if TEST_CHAT_ID:
        result["тест"] = TEST_CHAT_ID
    return result


def approved_id(label):
    # Старую общую настройку joinreq_on намеренно не наследуем.
    value = state_get(f"joinreq_target:{label}", "")
    if label != "канал" and value != str(targets().get(label)):
        return ""
    return value


def enabled(chat_id):
    return any(approved_id(label) == str(chat_id) for label in targets())


async def on_join_request(update, context):
    r = update.chat_join_request
    if not r or not enabled(r.chat.id):
        return
    try:
        await r.approve()
        n = int(state_get("joinreq_count") or 0) + 1
        state_set("joinreq_count", str(n))
    except TelegramError as ex:
        log.warning("approve failed: %r", ex)
        return
    text = (state_get("joinreq_text") or DEFAULT_TEXT).replace("{chat}", esc(r.chat.title or "канал"))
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
    options = targets()
    parts = low.split()
    if parts == ["заявки", "выкл"]:
        for label in options:
            state_set(f"joinreq_target:{label}", "")
        await reply(update, "Автоприём отключён везде.")
    elif len(parts) == 3 and parts[1] in ("вкл", "выкл") and parts[2] in options:
        label = parts[2]
        value = ""
        if parts[1] == "вкл":
            try:
                chat = await context.bot.get_chat(options[label])
            except TelegramError:
                await reply(update, "Не удалось проверить сообщество. Настройка не изменена.")
                return True
            if chat.type not in ("channel", "group", "supergroup"):
                await reply(update, "Нужно выбрать группу или канал.")
                return True
            value = str(chat.id)
        state_set(f"joinreq_target:{label}", value)
        await reply(update, f"Автоприём · {label} · " + ("включён" if value else "выключен"))
    elif low.startswith("заявки текст"):
        t = text.strip()[len("заявки текст"):].strip()
        state_set("joinreq_text", t)
        await reply(update, "✅ Приветствие сохранено. Название канала подставится вместо {chat}" if t else "✅ Вернул приветствие по умолчанию")
    else:
        lines = [f"{k} — {'включён' if approved_id(k) else 'выключен'}" for k in options]
        await reply(update, "📥 Автоприём\n" + "\n".join(lines)
                    + "\nУкажи сообщество: «заявки вкл канал», «заявки выкл чат»."
                    + "\n«заявки выкл» отключает везде. «заявки текст …» меняет приветствие.")
    return True
