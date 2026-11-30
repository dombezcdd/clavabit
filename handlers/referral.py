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


def _init():
    db.execute("CREATE TABLE IF NOT EXISTS referrals(invited INTEGER PRIMARY KEY, inviter INTEGER, ts REAL, paid INTEGER DEFAULT 0)")
    db.commit()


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
                        f"Приглашено: {len(rows)} · засчитано: {paid} · заработано: {paid * PAY_COINS} {COIN}",
                reply_markup=kb)
    return True


async def settle_inviter_side(bot, inviter):
    for r in db.execute("SELECT invited FROM referrals WHERE inviter=? AND paid=0", (inviter,)).fetchall():
        await settle(bot, r["invited"])
