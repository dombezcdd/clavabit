# -*- coding: utf-8 -*-
"""Мафия: лобби в чате, роли и ночные действия в личке, голосование в личке, картинки."""

import asyncio
import time
from database.db import db
from services.vip import is_vip

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest, Forbidden

from config import ALLOWED, HTML
from core.helpers import reply
from core.logger import log
from core.ranks import has_rank
from core.utils import disp, esc, link, touch
from database.state import state_get
from handlers.finance import _send_photo
from services.mafia import (KILL_TEXT, MAX_PLAYERS, MIN_PLAYERS, ROLES, Game)
from services.mafia_cards import end_card, phase_card, role_card

NIGHT_SEC, DISC_SEC, VOTE_SEC, HUNTER_SEC, LOBBY_SEC = 60, 75, 40, 30, 300
GAMES, CHAT_GAME = {}, {}
_next = [time.time_ns() // 1000000]
B = InlineKeyboardButton
_render_slot = asyncio.Semaphore(1)


async def _card(target, factory, caption, reply_markup=None, key=None):
    # Не рисуем повторно, если Telegram уже хранит эту карточку.
    if key and state_get("fid_" + key):
        return await _send_photo(target, factory, caption, reply_markup=reply_markup, key=key)
    try:
        async with _render_slot:
            data = await asyncio.to_thread(factory)
    except Exception:
        log.exception("Мафия: карточка")
        bot, uid = target
        return await bot.send_message(uid, caption, parse_mode=HTML, reply_markup=reply_markup)
    return await _send_photo(target, data, caption, reply_markup=reply_markup, key=key)


def _kb(rows):
    return InlineKeyboardMarkup(rows)


def _name(g, uid):
    return link(uid, g.players[uid].name)


def _short(name):
    return (name or "?")[:22]


async def dm(bot, uid, text, kb=None, photo=None, pkey=None):
    try:
        if photo is not None:
            await _card((bot, uid), photo, text, reply_markup=kb, key=pkey)
        else:
            await bot.send_message(uid, text, parse_mode=HTML, reply_markup=kb)
        return True
    except Forbidden:
        return False
    except Exception as e:
        log.warning("mafia dm %s: %r", uid, e)
        return False


def _lobby_text(g):
    lines = ["🎭 <b>МАФИЯ</b> · набор игроков",
             f"Нужно от {MIN_PLAYERS} до {MAX_PLAYERS}. Роли придут в личку бота, ночью действуешь там же.",
             f"Режим хоррор (Кошмар от 10 игроков): {'🩸 включён' if g.horror else 'выключен'}", ""]
    for i, p in enumerate(g.players.values(), 1):
        lines.append(f"{i}. {link(p.uid, p.name)}" + (" 👑" if p.uid == g.host else ""))
    lines.append(f"\nИгроков: {len(g.players)}. Начать может хозяин игры 👑")
    return "\n".join(lines)


def _lobby_kb(g):
    return _kb([[B("✅ Играть", callback_data=f"maf:{g.gid}:join"), B("🚪 Выйти", callback_data=f"maf:{g.gid}:leave")],
                [B("▶️ Начать", callback_data=f"maf:{g.gid}:start"),
                 B("🩸 Хоррор вкл/выкл", callback_data=f"maf:{g.gid}:horror")],
                [B("✖️ Отменить", callback_data=f"maf:{g.gid}:cancel")]])


RULES = ("🎭 <b>Мафия</b> · от 5 до 12 игроков. Ночью выбирай ход в личке. Днём обсуждай в чате. "
         "После голосования все видят голоса. Если два раунда подряд ты пропускаешь ход, голосование и обсуждение, то выбываешь из партии.\n\n"
         "При выбывании есть 45 секунд на последнее слово. Город побеждает без врагов, мафия побеждает при большинстве "
         "или паритете без одиночек. Одиночка побеждает один или вдвоём с мирным.\n\n" +
         "\n".join(f"{v[1]} <b>{v[0]}</b> · {v[3]}" for v in ROLES.values()) +
         "\n\n«мафия стата» · личные результаты.")


async def handle_mafia_text(update, context, low, text):
    if update.effective_chat.id not in ALLOWED or not low.startswith("мафия"):
        return False
    me = update.effective_user
    touch(me)
    chat = update.effective_chat.id
    arg = low[5:].strip()
    if arg in ("стата", "статистика"):
        _stats_init()
        r = db.execute("SELECT wins,losses,draws FROM mafia_stats WHERE chat=? AND uid=?", (chat, me.id)).fetchone()
        wins, losses, draws = tuple(r) if r else (0, 0, 0)
        await reply(update, f"🎭 {link(me.id, disp(me))} · {wins} побед / {losses} поражений / {draws} ничьих")
        return True
    if arg in ("правила", "роли", "помощь"):
        await reply(update, RULES)
        return True
    if arg in ("стоп", "отмена", "закончить"):
        g = GAMES.get(CHAT_GAME.get(chat))
        if not g:
            await reply(update, "Сейчас нет игры в мафию")
        elif me.id != g.host and not has_rank(me, "ban"):
            await reply(update, "Остановить может только хозяин игры или администрация")
        else:
            await _finish(context.bot, g, None, cancelled=True)
        return True
    if arg:
        return False
    if chat in CHAT_GAME:
        await reply(update, "Игра в этом чате уже идёт. Остановить: «мафия стоп»")
        return True
    g = Game(_next[0], chat, me.id, disp(me))
    _next[0] += 1
    if not await dm(context.bot, me.id, "✅ Ты создал(а) игру в мафию. Здесь будут приходить твои роль и ходы. "
                                        "Не блокируй бота!"):
        uname = (await context.bot.get_me()).username
        await reply(update, f"Сначала открой бота в личке и нажми Start: https://t.me/{uname}?start=mafia\n\n"
                            "Иначе я не смогу прислать роль. Затем напиши «мафия» ещё раз")
        return True
    GAMES[g.gid] = g
    CHAT_GAME[chat] = g.gid
    m = await update.effective_message.reply_text(_lobby_text(g), parse_mode=HTML, reply_markup=_lobby_kb(g))
    g.msg_id = m.message_id
    g.task = asyncio.create_task(_lobby_timeout(context.bot, g))
    return True


async def _lobby_timeout(bot, g):
    await asyncio.sleep(LOBBY_SEC)
    if g.phase == "lobby":
        await _finish(bot, g, None, cancelled=True, why="Время набора вышло")


async def _finish(bot, g, side, cancelled=False, why="Игра остановлена"):
    if not GAMES.pop(g.gid, None):
        return
    CHAT_GAME.pop(g.chat_id, None)
    cur = asyncio.current_task()
    if g.task and g.task is not cur and not g.task.done():
        g.task.cancel()
    g.phase = "over"
    if cancelled:
        try:
            await bot.send_message(g.chat_id, f"🎭 {why}.", parse_mode=HTML)
        except Exception:
            pass
        return
    reveal = "\n".join(f"{ROLES[p.role][1]} {link(p.uid, p.name)} · {ROLES[p.role][0]}" + ("" if p.alive else " ☠️")
                       for p in g.players.values())
    winners = set(g.winners(side))
    _stats_save(g, side, winners)
    names = ", ".join(link(u, g.players[u].name) for u in winners) or "нет победителей"
    result = {"town": "Город победил", "mafia": "Мафия победила", "solo": "Одиночка победил", "draw": "Ничья"}[side]
    await _card((bot, g.chat_id), lambda: end_card(side), key=f"maf201_end_{side}",
                      caption=f"🏁 <b>{result}</b>\nПобедители: {names}")
    await bot.send_message(g.chat_id, "<b>Роли</b>\n" + reveal, parse_mode=HTML)


# ---------------- лобби ----------------
async def on_mafia_btn(update, context):
    q = update.callback_query
    p = (q.data or "").split(":")
    if len(p) < 3 or not p[1].isdigit():
        return await q.answer()
    g = GAMES.get(int(p[1]))
    if not g:
        return await q.answer("Эта игра уже закончена", show_alert=True)
    u = q.from_user
    code = p[2]
    if code in ("join", "leave", "start", "horror", "cancel"):
        if q.message and q.message.chat_id != g.chat_id:
            return await q.answer()
        return await _lobby_action(q, context, g, code, u)
    if len(p) != 5 or p[4] != str(g.day) or not q.message or q.message.chat_id != u.id:
        return await q.answer("Эта кнопка устарела.")
    return await _game_action(q, context, g, code, p[3], u)


async def _lobby_action(q, context, g, code, u):
    if g.phase != "lobby":
        return await q.answer("Игра уже идёт", show_alert=True)
    touch(u)
    if code == "join":
        if u.id in g.players:
            return await q.answer("Ты уже в игре")
        if len(g.players) >= MAX_PLAYERS:
            return await q.answer("Мест нет", show_alert=True)
        if not await dm(context.bot, u.id, "✅ Ты в игре «Мафия». Роль придёт сюда."):
            return await q.answer("Сначала открой бота в личке и нажми Start, потом снова «Играть»", show_alert=True)
        if not g.add(u.id, disp(u)):
            return await q.answer("Набор уже завершён.")
        await q.answer("Ты в игре!")
    elif code == "leave":
        if not g.remove(u.id):
            return await q.answer("Чтобы выйти, сначала отмени свою игру." if u.id == g.host else "Тебя нет в игре")
        await q.answer("Вышел")
    elif code in ("horror", "cancel", "start") and u.id != g.host and not has_rank(u, "ban"):
        return await q.answer("Это может только хозяин игры", show_alert=True)
    elif code == "horror":
        g.horror = not g.horror
        await q.answer("Хоррор " + ("включён" if g.horror else "выключен"))
    elif code == "cancel":
        await q.answer()
        return await _finish(context.bot, g, None, cancelled=True, why="Игра отменена")
    elif code == "start":
        if len(g.players) < MIN_PLAYERS:
            return await q.answer(f"Нужно минимум {MIN_PLAYERS} игроков", show_alert=True)
        await q.answer("Поехали!")
        if g.task and not g.task.done():
            g.task.cancel()
        g.start({uid for uid in g.players if is_vip(uid)})
        g.started_at = time.time()
        try:
            await q.edit_message_text(f"🎭 <b>МАФИЯ</b> · игра началась! Игроков: {len(g.players)}. Роли разосланы в личку.",
                                      parse_mode=HTML)
        except Exception:
            log.warning("Не удалось обновить карточку лобби")
            pass
        g.task = asyncio.create_task(_run(context.bot, g))
        return
    try:
        await q.edit_message_text(_lobby_text(g), parse_mode=HTML, reply_markup=_lobby_kb(g))
    except BadRequest:
        pass


# ---------------- ход игры ----------------
def _targets_kb(g, code, ids, extra=None):
    rows, row = [], []
    for uid in ids:
        row.append(B(_short(g.players[uid].name), callback_data=f"maf:{g.gid}:{code}:{uid}:{g.day}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return rows + (extra or [])


_speeches = {}


def _stats_init():
    db.execute("CREATE TABLE IF NOT EXISTS mafia_stats(chat INTEGER, uid INTEGER, wins INTEGER DEFAULT 0, "
               "losses INTEGER DEFAULT 0, draws INTEGER DEFAULT 0, PRIMARY KEY(chat,uid))")


def _stats_save(g, side, winners):
    with db:
        _stats_init()
        for uid, p in g.players.items():
            won = uid in winners
            draw = side == "draw" and not p.afk
            db.execute("INSERT INTO mafia_stats VALUES(?,?,?,?,?) ON CONFLICT(chat,uid) DO UPDATE SET "
                       "wins=wins+excluded.wins,losses=losses+excluded.losses,draws=draws+excluded.draws",
                       (g.chat_id, uid, int(won), int(not won and not draw), int(draw)))


async def _aftermath(bot, g, dead):
    for key, until in list(_speeches.items()):
        if until <= time.monotonic():
            del _speeches[key]
    for uid in g.promoted:
        if g.players[uid].alive:
            await dm(bot, uid, "🎖 Комиссар выбыл. Теперь его обязанности у тебя.")
    g.promoted.clear()
    for uid in dead:
        _speeches[(g.chat_id, uid)] = time.monotonic() + 45
        await dm(bot, uid, "Последнее слово · 45 секунд. Напиши прямо в игровом чате «последнее слово» "
                           "и после пробела свой текст до 240 символов.")


async def last_word(update, text):
    key = update.effective_chat.id, update.effective_user.id
    until = _speeches.get(key, 0)
    if time.monotonic() >= until:
        _speeches.pop(key, None)
        return await reply(update, "Последнее слово доступно 45 секунд после выбывания.")
    body = text[len("последнее слово"):].strip()
    if not 1 <= len(body) <= 240:
        return await reply(update, "Добавь после команды от 1 до 240 символов.")
    del _speeches[key]
    await reply(update, f"🕯 <b>Последнее слово</b> · {link(key[1], disp(update.effective_user))}\n{esc(body)}")


def mark_active(chat, uid):
    g = GAMES.get(CHAT_GAME.get(chat))
    if g and g.phase == "day" and uid in g.alive_ids():
        g.active.add(uid)


def _night_button(g, label, action):
    return B(label, callback_data=f"maf:{g.gid}:{action}:0:{g.day}")


async def _send_night(bot, g):
    for uid in g.night_actors():
        p = g.players[uid]
        rows = []
        text = f"<b>{p.title}</b> · {ROLES[p.role][3]}"
        if p.role == "comm":
            rows = [[_night_button(g, "Проверить", "checkmenu"), _night_button(g, "Выстрелить", "shotmenu")]]
        elif p.role == "witch":
            if not p.heal_used:
                rows.append([_night_button(g, "Спасти жертву мафии", "ws")])
            if not p.poison_used:
                text += "\nНажми имя, чтобы применить яд."
                rows += _targets_kb(g, "wp", g.targets_for(p))
        else:
            code = next(iter(g.codes(p)))
            if code == "k":
                text = "<b>Мафия</b> · Выбери цель на эту ночь."
            rows = _targets_kb(g, code, g.targets_for(p))
        rows.append([_night_button(g, "Пропустить ход", "wn")])
        await dm(bot, uid, text, _kb(rows))


async def _game_action(q, context, g, code, arg, u):
    p = g.players.get(u.id)
    if not p or not arg.isdecimal():
        return await q.answer("Действие недоступно.")
    tgt = int(arg)
    if code == "h":
        if u.id not in g.hunter_pending or u.id in g.hunter_choice or tgt not in g.alive_ids():
            return await q.answer("Ход уже закрыт.")
        g.hunter_choice[u.id] = tgt
        g.hunter_ev.set()
        label = "Последний ход принят"
    elif not p.alive:
        return await q.answer("Ты уже выбыл.")
    elif code in ("checkmenu", "shotmenu"):
        if p.role != "comm" or g.phase != "night" or p.uid in g.actions:
            return await q.answer("Ход недоступен.")
        action = "c" if code == "checkmenu" else "shot"
        rows = _targets_kb(g, action, g.targets_for(p))
        rows.append([_night_button(g, "Пропустить", "wn")])
        await q.answer()
        await q.edit_message_text("Кого проверить?" if action == "c" else "Выбери цель для выстрела.",
                                  reply_markup=_kb(rows))
        return
    elif code in ("v", "vs"):
        if not g.set_vote(p.uid, tgt if code == "v" else 0):
            return await q.answer("Голосование закрыто или голос учтён.")
        if len(g.votes) == len(g.alive_ids()):
            g.vote_ev.set()
        label = "Голос учтён" if tgt else "Ты воздержался"
    else:
        if not g.set_action(p.uid, code, tgt):
            return await q.answer("Ход недоступен или уже принят.", show_alert=True)
        if all(a in g.actions for a in g.night_actors()):
            g.night_ev.set()
        label = {"wn": "Ход пропущен", "ws": "Выбрано спасение", "shot": "Выстрел принят",
                 "c": "Проверка принята"}.get(code, "Выбор принят")
    if tgt:
        label += " · " + g.players[tgt].name
    await q.answer("Принято")
    try:
        await q.edit_message_text(label)
    except BadRequest:
        pass
    if code == "k":
        for mate in g.mafia_team():
            if mate.uid != u.id:
                await dm(context.bot, mate.uid, f"Цель {esc(p.name)} · <b>{esc(g.players[tgt].name)}</b>.")


async def _hunters(bot, g, hunters):
    """Мёртвые охотники стреляют. hunters: uid мёртвых охотников."""
    out = []
    for h in hunters:
        if not g.alive_ids():
            break
        g.hunter_pending, g.hunter_choice = [h], {}
        g.hunter_ev = asyncio.Event()
        await dm(bot, h, "🏹 <b>Тебя убили!</b> Успей выстрелить напоследок:",
                 _kb(_targets_kb(g, "h", [u for u in g.alive_ids() if u != h])))
        try:
            await asyncio.wait_for(g.hunter_ev.wait(), HUNTER_SEC)
        except asyncio.TimeoutError:
            pass
        t = g.hunter_choice.get(h)
        g.hunter_pending = []
        if t and g.phase == "dawn":
            target = g.players[t]
            if t in g.saved or (target.role == "immortal" and not target.spared):
                if t not in g.saved:
                    target.spared = True
                await dm(bot, h, "Цель защищена до конца ночи.")
                continue
        if t and g.kill(t):
            out.append(t)
            await bot.send_message(g.chat_id, KILL_TEXT["hunter"].format(n=_name(g, t), r=ROLES[g.players[t].role][0]),
                                   parse_mode=HTML)
            if g.players[t].role == "hunter":
                out += await _hunters(bot, g, [t])
    return out


async def _run(bot, g):
    try:
        for p in g.players.values():
            team = ""
            if p.team == "mafia":
                mates = [x for x in g.players.values() if x.team == "mafia" and x.uid != p.uid]
                team = "\nТвоя команда: " + (", ".join(esc(x.name) + f" ({ROLES[x.role][0]})" for x in mates) or "ты один(а)")
            await dm(bot, p.uid, f"🎭 Игра началась!\n\nТвоя роль · <b>{ROLES[p.role][1]} {ROLES[p.role][0]}</b>.{team}\n{ROLES[p.role][3]}",
                     photo=(lambda r=p.role: role_card(r)), pkey=f"maf201_role_{p.role}")
        from services.xp import quest_hit
        for p in g.players.values():
            await quest_hit(bot, p.uid, "mafia", g.chat_id)
        await bot.send_message(g.chat_id, "🎭 Роли разосланы в личку. Первая ночь…", parse_mode=HTML)
        while True:
            # ---------- ночь ----------
            g.phase, g.actions, g.night_ev = "night", {}, asyncio.Event()
            await _card((bot, g.chat_id), lambda: phase_card("night", g.day), key=f"maf201_night_{g.day}", caption=
                              f"🌙 <b>Ночь {g.day}.</b> Город засыпает. Действуй в личке с ботом ({NIGHT_SEC} сек).")
            await _send_night(bot, g)
            if not g.night_actors():
                g.night_ev.set()
            try:
                await asyncio.wait_for(g.night_ev.wait(), NIGHT_SEC)
            except asyncio.TimeoutError:
                pass
            res = g.resolve_night()
            for uid, txt in res["checks"].items():
                await dm(bot, uid, esc(txt))
            lines = ["🌅 <b>Наступило утро.</b>"]
            dead = []
            for uid, cause in res["deaths"]:
                lines.append(KILL_TEXT[cause].format(n=_name(g, uid), r=ROLES[g.players[uid].role][0]))
                dead.append(uid)
            if not res["deaths"]:
                lines.append("Эта ночь прошла спокойно, никто не погиб.")
            if "saved" in res["notes"]:
                lines.append("💉 Кого-то спасли от гибели!")
            hunters = [u for u in dead if g.players[u].role == "hunter"]
            await _card((bot, g.chat_id), lambda: phase_card("day", g.day), "\n".join(lines), key=f"maf201_day_{g.day}")
            if hunters:
                dead += await _hunters(bot, g, hunters)
            await _aftermath(bot, g, dead)
            side = g.winner()
            if side:
                return await _finish(bot, g, side)
            # ---------- день ----------
            g.phase = "day"
            alive = ", ".join(_name(g, u) for u in g.alive_ids())
            await bot.send_message(g.chat_id, f"☀️ <b>День {g.day}.</b> Обсуждайте ({DISC_SEC} сек). Живы ({len(g.alive_ids())}): {alive}",
                                   parse_mode=HTML)
            await asyncio.sleep(DISC_SEC)
            # ---------- голосование ----------
            g.phase, g.votes, g.vote_ev = "vote", {}, asyncio.Event()
            await bot.send_message(g.chat_id, f"🗳 <b>Голосование.</b> Итоги с именами появятся в чате. Кнопки в личке ({VOTE_SEC} сек).", parse_mode=HTML)
            for uid in g.alive_ids():
                rows = _targets_kb(g, "v", [u for u in g.alive_ids() if u != uid], [[B("⏭ Воздержаться", callback_data=f"maf:{g.gid}:vs:0:{g.day}")]])
                await dm(bot, uid, "🗳 <b>Кого исключить? После раунда твой голос увидят другие.</b>", _kb(rows))
            try:
                await asyncio.wait_for(g.vote_ev.wait(), VOTE_SEC)
            except asyncio.TimeoutError:
                pass
            lines = ["🗳 <b>Голоса города</b>"]
            for uid in g.alive_ids():
                v = g.votes.get(uid)
                choice = _name(g, v) if v else ("воздержался" if v == 0 else "нет голоса")
                lines.append(f"{_name(g, uid)} → {choice}")
            lynched = g.resolve_vote()
            dead = []
            if lynched:
                lines.append(KILL_TEXT["lynch"].format(n=_name(g, lynched), r=g.players[lynched].title))
                dead.append(lynched)
            else:
                lines.append("Нет единственного лидера. Город никого не исключил.")
            await bot.send_message(g.chat_id, "\n".join(lines), parse_mode=HTML)
            if lynched and g.players[lynched].role == "hunter":
                dead += await _hunters(bot, g, [lynched])
            idle = g.remove_idle()
            if idle:
                await bot.send_message(g.chat_id, "Два пропущенных раунда. Из партии выбывают: " +
                                       ", ".join(_name(g, u) for u in idle), parse_mode=HTML)
            await _aftermath(bot, g, dead)
            side = g.winner()
            if side:
                return await _finish(bot, g, side)
            g.day += 1
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("mafia run")
        try:
            await bot.send_message(g.chat_id, "🎭 В игре произошла ошибка, она остановлена.")
        except Exception:
            pass
        GAMES.pop(g.gid, None)
        CHAT_GAME.pop(g.chat_id, None)
