# -*- coding: utf-8 -*-
"""Команды /start, /help, /id."""

from config import ALLOWED, BOT_VERSION, CHAT_ID
from content.texts import START_TEXT
from handlers.menu import menu_kb
from handlers.miniapp import claim_from_start


async def cmd_start(update, context):
    private = update.effective_chat.type == "private"
    args = getattr(context, "args", None) or []
    if private and args and args[0] == "donat":
        from handlers.member_tags import menu
        return await menu(update, context)
    if private and args and args[0] == "mytag":
        from handlers.member_tags import terms
        return await terms(update, context)
    if private and args and (args[0] == "exchange" or args[0].startswith("exchange_")):
        from handlers.finance import exchange_private
        return await exchange_private(update, context, args[0].partition("_")[2])
    if private and args and args[0].startswith("doi_"):
        from handlers.dorisui import private as draw_private
        return await draw_private(update, args[0][4:])
    if private and args and args[0].startswith("party_"):
        from handlers.party import private_card
        return await private_card(update, context, args[0][6:])
    if private and args and args[0] == "settings":
        from handlers.hub import cmd_settings
        return await cmd_settings(update, context)
    if private and args and args[0].startswith("r_"):
        return await claim_from_start(update, context, args[0])
    if private and args and args[0].startswith("dr_"):
        from handlers.draw import draw_start
        return await draw_start(update, context, args[0])
    if private and args and args[0].startswith("inv_"):
        from handlers.referral import register_from_start
        if await register_from_start(update, context, args[0]):
            return
    return await cmd_menu(update, context)


async def cmd_menu(update, context):
    from handlers.game_cover import VIDEO, show
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    chat = update.effective_chat
    msg = update.effective_message
    if chat.type == "private":
        keyboard = menu_kb()
    elif chat.id in ALLOWED:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(
            "Открыть меню ↗", url=f"https://t.me/{context.bot.username}?start=menu")]])
    else:
        return await msg.reply_text(START_TEXT)
    return await show(msg, keyboard, lambda: msg.reply_text(START_TEXT, reply_markup=keyboard),
                      video=VIDEO.with_name("menu.mp4"), caption=START_TEXT)


async def cmd_help(update, context):
    from handlers.hub import show
    await show(update, context)


async def cmd_id(update, context):
    cid = update.effective_chat.id
    ok = "✅ бот тут работает" if cid in ALLOWED else "❌ бот здесь молчит: этот чат не совпадает с CHAT_ID в коде"
    await update.effective_message.reply_text(
        f"ID этого чата: {cid}\n{ok}\nCHAT_ID в коде: {CHAT_ID}\nверсия: {BOT_VERSION}")
