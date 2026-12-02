# -*- coding: utf-8 -*-
"""Конкурс каждые 3 дня. Планировщик + команды: «конкурс» (статус и топ), владелец: «конкурс старт/итог/вкл/выкл», «лимит бизнеса N»."""

import logging
import time

from config import CHAT_ID, HTML
from core.helpers import reply
from core.utils import esc, is_owner, link
from database.state import state_get, state_set
from services import contest as C
from services.economy import COIN

log = logging.getLogger("contest")


def _fmt_left(end):
    s = max(0, int(end - time.time()))
    d, h = divmod(s // 3600, 24)
    return f"{d} д. {h} ч." if d else f"{h} ч. {(s % 3600) // 60} мин."


def _start_text(end):
    return ("🏆 <b>Набор на конкурс открыт!</b>\n"
            f"Через 3 дня подведём итоги: 3 победителя получат подарки от владельца 🎁\n\n"
            "Очки = заработанные славКоины за эти 3 дня + активность в чате (сообщения). "
            "Считается прирост, а не общий баланс, поэтому новички тоже могут победить 💪\n"
            "Участвуешь автоматически, просто работай и общайся. Прогресс: «конкурс»\n\n"
            f"<i>Победители теряют монеты, а их доход на 3 дня снижается на {C.PENALTY_PCT}%.</i>")


async def contest_tick(bot):
    if state_get("contest_on") == "0":
        return
    if C._cid() == 0 or float(state_get("contest_end") or 0) == 0:
        # нет активного конкурса: открываем новый
        cid, end = C.start_new()
        await bot.send_message(CHAT_ID, _start_text(end), parse_mode=HTML)
        return
    end = float(state_get("contest_end"))
    start = float(state_get("contest_start") or 0)
    if time.time() >= end:
        await announce_finish(bot)
        cid, end2 = C.start_new()
        await bot.send_message(CHAT_ID, _start_text(end2), parse_mode=HTML)
    elif state_get("contest_mid") != "1" and time.time() > start + (end - start) / 2:
        state_set("contest_mid", "1")
        top = C.scores()[:5]
        lines = [f"{i}. {link(u, esc(n))}: {sc}" for i, (u, n, sc, e, m) in enumerate(top, 1)]
        await bot.send_message(CHAT_ID, "⏳ <b>Конкурс: половина пути</b>\nДо итога " + _fmt_left(end) + "\n" +
                               ("\n".join(lines) if lines else "Пока никто не набрал очков, самое время начать!") +
                               "\n\nДогнать можно, особенно если работаешь и общаешься 😉", parse_mode=HTML)


async def announce_finish(bot):
    cid, res = C.finish()
    if not res:
        await bot.send_message(CHAT_ID, "🏁 <b>Итоги конкурса</b>: никто не набрал достаточно очков. Следующий конкурс уже открыт!", parse_mode=HTML)
        return
    medals = ["🥇", "🥈", "🥉", "🏅"]
    lines = [f"{medals[min(i, 3)]} {link(u, esc(n))}: {sc} очков" for i, (u, n, sc, b) in enumerate(res)]
    await bot.send_message(CHAT_ID, "🏁 <b>Итоги конкурса!</b>\n" + "\n".join(lines) +
                           f"\n\nПобедители получат подарки от владельца 🎁 Их монеты обнулены, а доход на {C.PENALTY_D} дня "
                           f"снижен на {C.PENALTY_PCT}%. Новый конкурс уже открыт, участвуй!", parse_mode=HTML)
    try:
        from handlers.codeword import _dbg

        class X:
            pass
        x = X(); x.bot = bot
        await _dbg(x, "🏆 Победители конкурса (выдать подарки):\n" +
                   "\n".join(f"• {n} (id {u}), очков {sc}, монет было {b}" for u, n, sc, b in res))
    except Exception:
        pass


async def handle_contest_text(update, context, low):
    if low in ("лимит бизнеса",) or low.startswith("лимит бизнеса "):
        if not is_owner(update.effective_user):
            return True
        arg = low.split()[-1]
        if arg.isdigit() and int(arg) > 0:
            state_set("biz_day_cap", arg)
        from services.economy import biz_cap
        await reply(update, f"✅ Дневной лимит дохода бизнеса: {biz_cap()} {COIN}")
        return True
    if not (low == "конкурс" or low.startswith("конкурс ")):
        return False
    me = update.effective_user
    arg = low[len("конкурс"):].strip()
    if arg in ("старт", "итог", "вкл", "выкл") and not is_owner(me):
        return True
    if arg == "вкл" or arg == "выкл":
        state_set("contest_on", "1" if arg == "вкл" else "0")
        await reply(update, "✅ Конкурс " + ("включён" if arg == "вкл" else "выключен"))
        return True
    if arg == "итог":
        await announce_finish(context.bot)
        return True
    if arg == "старт":
        cid, end = C.start_new()
        await context.bot.send_message(CHAT_ID, _start_text(end), parse_mode=HTML)
        return True
    if not C.active():
        await reply(update, "🏆 Сейчас набор на конкурс не идёт. Скоро новый!")
        return True
    end = float(state_get("contest_end"))
    sc = C.scores()
    mine = next(((i, r) for i, r in enumerate(sc, 1) if r[0] == me.id), None)
    lines = [f"{i}. {link(u, esc(n))}: {s}" for i, (u, n, s, e, m) in enumerate(sc[:10], 1)]
    txt = (f"🏆 <b>Конкурс</b>: до итога {_fmt_left(end)}\nОчки = заработанные славКоины + 2 за сообщение.\n\n" +
           ("\n".join(lines) if lines else "Пока никто не набрал очков") +
           (f"\n\nТы: {mine[0]} место, {mine[1][2]} очков" if mine else "\n\nУ тебя пока нет очков: поработай и пообщайся!"))
    await reply(update, txt)
    return True
