# -*- coding: utf-8 -*-
"""Сборка и запуск приложения."""

import asyncio
import os
import sys

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, PreCheckoutQueryHandler, filters

from config import BASE, BOT_VERSION, CHAT_ID, OWNER_USERNAME, TEST_CHAT_ID, TOKEN
from database.state import state_get
from handlers.miniapp import cmd_play
from handlers.monopoly import cmd_monopoly, on_mono_btn
from handlers.basic import cmd_help, cmd_id, cmd_start, cmd_menu
from handlers.chat_admin import on_new_members
from handlers.dates_gifts import on_date_btn, on_gift_btn
from handlers.duel import cmd_duel, on_challenge_btn
from handlers.clans import on_clan_btn
from handlers.mafia import on_mafia_btn
from handlers.chat_activity import on_talk_btn
from handlers.casino import on_casino_btn
from handlers.live import on_live_btn
from handlers.admin import on_admin_btn
from handlers.duelgames import on_duelgame_btn
from handlers.court import on_court_btn
from handlers.coop import on_coop_btn
from handlers.passcmd import on_pass_btn
from handlers.farm import on_farm_btn
from handlers.needs import on_needs_btn
from handlers.rent import on_rent_btn
from handlers.minigames2 import on_ttt_btn
from handlers.minigames import on_hang_btn
from handlers.petbattle import on_pb_btn
from handlers.casino_games import on_cg_btn
from handlers.payments import cmd_stars, on_pay_btn, on_paid, on_precheckout
from handlers.finance import on_business_btn, on_stock_btn
from handlers.virus import on_virus_btn
from handlers.market import cmd_gifts, cmd_market, cmd_sell, cmd_unsell, on_market_btn
from handlers.economy import cmd_balance, cmd_bonus, cmd_buy, cmd_coins_give, cmd_duels, cmd_item_add, cmd_item_del, cmd_order_done, cmd_orders, cmd_shop, cmd_topcoins
from handlers.life import on_life_btn
from handlers.minigames import cmd_coin, cmd_dice, cmd_slots, on_game_btn
from handlers.moderation import cmd_admin, cmd_award, cmd_ban, cmd_mute, cmd_mutelist, cmd_question, cmd_quiz, cmd_stat, cmd_tag, cmd_topwords, cmd_unban, cmd_unmute, cmd_untag
from handlers.profiles import cmd_me, cmd_month, cmd_quests, cmd_quiztop, cmd_top, cmd_week
from handlers.ranks_admin import cmd_access, cmd_admins, cmd_demote, cmd_promote
from handlers.relations import on_rel_btn
from handlers.reports import cmd_report, on_report_btn
from handlers.router import on_text
from handlers.system import on_any_message, on_error, on_reaction_count
from scheduler import scheduler
from services.telegraph import telegraph_sync


try:
    from telegram.ext import MessageReactionHandler
except ImportError:  # старая версия библиотеки
    MessageReactionHandler = None

for _stream in (sys.stdout, sys.stderr):   # line_buffering: строки сразу попадают в логи хостинга
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

# ============================ ЗАПУСК ============================
async def post_init(app):
    from services.business import init_business
    init_business()
    from services.nft_library import setup as setup_nft
    setup_nft()
    from services.community import setup as setup_community
    setup_community()
    from services.reputation import setup as setup_reputation
    setup_reputation()
    from services.season_style import setup as setup_style
    setup_style()
    from services.chat_activity import setup as setup_activity
    setup_activity()
    from services.pair_actions import setup as setup_pair_actions
    setup_pair_actions()
    from services.pair_history import setup as setup_pair_history
    setup_pair_history()
    from services.awards import setup as setup_awards
    setup_awards()
    from services.chat_guard import setup as setup_guard
    setup_guard()
    from services.member_tags import setup as setup_tags
    setup_tags()
    from services.nft_shop import setup as setup_nft_shop
    setup_nft_shop()
    me = await app.bot.get_me()
    try:
        from services.premoji import setup as premoji_setup
        await premoji_setup(app.bot)
    except Exception as e:
        print("Премиум-эмодзи выключены:", repr(e)[:150])
    from handlers.joinreq import apply_bot_description
    await apply_bot_description(app.bot)
    print(f"Бот @{me.username} запущен, версия {BOT_VERSION}", flush=True)
    print(f"Основной чат: {CHAT_ID}" + (f", тестовый: {TEST_CHAT_ID}" if TEST_CHAT_ID else ""))
    oid = state_get("owner_id")
    print(f"Владелец: @{OWNER_USERNAME}" + (f" (id {oid})" if oid else
          " — id определится, когда он напишет в чат"))
    if MessageReactionHandler is None:
        print("! Старая версия библиотеки: «лучшее сообщение дня» не работает. "
              "Обнови: py -3.14 -m pip install -U python-telegram-bot")
    print("Бот должен быть АДМИНОМ чата (иначе он не видит реакции и не может мутить/банить).")
    try:
        url = await telegraph_sync()
        print(f"Статья с командами: {url}")
    except Exception as e:
        print("Статья в Telegraph не опубликована:", repr(e)[:200])
    try:
        from services.coop_article import coop_article_sync
        print(f"Статья «Сотрудничество»: {await coop_article_sync()}")
    except Exception as e:
        print("Статья «Сотрудничество» не опубликована:", repr(e)[:200])
    try:
        from services.rules_article import rules_article_sync
        print(f"Статья «Правила чата»: {await rules_article_sync()}")
    except Exception as e:
        print("Статья «Правила чата» не опубликована:", repr(e)[:200])

    # post_init вызывается до Application.start(). Запускаем небольшой
    # supervisor, который дождётся app.running и только затем включит scheduler.
    # Это совместимо с python-telegram-bot 22.x: у ApplicationBuilder нет post_start.
    from handlers.dorisui import watch as art_watch
    app.bot_data["art_clock"] = asyncio.create_task(art_watch(app), name="dorisui")
    from handlers.party import watch
    app.bot_data["party_clock"] = asyncio.create_task(watch(app), name="party-clock")
    app.bot_data["scheduler_supervisor"] = asyncio.create_task(
        _start_scheduler_when_running(app), name="scheduler-supervisor"
    )


async def _start_scheduler_when_running(app):
    try:
        while not app.running:
            await asyncio.sleep(0.1)
        task = asyncio.create_task(scheduler(app), name="bot-scheduler")
        app.bot_data["scheduler_task"] = task
        await task
    except asyncio.CancelledError:
        raise


async def post_stop(app):
    # Останавливаем и supervisor, и сам scheduler до закрытия event loop.
    for key in ("scheduler_task", "scheduler_supervisor", "party_clock", "art_clock"):
        task = app.bot_data.pop(key, None)
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


def main():
    print(f"Запуск бота, версия {BOT_VERSION}…", flush=True)
    token = (os.environ.get("BOT_TOKEN") or os.environ.get("TOKEN") or TOKEN).strip()
    if not token:
        p = os.path.join(BASE, "token.txt")
        if os.path.exists(p):
            token = open(p, encoding="utf-8").read().strip()
    if not token:
        print("Нет токена. Задай переменную окружения BOT_TOKEN или положи токен в файл token.txt рядом с ботом.", flush=True)
        return
    app = (Application.builder().token(token).post_init(post_init)
           .connect_timeout(15).read_timeout(20).write_timeout(20).pool_timeout(10)
           .connection_pool_size(32).get_updates_connect_timeout(15).get_updates_read_timeout(30)
           .post_stop(post_stop).build())
    from handlers.backgrounds import register as register_backgrounds
    register_backgrounds(app)
    from handlers.hub import cmd_settings, cmd_today, on_hub
    from handlers.awards import on_medal
    app.add_handler(CallbackQueryHandler(on_medal, pattern=r"^medal:"))
    from handlers.reputation import on_vote
    app.add_handler(CallbackQueryHandler(on_vote, pattern=r"^rv:"))
    app.add_handler(CallbackQueryHandler(on_hub, pattern=r"^hub:"))
    from handlers.nft import nft_button
    app.add_handler(CallbackQueryHandler(nft_button, pattern=r"^nft:"))
    from handlers.dorisui import button as art_button
    app.add_handler(CallbackQueryHandler(art_button, pattern=r"^doi:"))
    from handlers.party import button as party_button
    from handlers.nft_shop import cmd_nftshop, button as nft_store_button
    app.add_handler(CommandHandler(["nftshop","shopnft"],cmd_nftshop))
    app.add_handler(CallbackQueryHandler(nft_store_button,pattern=r"^nshop:"))
    from handlers.shop_view import button as shop_button
    app.add_handler(CallbackQueryHandler(shop_button, pattern=r"^shop:(open|buy|back):"))
    from handlers.game_cover import rules as games_info
    app.add_handler(CallbackQueryHandler(games_info, pattern=r"^gamesinfo:list$"))
    app.add_handler(CallbackQueryHandler(party_button, pattern=r"^party:"))
    app.add_handler(CommandHandler("settings", cmd_settings))
    app.add_handler(CommandHandler("today", cmd_today))
    for name, fn in (
        ("start", cmd_start), ("menu", cmd_menu), ("help", cmd_help), ("id", cmd_id), ("me", cmd_me),
        ("top", cmd_top), ("week", cmd_week), ("month", cmd_month),
        ("quiztop", cmd_quiztop), ("play", cmd_play), ("monopoly", cmd_monopoly), ("quests", cmd_quests), ("coin", cmd_coin),
        ("slots", cmd_slots), ("dice", cmd_dice), ("duel", cmd_duel),
        ("admin", cmd_admin), ("mute", cmd_mute), ("unmute", cmd_unmute),
        ("ban", cmd_ban), ("unban", cmd_unban), ("tag", cmd_tag), ("untag", cmd_untag),
        ("stat", cmd_stat), ("topwords", cmd_topwords), ("award", cmd_award),
        ("question", cmd_question), ("quiz", cmd_quiz),
        ("mutelist", cmd_mutelist), ("promote", cmd_promote), ("demote", cmd_demote),
        ("access", cmd_access), ("admins", cmd_admins),
        ("balance", cmd_balance), ("bonus", cmd_bonus), ("shop", cmd_shop), ("buy", cmd_buy),
        ("topcoins", cmd_topcoins), ("duels", cmd_duels), ("report", cmd_report),
        ("additem", cmd_item_add), ("delitem", cmd_item_del), ("givecoins", cmd_coins_give),
        ("orders", cmd_orders), ("gifts", cmd_gifts), ("market", cmd_market), ("sell", cmd_sell), ("unsell", cmd_unsell), ("done", cmd_order_done),
    ):
        app.add_handler(CommandHandler(name, fn))
    from telegram.ext import ChatMemberHandler
    from handlers.mod_panel import click, changed, show
    from handlers.moderation import cmd_kick
    app.add_handler(CommandHandler("kick", cmd_kick))
    app.add_handler(CommandHandler("ranks", show))
    app.add_handler(CallbackQueryHandler(click, pattern=r"^mod:"))
    app.add_handler(ChatMemberHandler(changed, ChatMemberHandler.CHAT_MEMBER), group=-4)
    from handlers.antispam import moderate, joined, on_guard
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & ~filters.StatusUpdate.ALL, moderate), group=-3)
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, joined), group=-3)
    app.add_handler(ChatMemberHandler(joined, ChatMemberHandler.CHAT_MEMBER), group=-3)
    app.add_handler(CallbackQueryHandler(on_guard, pattern=r"^guard:"))
    from handlers.antichannel import on_channel_sender
    app.add_handler(MessageHandler(filters.SenderChat.ALL & ~filters.StatusUpdate.ALL & filters.UpdateType.MESSAGE, on_channel_sender), group=-2)
    app.add_handler(MessageHandler(filters.ALL & ~filters.StatusUpdate.ALL & filters.UpdateType.MESSAGE, on_any_message), group=-1)
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_new_members))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.UpdateType.MESSAGE, on_text))
    if MessageReactionHandler is not None:
        app.add_handler(MessageReactionHandler(
            on_reaction_count,
            message_reaction_types=MessageReactionHandler.MESSAGE_REACTION_COUNT_UPDATED))
    app.add_handler(CallbackQueryHandler(on_report_btn, pattern=r"^rp:"))
    app.add_handler(CallbackQueryHandler(on_life_btn, pattern=r"^life:"))
    app.add_handler(CallbackQueryHandler(on_mono_btn, pattern=r"^mono:"))
    app.add_handler(CallbackQueryHandler(on_market_btn, pattern=r"^mk:"))
    from handlers.clan_transfer import callback as clan_transfer_callback, PATTERN as transfer_pattern
    app.add_handler(CallbackQueryHandler(clan_transfer_callback, pattern=transfer_pattern))
    from handlers.clan_hq import callback as clan_hq_callback
    app.add_handler(CallbackQueryHandler(clan_hq_callback, pattern=r"^chq:[0-9]+:[0-9]+:(?:room|back|goals|week|cancel|pick:[0-7]|put:[0-7]:[0-6]:(?:-1|[0-6])|remove:[0-9]+)$"))
    from handlers.clan_cards import callback as clan_card_callback
    app.add_handler(CallbackQueryHandler(clan_card_callback, pattern=r"^ccard:[0-9]{1,19}:(?:try|save|yes|no):[0-9]{1,19}$"))
    app.add_handler(CallbackQueryHandler(on_clan_btn, pattern=r"^cl:"))
    app.add_handler(CallbackQueryHandler(on_talk_btn, pattern=r"^talk:"))
    app.add_handler(CallbackQueryHandler(on_mafia_btn, pattern=r"^maf:"))
    app.add_handler(CallbackQueryHandler(on_casino_btn, pattern=r"^cas:"))
    app.add_handler(CallbackQueryHandler(on_live_btn, pattern=r"^lv:"))
    app.add_handler(CallbackQueryHandler(on_admin_btn, pattern=r"^adm:"))
    app.add_handler(CallbackQueryHandler(on_court_btn, pattern=r"^crt:"))
    app.add_handler(CallbackQueryHandler(on_coop_btn, pattern=r"^coop:"))
    app.add_handler(CallbackQueryHandler(on_business_btn, pattern=r"^biz:"))
    app.add_handler(CallbackQueryHandler(on_stock_btn, pattern=r"^stk:"))
    app.add_handler(CallbackQueryHandler(on_virus_btn, pattern=r"^vir:"))
    app.add_handler(CallbackQueryHandler(on_rel_btn, pattern=r"^rel:"))
    app.add_handler(CallbackQueryHandler(on_date_btn, pattern=r"^date:"))
    app.add_handler(CallbackQueryHandler(on_game_btn, pattern=r"^game:"))
    app.add_handler(CallbackQueryHandler(on_challenge_btn, pattern=r"^ch:"))
    app.add_handler(CallbackQueryHandler(on_duelgame_btn, pattern=r"^dg:"))
    app.add_handler(CallbackQueryHandler(on_gift_btn, pattern=r"^gift:"))
    app.add_handler(CallbackQueryHandler(on_pass_btn, pattern=r"^ps:"))
    app.add_handler(CallbackQueryHandler(on_cg_btn, pattern=r"^cg:"))
    app.add_handler(CallbackQueryHandler(on_farm_btn, pattern=r"^fm:"))
    app.add_handler(CallbackQueryHandler(on_needs_btn, pattern=r"^nd:"))
    app.add_handler(CallbackQueryHandler(on_rent_btn, pattern=r"^rn:"))
    app.add_handler(CallbackQueryHandler(on_ttt_btn, pattern=r"^tt:"))
    app.add_handler(CallbackQueryHandler(on_hang_btn, pattern=r"^hg:"))
    from handlers.catcards import on_cat_btn
    from handlers.venues import on_venue_btn
    app.add_handler(CallbackQueryHandler(on_cat_btn, pattern=r"^cc:"))
    app.add_handler(CallbackQueryHandler(on_venue_btn, pattern=r"^vn:"))
    from handlers.joinreq import on_join_request
    from telegram.ext import ChatJoinRequestHandler
    app.add_handler(ChatJoinRequestHandler(on_join_request))
    from handlers.draw import on_webapp_data
    app.add_handler(MessageHandler(filters.StatusUpdate.WEB_APP_DATA, on_webapp_data))
    from handlers.codeword import on_business_message
    from telegram.ext import TypeHandler
    app.add_handler(TypeHandler(Update, on_business_message), group=7)
    from handlers.codeword import on_cw_btn
    app.add_handler(CallbackQueryHandler(on_cw_btn, pattern=r"^cw:"))
    from handlers.contest import on_contest_btn
    app.add_handler(CallbackQueryHandler(on_contest_btn, pattern=r"^ct:"))
    from handlers.referral import on_ref_btn
    app.add_handler(CallbackQueryHandler(on_ref_btn, pattern=r"^rf:"))
    app.add_handler(CallbackQueryHandler(on_pb_btn, pattern=r"^pb:"))
    from handlers import member_tags
    app.add_handler(CallbackQueryHandler(member_tags.callback, pattern=r"^mytag:"))
    app.add_handler(CommandHandler("paysupport", member_tags.support))
    app.add_handler(CallbackQueryHandler(on_pay_btn, pattern=r"^pay:"))
    app.add_handler(PreCheckoutQueryHandler(on_precheckout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, on_paid))
    app.add_handler(CommandHandler(["stars", "donate", "pay"], cmd_stars))
    app.add_error_handler(on_error)
    app.run_polling(allowed_updates=Update.ALL_TYPES)
