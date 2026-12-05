# -*- coding: utf-8 -*-
"""Конкурс каждые 3 дня. Планировщик + команды: «конкурс» (статус и топ), владелец: «конкурс старт/итог/вкл/выкл», «лимит бизнеса N»."""

import logging
import re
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
            "Через 3 дня подведём итоги: 3 победителя получат <b>приз</b> (подарок от владельца) 🎁\n\n"
            "Очки = заработанные славКоины за эти 3 дня + 2 за каждое сообщение. "
            "Считается прирост, а не общий баланс, поэтому новички тоже могут победить 💪\n\n"
            "⚠️ <b>Участие добровольное.</b> Победители теряют <b>все славКоины</b>, а их доход на "
            f"{C.PENALTY_D} дня снижается на {C.PENALTY_PCT}%: взамен они получают приз. "
            "Не хочешь рисковать монетами: не жми кнопку, ничего не потеряешь.\n"
            "Спам и накрутка снимают очки или исключают из конкурса.\n\n"
            "Прогресс: «конкурс». Подарки от 100⭐ в магазине на время конкурса недоступны.")


def _join_kb():
    from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
    return M([[B("✅ Участвую (монеты заберут при победе)", callback_data="ct:join")],
              [B("❌ Не участвую / выйти", callback_data="ct:leave")]])


async def on_contest_btn(update, context):
    q = update.callback_query
    from core.utils import touch
    me = q.from_user
    touch(me)
    act = (q.data or "").split(":")[1]
    if not C.active():
        return await q.answer("Набор на конкурс сейчас не идёт", show_alert=True)
    from services.contest import _is_owner
    if _is_owner(me.id):
        return await q.answer("Владелец в конкурсе не участвует", show_alert=True)
    if act == "join":
        C.join(me.id)
        return await q.answer(f"Ты участвуешь! Очки идут с этого момента. Если победишь: монеты обнулятся, доход −{C.PENALTY_PCT}% на {C.PENALTY_D} дня, "
                              "но получишь приз 🎁. Выйти можно кнопкой или «конкурс выйти»", show_alert=True)
    C.leave(me.id)
    await q.answer("Ты не участвуешь в этом конкурсе", show_alert=True)


async def contest_tick(bot):
    if state_get("contest_on") == "0":
        return
    if C._cid() == 0 or float(state_get("contest_end") or 0) == 0:
        # нет активного конкурса: открываем новый
        cid, end = C.start_new()
        await bot.send_message(CHAT_ID, _start_text(end), parse_mode=HTML, reply_markup=_join_kb())
        state_set("contest_optin", "1")
        return
    if state_get("contest_optin") != "1":
        # конкурс шёл до введения добровольного участия: объявляем новое правило, участники должны подтвердить участие
        state_set("contest_optin", "1")
        await bot.send_message(CHAT_ID, "🏆 <b>Изменение правил конкурса!</b>\n" + _start_text(float(state_get("contest_end"))).split("\n", 1)[1],
                               parse_mode=HTML, reply_markup=_join_kb())
        return
    end = float(state_get("contest_end"))
    start = float(state_get("contest_start") or 0)
    if time.time() >= end:
        await announce_finish(bot)
        cid, end2 = C.start_new()
        await bot.send_message(CHAT_ID, _start_text(end2), parse_mode=HTML, reply_markup=_join_kb())
    elif state_get("contest_mid") != "1" and time.time() > start + (end - start) / 2:
        state_set("contest_mid", "1")
        top = C.scores()[:5]
        lines = [f"{i}. {link(u, esc(C.clean_name(n)))}: {sc}" for i, (u, n, sc, e, m) in enumerate(top, 1)]
        await bot.send_message(CHAT_ID, "⏳ <b>Конкурс: половина пути</b>\nДо итога " + _fmt_left(end) + "\n" +
                               ("\n".join(lines) if lines else "Пока никто не набрал очков, самое время начать!") +
                               "\n\nДогнать можно, особенно если работаешь и общаешься 😉\nУчаствуют только те, кто нажал «✅ Участвую»",
                               parse_mode=HTML, reply_markup=_join_kb())


async def announce_finish(bot):
    cid, res = C.finish()
    if not res:
        await bot.send_message(CHAT_ID, "🏁 <b>Итоги конкурса</b>: никто не набрал достаточно очков. Следующий конкурс уже открыт!", parse_mode=HTML)
        return
    medals = ["🥇", "🥈", "🥉", "🏅"]
    lines = [f"{medals[min(i, 3)]} {link(u, esc(C.clean_name(n)))}: {sc} очков" for i, (u, n, sc, b) in enumerate(res)]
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


async def _adjust(update, m):
    from core.utils import find_by_username, touch
    act, un, amt, reason = m.group(1), m.group(2), m.group(3), (m.group(4) or "").strip()
    rep = update.effective_message.reply_to_message
    if un:
        row = find_by_username(un)
        if not row:
            await reply(update, "Не нашёл такого участника.")
            return True
        uid, name = row["user_id"], row["name"]
    elif rep and rep.from_user and not rep.from_user.is_bot:
        touch(rep.from_user)
        uid, name = rep.from_user.id, rep.from_user.full_name
    else:
        await reply(update, "Формат: «конкурс минус @юз 100 причина», «конкурс минус @юз 50% причина», "
                            "«конкурс обнулить @юз» или «конкурс вернуть @юз» (можно ответом на сообщение).")
        return True
    if not C.active():
        await reply(update, "Сейчас набор на конкурс не идёт.")
        return True
    cur = C.score_of(uid)
    before = cur[2] if cur else 0
    if act == "вернуть":
        C.reset_adjust(uid)
        txt = "вернул очки"
    elif act == "обнулить":
        C.adjust(uid, -max(before, 0) - 10 ** 6)
        txt = "обнулил очки за спам"
    else:
        if not amt:
            await reply(update, "Сколько снять? «конкурс минус @юз 100» или «50%».")
            return True
        d = before * min(int(amt[:-1]), 100) // 100 if amt.endswith("%") else int(amt)
        C.adjust(uid, -d)
        txt = f"снял {d} очков за спам"
    now = C.score_of(uid)
    await reply(update, f"⚖️ Конкурс: {link(uid, esc(C.clean_name(name)))}: {txt}"
                        + (f" ({esc(reason)})" if reason else "") + f"\nБыло {before}, стало {now[2] if now else 0}")
    return True


async def handle_contest_text(update, context, low):
    if low.startswith("запрет дорогих"):
        if not is_owner(update.effective_user):
            return True
        arg = low.split()[-1]
        if arg in ("вкл", "выкл", "авто"):
            state_set("gift_ban", {"вкл": "1", "выкл": "0", "авто": "auto"}[arg])
        from services.economy import high_ban_on
        await reply(update, f"🔒 Запрет подарков от 100⭐ сейчас: {'включён' if high_ban_on() else 'выключен'} "
                            f"(режим: {state_get('gift_ban') or 'авто, пока идёт конкурс'}). «запрет дорогих вкл/выкл/авто»")
        return True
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
    m = re.match(r"^(минус|обнулить|вернуть)\s*(?:@(\w+))?\s*(\d+%?)?\s*(.*)$", arg, re.S)
    if m and is_owner(me):
        return await _adjust(update, m)
    if arg in ("с нуля", "пересчитать", "обнулить всех") and is_owner(me):
        if not C.active():
            await reply(update, "Сейчас набор на конкурс не идёт.")
            return True
        n = C.rebase_all()
        await reply(update, f"♻️ Очки {n} участников пересчитаны с нуля: считаются сообщения и заработок с этого момента.")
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
        await context.bot.send_message(CHAT_ID, _start_text(end), parse_mode=HTML, reply_markup=_join_kb())
        state_set("contest_optin", "1")
        return True
    if arg in ("участвовать", "участвую", "выйти"):
        if not C.active():
            await reply(update, "Сейчас набор на конкурс не идёт.")
        elif arg == "выйти":
            C.leave(me.id)
            await reply(update, "Ты не участвуешь в этом конкурсе.")
        elif C._is_owner(me.id):
            await reply(update, "Владелец в конкурсе не участвует.")
        else:
            C.join(me.id)
            await reply(update, f"✅ Ты участвуешь, очки идут с этого момента. Если победишь: монеты обнулятся, доход −{C.PENALTY_PCT}% на {C.PENALTY_D} дня, "
                                "но получишь приз 🎁. Выйти: «конкурс выйти»")
        return True
    if not C.active():
        await reply(update, "🏆 Сейчас набор на конкурс не идёт. Скоро новый!")
        return True
    end = float(state_get("contest_end"))
    sc = C.scores()
    mine = next(((i, r) for i, r in enumerate(sc, 1) if r[0] == me.id), None)
    lines = [f"{i}. {link(u, esc(C.clean_name(n)))}: {s}" for i, (u, n, s, e, m) in enumerate(sc[:10], 1)]
    txt = (f"🏆 <b>Конкурс</b>: до итога {_fmt_left(end)}\nОчки = заработанные славКоины + 2 за сообщение.\n\n" +
           ("\n".join(lines) if lines else "Пока никто не набрал очков") +
           (f"\n\nТы: {mine[0]} место, {mine[1][2]} очков" if mine else
            ("\n\nУ тебя пока нет очков: поработай и пообщайся!" if C.joined(me.id) else
             "\n\nТы пока не участвуешь: «конкурс участвовать»")) +
           f"\nУчастников: {C.joined_count()}. Победители теряют все славКоины, но получают приз.")
    await reply(update, txt, reply_markup=_join_kb())
    return True
