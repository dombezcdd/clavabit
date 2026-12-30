# -*- coding: utf-8 -*-
"""Маршрутизация текстовых сообщений: слова-команды и алиасы."""

import re
import time

from telegram import Update
from telegram.ext import ContextTypes

from config import ALLOWED, CHAT_ID, SPAM_SEC, TEST_CHAT_COUNTS, TEST_CHAT_ID
from content.data import RP
from core.antispam import is_meaningful, last_texts, last_ts
from core.helpers import reply, target_user
from core.ranks import has_rank
from core.utils import is_owner, norm, touch, urow
from database.db import db
from handlers.basic import cmd_help
from handlers.chat_admin import cmd_admin_log, cmd_rules, cmd_set_rules, cmd_set_welcome, cmd_weekstat
from handlers.duel import cmd_duel, cmd_rps
from handlers.clans import handle_clan_text
from handlers.mafia import handle_mafia_text, last_word, mark_active
from handlers.chat_activity import handle_activity
from services.chat_activity import record as record_activity
from handlers.casino import handle_casino_text
from handlers.live import handle_live_text
from handlers.vip import handle_vip_text
from handlers.admin_fun import handle_adminfun_text, handle_market_private
from handlers.memometer import handle_meter_text
from handlers.passcmd import handle_ach_text, handle_pass_text
from handlers.farm import handle_farm_text
from handlers.chips import handle_chips_text
from handlers.needs import handle_needs_text
from handlers.venues import handle_venue_text
from handlers.rent import handle_rent_text
from handlers.catcards import handle_cat_text
from handlers.minigames2 import handle_games2_text
from handlers.referral import handle_ref_text
from handlers.draw import handle_draw_text
from handlers.petbattle import handle_petbattle_text
from handlers.payments import handle_pay_text
from handlers.admin import handle_admin_text
from handlers.court import handle_court_text
from handlers.coop import handle_coop_text
from handlers.finance import handle_finance_text
from handlers.profile_extra import handle_profile_text
from handlers.virus import handle_virus_text
from handlers.market import cmd_gifts, cmd_market, cmd_sell, cmd_unsell
from handlers.economy import cmd_balance, cmd_bonus, cmd_buy, cmd_coins_give, cmd_duels, cmd_item_add, cmd_item_del, cmd_order_done, cmd_orders, cmd_shop, cmd_topcoins
from handlers.jobs_admin import cmd_job_add, cmd_job_del, cmd_jobs_list
from handlers.miniapp import handle_miniapp
from handlers.monopoly import handle_monopoly_text
from handlers.life import handle_life
from handlers.media_admin import cmd_pic_add, cmd_pic_clear, cmd_pic_list
from handlers.menu import cmd_doc_update, private_menu
from handlers.minigames import cmd_coin, cmd_dice, cmd_slots
from handlers.moderation import cmd_kick, cmd_member_card, cmd_my_rights, cmd_admin, cmd_award, cmd_ban, cmd_mute, cmd_mutelist, cmd_question, cmd_quiz, cmd_stat, cmd_tag, cmd_topwords, cmd_unban, cmd_unmute, cmd_untag, cmd_warn, cmd_warns, cmd_unwarn
from handlers.nft import PROFILES, request_text, handle_nft, show_profile
from handlers.profiles import cmd_month, cmd_quests, cmd_quiztop, cmd_top, cmd_week
from handlers.ranks_admin import cmd_access, cmd_admins, cmd_demote, cmd_promote
from handlers.relations import handle_relation
from handlers.reports import cmd_report
from handlers.rp import handle_rp
from handlers.reputation import handle as handle_reputation
from services.profile import build_profile
from services.quiz import try_quiz
from services.relations import rel_add
from services.xp import add_counted, check_quests, count_words


# Команды обычными словами (сообщение целиком, без слеша)
USER_ALIASES = {
    "помощь": cmd_help, "команды": cmd_help, "хелп": cmd_help,
    "топ": cmd_top, "топ дня": cmd_top,
    "неделя": cmd_week, "топ недели": cmd_week,
    "месяц": cmd_month, "топ месяца": cmd_month,
    "квесты": cmd_quests, "задания": cmd_quests,
    "рейтинг викторины": cmd_quiztop, "топ викторины": cmd_quiztop,
    "дуэль": cmd_duel, "кнб": cmd_rps, "камень": cmd_rps, "кости": cmd_dice, "слоты": cmd_slots,
    "монетка": cmd_coin, "монета": cmd_coin,
    "баланс": cmd_balance, "кошелек": cmd_balance, "кошелёк": cmd_balance,
    "подарки": cmd_gifts, "мои подарки": cmd_gifts, "рынок": cmd_market, "маркет": cmd_market,
    "магазин": cmd_shop, "шоп": cmd_shop, "топ монет": cmd_topcoins, "топ славкоинов": cmd_topcoins, "топ славкоин": cmd_topcoins,
    "дуэли": cmd_duels, "бонус": cmd_bonus, "правила": cmd_rules, "репорт": cmd_report, "жалоба": cmd_report,
}


# слово -> (команда, ключ доступа, сколько слов можно дописать)
ADMIN_ALIASES = {
    "админка": (cmd_admin, "админка", 0), "админ панель": (cmd_admin, "админка", 0),
    "админы": (cmd_admins, "админы", 1),
    "мут": (cmd_mute, "мут", 15), "размут": (cmd_unmute, "размут", 1),
    "варн": (cmd_warn, "варн", 15), "снять варн": (cmd_unwarn, "снять варн", 2), "варны": (cmd_warns, "варны", 1),
    "список мута": (cmd_mutelist, "список мута", 0), "муты": (cmd_mutelist, "список мута", 0),
    "кик": (cmd_kick, "кик", 1),
    "бан": (cmd_ban, "бан", 8), "разбан": (cmd_unban, "разбан", 1),
    "тег": (cmd_tag, "тег", 5), "снять тег": (cmd_untag, "снять тег", 0),
    "статистика": (cmd_stat, "статистика", 0), "слова дня": (cmd_topwords, "слова дня", 0),
    "итоги": (cmd_award, "итоги", 0),
    "запустить вопрос": (cmd_question, "запустить вопрос", 0),
    "запустить викторину": (cmd_quiz, "запустить викторину", 0),
    "повысить": (cmd_promote, "повысить", 3), "разжаловать": (cmd_demote, "повысить", 2),
    "дк": (cmd_access, "дк", 6),
    "добавить картинку": (cmd_pic_add, "добавить картинку", 4),
    "список картинок": (cmd_pic_list, "список картинок", 0),
    "очистить картинки": (cmd_pic_clear, "очистить картинки", 4),
    "добавить товар": (cmd_item_add, "добавить товар", 12),
    "удалить товар": (cmd_item_del, "удалить товар", 1),
    "выдать монеты": (cmd_coins_give, "выдать монеты", 4),
    "заказы": (cmd_orders, "заказы", 0), "выдан": (cmd_order_done, "выдан", 1),
    "добавить работу": (cmd_job_add, "добавить работу", 8), "удалить работу": (cmd_job_del, "удалить работу", 1),
    "список работ": (cmd_jobs_list, "список работ", 0), "журнал": (cmd_admin_log, "журнал", 1),
    "установить приветствие": (cmd_set_welcome, "установить приветствие", 80),
    "установить правила": (cmd_set_rules, "установить правила", 200),
    "статистика недели": (cmd_weekstat, "статистика недели", 0),
    "обновить статью": (cmd_doc_update, "статья команд", 0),
}


def set_args(context, args):
    try:
        context.args = args
    except AttributeError:
        context._args = args


MOD_SHORTCUTS = {
    "!кто": (cmd_member_card, "админка", 1),
    "!права": (cmd_my_rights, "админка", 0),
    "мои права": (cmd_my_rights, "админка", 0),
    "!админка": ADMIN_ALIASES["админка"],
    "!кик": ADMIN_ALIASES["кик"], "!бан": ADMIN_ALIASES["бан"],
    "!мут": ADMIN_ALIASES["мут"], "!размут": ADMIN_ALIASES["размут"],
    "!муты": ADMIN_ALIASES["муты"],
    "!варн": ADMIN_ALIASES["варн"], "!пред": ADMIN_ALIASES["варн"],
    "!варны": ADMIN_ALIASES["варны"], "!преды": ADMIN_ALIASES["варны"],
    "-варн": ADMIN_ALIASES["снять варн"], "!анварн": ADMIN_ALIASES["снять варн"],
}


async def run_mod_shortcut(update, context, text):
    words = text.split()
    if not words:
        return False
    key = "мои права" if text.lower() == "мои права" else words[0].lower()
    item = MOD_SHORTCUTS.get(key)
    if not item:
        return False
    fn, permission, limit = item
    if not has_rank(update.effective_user, permission):
        return True
    args = [] if key == "мои права" else words[1:]
    if len(args) > limit:
        from core.helpers import reply
        await reply(update, "Слишком много аргументов. Примеры есть в «!админка».")
        return True
    set_args(context, args)
    await fn(update, context)
    return True


async def run_alias(update, context, low, text):
    clean = re.sub(r"[!.?,]+$", "", low).strip()
    fn = USER_ALIASES.get(clean)
    if fn:
        set_args(context, [])
        await fn(update, context)
        return True
    words = clean.split()
    orig = re.sub(r"[!.?,]+$", "", text.strip()).split()
    for n in (2, 1):
        key = " ".join(words[:n])
        item = ADMIN_ALIASES.get(key)
        if item and len(words) - n <= item[2]:
            if has_rank(update.effective_user, item[1]):
                set_args(context, orig[n:])
                await item[0](update, context)
                return True
            return False
    return False


# короткие паузы на «тяжёлые» команды (чтобы не заспамили чат): (начало команды, секунд)
CD_RULES = (("биржа лайв", 20), ("табло", 20), ("следить", 20), ("слежка", 20), ("биржа", 5), ("акции", 5),
            ("котировки", 5), ("баланс", 4), ("мой баланс", 4), ("казино", 4), ("блэкджек", 2), ("краш", 2), ("стол", 3), ("топ фишек", 5), ("слоты", 1), ("рулетка", 1),
            ("монетка", 1), ("найти работу", 4), ("магазин", 4))
_CD = {}


def _cooldown(uid, low):
    """True, если пользователь повторяет команду слишком быстро (молча игнорируем)."""
    for pref, sec in CD_RULES:
        if low == pref or low.startswith(pref + " "):
            t = time.time()
            k = (uid, pref)
            if t - _CD.get(k, 0) < sec:
                return True
            _CD[k] = t
            if len(_CD) > 5000:
                for kk in [x for x, v in _CD.items() if t - v > 120]:
                    _CD.pop(kk, None)
            return False
    return False


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not msg or not user or user.is_bot or not msg.text:
        return
    from handlers.slavchan import handle_slavchan
    if chat.type == "private" or chat.id in ALLOWED:
        if msg.text.strip().lower() == "ранги" and is_owner(user):
            from handlers.mod_panel import show
            return await show(update, context)
        from handlers.nft_shop import manage, cmd_nftshop
        if " ".join(msg.text.casefold().split()) in ("магазин нфт", "магазин nft"):
            return await cmd_nftshop(update,context)
        if await manage(update):
            return
    if chat.type == "private":
        if msg.text.strip().lower() in PROFILES:
            return await show_profile(update)
        nft_text = request_text(msg)
        if nft_text:
            return await handle_nft(update, context, nft_text)
        if await handle_reputation(update, context, msg.text.strip()):
            return
        if msg.text.strip().lower().startswith(("славчан","slavchan","ckfdxfy")) and await handle_slavchan(update, context, msg.text.strip()):
            return
        if is_owner(user) and await handle_admin_text(update, context, msg.text.strip().lower(), msg.text.strip()):
            return
        if is_owner(user) and await handle_market_private(update, context, msg.text.strip().lower()):
            return
        if is_owner(user):
            from handlers.referral import handle_refgift_admin
            if await handle_refgift_admin(update, context, msg.text.strip().lower(), msg.text.strip()):
                return
            from handlers.joinreq import handle_joinreq_admin
            if await handle_joinreq_admin(update, context, msg.text.strip().lower(), msg.text.strip()):
                return
            from handlers.codeword import handle_codeword_admin
            if await handle_codeword_admin(update, context, msg.text.strip().lower(), msg.text.strip()):
                return
        return await private_menu(update, context)
    if chat.id not in ALLOWED:
        return
    touch(user)
    is_owner(user)
    text = msg.text.strip()
    low = text.lower()

    if low == "админка":
        return await cmd_admin(update, context)
    if text and low.split(maxsplit=1)[0] in ("репорт", "жалоба", "report"):
        set_args(context, text.split()[1:])
        return await cmd_report(update, context)

    from handlers.antispam import handle_antispam_admin
    if is_owner(user):
        from handlers.antichannel import handle_antichannel_admin
        from handlers.moderation import handle_warn_period
        if await handle_warn_period(update, context, low):
            return
        if await handle_antichannel_admin(update, context, low):
            return
    if is_owner(user) and await handle_antispam_admin(update, context, low):
        return
    if await run_mod_shortcut(update, context, text):
        return
    from handlers.dorisui import handle as handle_dorisui
    if await handle_dorisui(update, context, low):
        return
    if low.startswith(("славчан","slavchan","ckfdxfy")) or msg.reply_to_message:
        if await handle_slavchan(update, context, text):
            return
    from handlers.party import handle_party
    if await handle_party(update, context, low):
        return
    if low == "последнее слово" or low.startswith("последнее слово "):
        return await last_word(update, text)
    if await handle_reputation(update, context, text):
        return
    if low in ("меню", "главное меню"):
        from handlers.basic import cmd_menu
        return await cmd_menu(update, context)
    hub_page = {"сегодня": "today", "мой день": "today", "настройки": "settings",
                "моя репутация": "rep", "значки": "badges",
                "мои значки": "badges", "рекорды": "records", "мои рекорды": "records",
                "топ дня": "day"}.get(low)
    if hub_page:
        from handlers.hub import show
        return await show(update, context, hub_page)
    if await handle_activity(update, context, low):
        return
    from handlers.fine import handle_fine_text
    if await handle_fine_text(update, context, low, text):
        return
    if low == "правила обновить" and is_owner(user):
        from services.rules_article import rules_article_sync
        try:
            await reply(update, f"✅ Правила обновлены: {await rules_article_sync()}")
        except Exception as ex:
            from core.utils import esc
            await reply(update, f"Не вышло опубликовать: {esc(ex)}")
        return
    from handlers.contest import handle_contest_text
    if await handle_contest_text(update, context, low):
        return
    from handlers.nickpromo import handle_nickpromo_text
    if await handle_nickpromo_text(update, context, low):
        return

    if low.startswith("/анрег") or low.startswith("/рег"):
        val = 0 if low.startswith("/анрег") else 1
        db.execute("UPDATE users SET registered=? WHERE user_id=?", (val, user.id))
        db.commit()
        return await reply(update, "Ты вышел из созыва 🔕" if val == 0 else "Ты снова в созыве 🔔")

    if low in PROFILES:
        return await show_profile(update)
    nft_text = request_text(msg)
    if nft_text:
        return await handle_nft(update, context, nft_text)



    ms = re.match(r"(продать|снять(?: с рынка)?)\s+#?(\d+)(?:\s+(\d+))?$", low)
    if ms:
        if ms.group(1) == "продать":
            set_args(context, [ms.group(2), ms.group(3) or ""])
            return await cmd_sell(update, context)
        set_args(context, [ms.group(2)])
        return await cmd_unsell(update, context)
    mb = re.match(r"купить\s+(\d+)$", low)
    if mb:
        set_args(context, [mb.group(1)])
        return await cmd_buy(update, context)
    cmd_low = re.sub(r"\s+@\w{4,32}\s*$", "", low).strip()
    # славБакс = прежние «фишки»: старые команды работают, новые тоже
    cmd_low = re.sub(r"(топ\s+)слав\s?бакс\w*", r"\1фишек", cmd_low)
    cmd_low = re.sub(r"слав\s?бакс\w*", "фишки", cmd_low)
    if cmd_low.startswith(".") and cmd_low[1:].strip() in RP:
        return await handle_rp(update, context, cmd_low[1:].strip(), dot=True)
    if cmd_low in RP:
        return await handle_rp(update, context, cmd_low)

    if _cooldown(user.id, cmd_low):
        return

    from handlers.clan_cards import handle as handle_clan_card
    if await handle_clan_card(update, context, cmd_low, text):
        return
    if await handle_monopoly_text(update, context, cmd_low):
        return

    if await handle_profile_text(update, context, cmd_low, text):
        return

    if await handle_adminfun_text(update, context, cmd_low, text):
        return

    if await handle_meter_text(update, context, cmd_low, text):
        return

    if await handle_vip_text(update, context, cmd_low, text):
        return

    if await handle_pass_text(update, context, cmd_low, text):
        return

    if await handle_ach_text(update, context, cmd_low, text):
        return

    if await handle_chips_text(update, context, cmd_low, text):
        return

    if await handle_needs_text(update, context, cmd_low, text):
        return
    if await handle_venue_text(update, context, cmd_low, text):
        return
    if await handle_rent_text(update, context, cmd_low, text):
        return
    if await handle_cat_text(update, context, cmd_low, text):
        return
    if await handle_games2_text(update, context, cmd_low, text):
        return
    if await handle_ref_text(update, context, cmd_low, text):
        return
    if await handle_draw_text(update, context, cmd_low, text):
        return
    if await handle_farm_text(update, context, cmd_low, text):
        return

    if await handle_petbattle_text(update, context, cmd_low, text):
        return

    if await handle_pay_text(update, context, cmd_low, text):
        return

    if await handle_finance_text(update, context, cmd_low, text):
        return

    if await handle_coop_text(update, context, cmd_low, text):
        return

    from handlers.crypto import handle_crypto_text
    if await handle_crypto_text(update, context, cmd_low, text):
        return
    if await handle_court_text(update, context, cmd_low, text):
        return

    if await handle_admin_text(update, context, cmd_low, text):
        return

    if await handle_live_text(update, context, cmd_low, text):
        return

    if await handle_casino_text(update, context, cmd_low, text):
        return

    if await handle_mafia_text(update, context, cmd_low, text):
        return

    if await handle_clan_text(update, context, cmd_low, text):
        return

    if await handle_virus_text(update, context, cmd_low, text):
        return

    if await handle_miniapp(update, context, cmd_low):
        return

    if await handle_life(update, context, cmd_low, text):
        return

    if await handle_relation(update, context, cmd_low):
        return

    if await run_alias(update, context, low, text):
        return

    if cmd_low in ("профиль", "мой профиль"):
        from handlers.profiles import send_profile
        return await send_profile(update, context, target_user(update) or user)

    await try_quiz(update, text)

    if chat.id != CHAT_ID and not (TEST_CHAT_COUNTS and chat.id == TEST_CHAT_ID):
        return          # в тестовом чате активность не начисляется (см. TEST_CHAT_COUNTS в config.py)

    if getattr(msg, "forward_origin", None) or getattr(msg, "forward_date", None):
        return
    if not is_meaningful(text):
        return
    t = time.time()
    if t - last_ts.get(user.id, 0) < SPAM_SEC:
        return
    recent = last_texts.setdefault(user.id, [])
    key = norm(text)
    if key in recent:
        return
    recent.append(key)
    del recent[:-5]
    last_ts[user.id] = t

    is_reply = bool(msg.reply_to_message and msg.reply_to_message.from_user
                    and msg.reply_to_message.from_user.id != user.id
                    and not msg.reply_to_message.from_user.is_bot)
    if not msg.sender_chat and not msg.via_bot:
        mark_active(chat.id, user.id)
        record_activity(chat.id, user.id, msg.message_id, text, int(msg.date.timestamp()))
    events = add_counted(user.id, msg.message_id, is_reply, text)
    if events is not None and not msg.sender_chat and not msg.via_bot:
        from services.clan_hq import record as clan_dialogue
        from database.db import db as clan_database
        try:
            clan_dialogue(clan_database,user.id,chat.id,msg.message_id,is_reply,int(msg.date.timestamp()))
        except Exception:
            from core.logger import log
            log.exception("Кланы · не удалось учесть сообщение")
    if events is not None and len(text.split()) >= 5:
        from services.xp import bump
        bump(user.id, "longmsg")
    if is_reply:
        rel_add(user.id, msg.reply_to_message.from_user.id, 1)
    count_words(text)
    if events:
        await reply(update, "\n".join(events))
    await check_quests(context.bot, user.id, chat.id)
