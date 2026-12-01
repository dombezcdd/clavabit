# -*- coding: utf-8 -*-
"""Партнёрка: у каждого игрока своя ссылка на бота. Награда за приглашённого, когда он начнёт общаться в чате.
Команды: «партнёрка», «моя ссылка», «рефералка», «мои приглашённые»."""

import logging
import time
from urllib.parse import quote

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup

from config import ALLOWED, HTML
from core.helpers import reply
from core.utils import disp, esc, link, touch
from database.db import db
from services.casino import chips_add
from services.economy import COIN, give_coins

log = logging.getLogger("referral")
NEED_MSGS = 30            # сообщений в чате, после которых приглашённый «засчитан»
PAY_COINS = 150
PAY_CHIPS = 100
WORDS = {"партнёрка", "партнерка", "моя ссылка", "рефералка", "реферальная ссылка", "мои приглашённые", "мои приглашенные"}


GIFT_EVERY = 5                       # сколько проверенных приглашённых нужно на один подарок
CHANNEL = "@clubClaveka"
CHAT = -1002299660550
CHAT_LINK = "https://t.me/clavekchat"
CHANNEL_LINK = "https://t.me/clubClaveka"


def _init():
    db.execute("CREATE TABLE IF NOT EXISTS referrals(invited INTEGER PRIMARY KEY, inviter INTEGER, ts REAL, paid INTEGER DEFAULT 0)")
    try:
        db.execute("ALTER TABLE referrals ADD COLUMN verified INTEGER DEFAULT 0")
    except Exception:
        pass
    db.execute("CREATE TABLE IF NOT EXISTS ref_gifts(inviter INTEGER PRIMARY KEY, given INTEGER DEFAULT 0)")
    db.commit()


def gift_on():
    from database.state import state_get
    return state_get("refgift_on") != "0"


def need_n():
    from database.state import state_get
    v = state_get("refgift_n")
    return int(v) if v and v.isdigit() and int(v) > 0 else GIFT_EVERY


def _gate_kb(uid):
    return InlineKeyboardMarkup([[B("📢 Канал", url=CHANNEL_LINK), B("💬 Чат", url=CHAT_LINK)],
                                 [B("✅ Я подписался", callback_data=f"rf:chk:{uid}")]])


GATE_TEXT = ("Чтобы тебя засчитали другу, подпишись на <b>канал</b> и <b>чат</b>, "
             "затем нажми «✅ Я подписался».")


async def _subscribed(bot, uid):
    for chat in (CHANNEL, CHAT):
        try:
            m = await bot.get_chat_member(chat, uid)
        except Exception as ex:
            log.warning("sub check %s: %r", chat, ex)
            return False
        if str(getattr(m.status, "value", m.status)) not in ("member", "administrator", "creator", "restricted"):
            return False
    return True


async def _find_gift(bot):
    from database.state import state_get
    gid = state_get("refgift_id")
    if gid:
        return gid
    gifts = (await bot.get_available_gifts()).gifts
    for g in gifts:
        if g.star_count == 15 and (g.sticker.emoji or "") == "🧸":
            return g.id
    for g in gifts:
        if g.star_count == 15:
            return g.id
    return None


async def give_gift_if_due(bot, inviter):
    """Каждые N проверенных приглашённых — подарок через бота."""
    if not gift_on():
        return
    ok = db.execute("SELECT COUNT(*) c FROM referrals WHERE inviter=? AND verified=1", (inviter,)).fetchone()["c"]
    db.execute("INSERT OR IGNORE INTO ref_gifts(inviter, given) VALUES(?,0)", (inviter,))
    given = db.execute("SELECT given FROM ref_gifts WHERE inviter=?", (inviter,)).fetchone()["given"]
    while ok // need_n() > given:
        try:
            gid = await _find_gift(bot)
            if not gid:
                raise RuntimeError("подарок не найден (задай «рефподарок id»)")
            await bot.send_gift(user_id=inviter, gift_id=gid, text="За приглашённых друзей 🎁")
        except Exception as ex:
            log.error("ref gift failed: %r", ex)
            from handlers.codeword import _dbg
            class _C: pass
            c = _C(); c.bot = bot
            await _dbg(c, f"⚠️ Не вышло отправить реф-подарок пользователю {inviter}: {ex}\nПроверь «кодовый баланс» и пополни: «кодовый пополнить N».")
            return
        given += 1
        db.execute("UPDATE ref_gifts SET given=? WHERE inviter=?", (given, inviter))
        db.commit()
        try:
            await bot.send_message(inviter, f"🎁 Ты пригласил {need_n() * given} друзей — лови подарок от бота!")
        except Exception:
            pass


async def on_ref_btn(update, context):
    q = update.callback_query
    p = (q.data or "").split(":")
    if len(p) != 3 or not p[2].isdigit() or q.from_user.id != int(p[2]):
        return await q.answer("Это кнопка другого игрока", show_alert=True)
    _init()
    me = q.from_user
    r = db.execute("SELECT * FROM referrals WHERE invited=?", (me.id,)).fetchone()
    if not r:
        return await q.answer("Приглашение не найдено", show_alert=True)
    if r["verified"]:
        return await q.answer("Ты уже засчитан ✅", show_alert=True)
    if me.is_bot:
        return await q.answer()
    try:
        photos = await context.bot.get_user_profile_photos(me.id, limit=1)
        has_photo = photos.total_count > 0
    except Exception:
        has_photo = True
    if not has_photo:
        return await q.answer("Поставь фото профиля и нажми ещё раз", show_alert=True)
    if not await _subscribed(context.bot, me.id):
        return await q.answer("Подпишись и на канал, и на чат, потом нажми снова", show_alert=True)
    db.execute("UPDATE referrals SET verified=1 WHERE invited=?", (me.id,))
    db.commit()
    await q.answer("Готово! Ты засчитан другу ✅", show_alert=True)
    try:
        await q.edit_message_text("✅ Подписка подтверждена, спасибо! Друг уже получает прогресс к подарку 🎁")
    except Exception:
        pass
    await give_gift_if_due(context.bot, r["inviter"])


async def handle_refgift_admin(update, context, low, text):
    """Владелец в личке: «рефподарок статус|вкл|выкл|id N|порог N»."""
    if not low.startswith("рефподарок"):
        return False
    from database.state import state_set
    arg = low[len("рефподарок"):].strip()
    if arg == "вкл" or arg == "выкл":
        state_set("refgift_on", "1" if arg == "вкл" else "0")
    elif arg.startswith("id "):
        state_set("refgift_id", arg[3:].strip())
    elif arg.startswith("порог ") and arg[6:].strip().isdigit():
        state_set("refgift_n", arg[6:].strip())
    _init()
    ok = db.execute("SELECT COUNT(*) c FROM referrals WHERE verified=1").fetchone()["c"]
    from database.state import state_get
    await reply(update, f"🎁 Реф-подарок: {'включён ✅' if gift_on() else 'выключен ⏸'}\n"
                        f"Порог: каждые {need_n()} проверенных приглашённых\n"
                        f"Подарок: {state_get('refgift_id') or 'мишка за 15⭐ (авто)'}\n"
                        f"Проверенных приглашённых всего: {ok}\n\n"
                        "Команды: «рефподарок вкл/выкл», «рефподарок порог N», «рефподарок id ID» (пусто = мишка)")
    return True


async def register_from_start(update, context, code):
    """/start inv_<id>: запоминает, кто пригласил. -> True, если обработано."""
    _init()
    me = update.effective_user
    try:
        inviter = int(code[4:])
    except ValueError:
        return False
    row = db.execute("SELECT total FROM users WHERE user_id=?", (me.id,)).fetchone()
    known = row is not None and (row["total"] or 0) >= 5
    already = db.execute("SELECT 1 FROM referrals WHERE invited=?", (me.id,)).fetchone()
    if inviter == me.id or known or already:
        text = "Ты уже с нами 🙂 Свою партнёрскую ссылку смотри командой «партнёрка» в чате."
    else:
        db.execute("INSERT INTO referrals(invited, inviter, ts) VALUES(?,?,?)", (me.id, inviter, time.time()))
        db.commit()
        text = ("👋 Добро пожаловать! Тебя пригласил друг. Заходи в чат, общайся и играй: "
                "за твою активность друг получит награду 🎁")
    from handlers.menu import menu_kb
    await update.effective_message.reply_text(text, reply_markup=menu_kb())
    if "Тебя пригласил" in text:
        await update.effective_message.reply_text(GATE_TEXT, parse_mode=HTML, reply_markup=_gate_kb(me.id))
    return True


async def settle(bot, invited):
    """Если приглашённый уже достаточно активен, платит пригласившему."""
    _init()
    r = db.execute("SELECT * FROM referrals WHERE invited=? AND paid=0", (invited,)).fetchone()
    if not r:
        return
    u = db.execute("SELECT total FROM users WHERE user_id=?", (invited,)).fetchone()
    if not u or (u["total"] or 0) < NEED_MSGS:
        return
    db.execute("UPDATE referrals SET paid=1 WHERE invited=? AND paid=0", (invited,))
    db.commit()
    give_coins(r["inviter"], PAY_COINS)
    chips_add(r["inviter"], PAY_CHIPS)
    try:
        await bot.send_message(r["inviter"], f"🎉 Твой друг начал общаться в чате! Награда: +{PAY_COINS} {COIN} и +{PAY_CHIPS} 💵 славБакс",
                               parse_mode=HTML)
    except Exception:
        pass


async def show_partner(update, bot):
    me = update.effective_user
    touch(me)
    _init()
    url = f"https://t.me/{bot.username}?start=inv_{me.id}"
    rows = db.execute("SELECT paid, verified FROM referrals WHERE inviter=?", (me.id,)).fetchall()
    paid = sum(1 for r in rows if r["paid"])
    ver = sum(1 for r in rows if r["verified"])
    kb = InlineKeyboardMarkup([[B("📤 Поделиться ссылкой",
                                  url=f"https://t.me/share/url?url={quote(url)}&text={quote('Заходи в наш чат и играй! 🎮')}")]])
    await reply(update, f"🤝 <b>Партнёрка</b>\nТвоя ссылка:\n<code>{url}</code>\n\n"
                        f"Друг переходит по ссылке, подписывается на канал и чат и нажимает «✅ Я подписался».\n"
                        f"🎁 Каждые {need_n()} таких друзей: подарок от бота.\n"
                        f"💰 Когда друг напишет {NEED_MSGS} сообщений в чате: {PAY_COINS} {COIN} и {PAY_CHIPS} 💵 славБакс.\n\n"
                        f"Приглашено: {len(rows)} · подписались: {ver} · засчитано по сообщениям: {paid}",
                reply_markup=kb)


async def handle_ref_text(update, context, low, text):
    me = update.effective_user
    if update.effective_chat.id in ALLOWED:
        await settle(context.bot, me.id)
    if low.strip() not in WORDS:
        return False
    if update.effective_chat.id not in ALLOWED and update.effective_chat.type != "private":
        return False
    touch(me)
    _init()
    await settle_inviter_side(context.bot, me.id)
    url = f"https://t.me/{context.bot.username}?start=inv_{me.id}"
    rows = db.execute("SELECT paid FROM referrals WHERE inviter=?", (me.id,)).fetchall()
    paid = sum(1 for r in rows if r["paid"])
    kb = InlineKeyboardMarkup([[B("📤 Поделиться ссылкой",
                                  url=f"https://t.me/share/url?url={quote(url)}&text={quote('Заходи в наш чат и играй! 🎮')}")]])
    await reply(update, f"🤝 <b>Партнёрка</b>\nТвоя ссылка:\n<code>{url}</code>\n\n"
                        f"Друг переходит по ней и пишет в чат. Когда у него наберётся {NEED_MSGS} сообщений, "
                        f"ты получаешь <b>{PAY_COINS} {COIN}</b> и <b>{PAY_CHIPS} 💵 славБакс</b>.\n\n"
                        f"Приглашено: {len(rows)} · засчитано: {paid} · заработано: {paid * PAY_COINS} {COIN}\n"
                        + (f"🎁 Подарок от бота: каждые {need_n()} друзей, подписавшихся на канал и чат. "
                           f"Сейчас: {db.execute('SELECT COUNT(*) c FROM referrals WHERE inviter=? AND verified=1', (me.id,)).fetchone()['c']}"
                           if gift_on() else ""),
                reply_markup=kb)
    return True


async def settle_inviter_side(bot, inviter):
    for r in db.execute("SELECT invited FROM referrals WHERE inviter=? AND paid=0", (inviter,)).fetchall():
        await settle(bot, r["invited"])
