# -*- coding: utf-8 -*-
"""Реклама «@bloya в нике»: раз в неделю бот выбирает победителей среди тех, у кого @bloya в имени, и владелец дарит подарки.
Команды: «ник бонус» (правила и статус), владелец: «ник розыгрыш» (провести сейчас), «ник победителей N»."""

import logging
import random
import time

from config import CHAT_ID, HTML
from core.helpers import reply
from core.utils import esc, is_owner, link, now
from database.db import db
from database.state import state_get, state_set

log = logging.getLogger("nickpromo")
TAG = "@bloya"
DEFAULT_WINNERS = 3
ACTIVE_DAYS = 7

RULES = ("🛡 <b>Под защитой @bloya</b>\n"
         "Поставь <code>@bloya</code> в своё имя или фамилию в Telegram, и каждую неделю бот выбирает победителей, которым владелец дарит подарки 🎁\n\n"
         "• победителей: {n} каждое воскресенье;\n"
         "• участвуют те, кто писал в чате за последние {d} дней и у кого @bloya в имени на момент розыгрыша;\n"
         "• чем больше сообщений за неделю, тем выше шанс (но выиграть может и новичок).\n\n"
         "Сейчас участвуют: <b>{c}</b>. Проверка имени: «ник бонус»")


def _n():
    v = state_get("nickpromo_n")
    return int(v) if v and v.isdigit() and int(v) > 0 else DEFAULT_WINNERS


async def _has_tag(bot, uid):
    try:
        m = await bot.get_chat_member(CHAT_ID, uid)
        u = m.user
        full = f"{u.first_name or ''} {u.last_name or ''}".lower()
        return TAG in full
    except Exception:
        return False


async def candidates(bot):
    since = time.time() - ACTIVE_DAYS * 86400
    rows = db.execute("SELECT user_id, name, total FROM users WHERE last_seen>? AND registered=1", (since,)).fetchall()
    out = []
    for r in rows:
        if is_owner_id(r["user_id"]):
            continue
        if await _has_tag(bot, r["user_id"]):        # проверяем реальное имя в чате
            out.append(r)
    return out


def is_owner_id(uid):
    from config import OWNER_ID
    oid = str(OWNER_ID) if OWNER_ID else (state_get("owner_id") or "")
    return str(uid) == str(oid)


async def run_draw(bot, announce=True):
    cands = await candidates(bot)
    if not cands:
        if announce:
            await bot.send_message(CHAT_ID, f"🛡 Розыгрыш «под защитой {TAG}»: пока никто не поставил {TAG} в имя. "
                                            f"Поставь и участвуй в следующем: «ник бонус»", parse_mode=HTML)
        return []
    pool = list(cands)
    winners = []
    for _ in range(min(_n(), len(pool))):
        w = random.choices(pool, weights=[1 + min(r["total"] or 0, 400) ** 0.5 for r in pool], k=1)[0]
        winners.append(w)
        pool.remove(w)
    text = ("🛡🎁 <b>Итоги недели «под защитой @bloya»</b>\nПобедители:\n" +
            "\n".join(f"{i}. {link(w['user_id'], w['name'] or '?')}" for i, w in enumerate(winners, 1)) +
            f"\n\nУчаствовало: {len(cands)}. Подарки выдаёт владелец. Хочешь в следующий раз? Поставь {TAG} в имя 😉")
    if announce:
        await bot.send_message(CHAT_ID, text, parse_mode=HTML)
    try:
        from handlers.codeword import _dbg

        class C:
            pass
        c = C(); c.bot = bot
        await _dbg(c, "🛡 Победители «под защитой @bloya» (выдать подарки):\n" +
                      "\n".join(f"• {w['name']} (id {w['user_id']})" for w in winners))
    except Exception:
        pass
    return winners


async def weekly_tick(bot):
    """Планировщик: в воскресенье после 19:00 один раз в неделю."""
    n = now()
    if n.weekday() != 6 or n.hour < 19:
        return
    wk = n.strftime("%G-%V")
    if state_get("nickpromo_week") == wk:
        return
    state_set("nickpromo_week", wk)
    await run_draw(bot)


async def handle_nickpromo_text(update, context, low):
    if low not in ("ник бонус", "ник розыгрыш", "ник победителей") and not low.startswith("ник победителей "):
        return False
    me = update.effective_user
    if low == "ник бонус":
        has = await _has_tag(context.bot, me.id)
        n_c = len(await candidates(context.bot))
        await reply(update, RULES.format(n=_n(), d=ACTIVE_DAYS, c=n_c) +
                            f"\n\nТвоё имя: {'✅ @bloya есть, ты участвуешь' if has else '❌ @bloya нет в имени'}")
        return True
    if not is_owner(me):
        return True
    if low == "ник розыгрыш":
        await run_draw(context.bot)
    elif low.startswith("ник победителей "):
        arg = low.split()[-1]
        if arg.isdigit() and 1 <= int(arg) <= 10:
            state_set("nickpromo_n", arg)
        await reply(update, f"✅ Победителей в неделю: {_n()}")
    return True
