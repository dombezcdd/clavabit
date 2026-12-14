# -*- coding: utf-8 -*-
"""Мини-игры в чате: монетка, слоты, кости и игры со словами и числами."""

import asyncio
import random
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config import HTML
from core.antispam import cooldown
from core.helpers import group_only, reply
from core.logger import log
from core.ranks import rank_of
from core.utils import disp, esc, link
from database.db import db
from services.clans import PTS_WIN, war_add
from handlers.duel import played, send_challenge


@group_only
async def cmd_coin(update, context):
    uid = update.effective_user.id
    if not cooldown(("coin", uid), 5):
        return
    await reply(update, "💵 Выпал: <b>" + random.choice(["Орёл", "Решка"]) + "</b>")
    await played(context.bot, uid)


@group_only
async def cmd_slots(update, context):
    uid = update.effective_user.id
    if not cooldown(("slots", uid), 20):
        return await reply(update, "Подожди немного перед следующей попыткой ⏳")
    msg = await context.bot.send_dice(update.effective_chat.id, emoji="🎰")
    await asyncio.sleep(3)
    v = msg.dice.value
    if v == 64:
        pts, text = 10, "🎉 ДЖЕКПОТ! +10 игровых очков"
    elif v in (1, 22, 43):
        pts, text = 3, "👏 Три в ряд! +3 игровых очка"
    else:
        pts, text = 0, "Не повезло, попробуй ещё 🍀"
    if pts:
        db.execute("UPDATE users SET game_pts=game_pts+? WHERE user_id=?", (pts, uid))
        db.commit()
    await reply(update, text)
    await played(context.bot, uid)


@group_only
async def cmd_dice(update, context):
    await send_challenge(update, context, "dice")


# ============================ МИНИ-ИГРЫ ============================
GAMES = {}                       # chat_id -> состояние текущей игры (одна игра на чат)


GAME_LAST = {}                   # chat_id -> когда запускали последний раз


GAME_EARNED = {}                 # (день, user_id) -> сколько монет уже получено с игр


GAME_CAP, GAME_COOLDOWN, GAME_SEC = 200, 45, 180


GAME_WORDS = ["компьютер", "телефон", "собака", "школа", "машина", "дорога", "солнце", "ракета", "планета",
              "картина", "музыка", "шоколад", "зеркало", "подарок", "каникулы", "пирожное", "велосипед",
              "магазин", "фонарик", "бабочка", "дракон", "корабль", "радуга", "виноград", "арбуз",
              "подушка", "телевизор", "гитара", "программа", "сообщение", "чемпион", "приключение"]


GAME_START = {"угадай число": "number", "анаграмма": "scramble", "кто быстрее": "speed", "виселица": "hang",
              "быстрый счёт": "math", "быстрый счет": "math", "угадай эмодзи": "emoji", "правда или ложь": "tf",
              "слова": "wordle", "вордли": "wordle", "угадай слово": "wordle"}


GAME_LIST_WORDS = {"мини игры", "мини-игры", "миниигры"}


GAME_STOP_WORDS = {"стоп игра", "остановить игру"}


HANG_MAX = 7


TF_FACTS = [("Солнце — это звезда", True), ("Молния никогда не бьёт в одно место дважды", False),
            ("У осьминога три сердца", True), ("Великая Китайская стена видна из космоса невооружённым глазом", False),
            ("Мёд может храниться тысячи лет", True), ("Летучие мыши слепые", False),
            ("Вода кипит при 100°C на уровне моря", True), ("Человек использует только 10% мозга", False),
            ("Банан — это ягода", True), ("Сахара — самая большая пустыня мира", False),
            ("Венера горячее Меркурия", True), ("Страусы прячут голову в песок", False)]
EMOJI_WORDS = {"🐱": "кот", "🐶": "собака", "☀️": "солнце", "🚀": "ракета", "🌈": "радуга", "🍉": "арбуз",
               "🎸": "гитара", "🐉": "дракон", "🍫": "шоколад", "🎁": "подарок", "🚲": "велосипед", "⚽": "мяч",
               "📱": "телефон", "🦋": "бабочка", "🍇": "виноград", "🚢": "корабль", "🌙": "луна", "🏠": "дом",
               "🐟": "рыба", "🎂": "торт", "🍎": "яблоко", "🐘": "слон", "✈️": "самолёт", "🎹": "пианино"}


def hang_mask(g):
    return " ".join(c if c in g["opened"] else "_" for c in g["word"])


RU = "абвгдежзийклмнопрстуфхцчшщъыьэюя"
GALLOWS = ["😀", "😐", "😕", "😟", "😨", "😰", "😱", "💀"]


def hang_text(g, final=None):
    mistakes = len(g["wrong"])
    used = " ".join(sorted(g["opened"] | g["wrong"])) or "пока нет"
    head = f"🪢 <b>Виселица</b> {GALLOWS[min(mistakes, HANG_MAX)]}  ошибок: {mistakes}/{HANG_MAX}"
    body = f"\n\n<code>{hang_mask(g)}</code>\n\n🔤 Использованные: {used}"
    if final:
        return head + body + "\n\n" + final
    return head + body + "\n\nНажимай буквы кнопками или пиши букву / слово целиком"


def hang_kb(g):
    used = g["opened"] | g["wrong"]
    row, rows = [], []
    for ch in RU:
        mark = "✖" if ch in g["wrong"] else ("✔" if ch in g["opened"] else ch.upper())
        row.append(InlineKeyboardButton(mark, callback_data=f"hg:{ch}"))
        if len(row) == 8:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return InlineKeyboardMarkup(rows)


async def hang_edit(bot, chat_id, g, final=None):
    mid = g.get("msg")
    kb = None if final else hang_kb(g)
    try:
        if mid:
            await bot.edit_message_text(hang_text(g, final), chat_id=chat_id, message_id=mid, parse_mode=HTML, reply_markup=kb)
            return
    except Exception as ex:
        if "not modified" in str(ex).lower():
            return
        log.warning("hang edit: %r", ex)
    m = await bot.send_message(chat_id, hang_text(g, final), parse_mode=HTML, reply_markup=kb)
    g["msg"] = m.message_id


async def hang_finish(bot, chat_id, g, uid=None, name=None, lost=False):
    GAMES.pop(chat_id, None)
    if lost:
        await hang_edit(bot, chat_id, g, f"💀 Виселица победила. Слово было: <b>{g['word']}</b>")
        await game_end(bot, g)
        return
    db.execute("INSERT INTO game_wins(user_id,wins) VALUES(?,1) ON CONFLICT(user_id) DO UPDATE SET wins=wins+1", (uid,))
    db.commit()
    war_add(uid, PTS_WIN)
    w = db.execute("SELECT wins FROM game_wins WHERE user_id=?", (uid,)).fetchone()["wins"]
    g["opened"] |= set(g["word"])
    await hang_edit(bot, chat_id, g, f"🏆 {link(uid, name)} побеждает! Слово «{g['word']}». Побед в играх: {w}")
    g.setdefault("players", set()).add(uid)
    await game_end(bot, g)


async def hang_guess(bot, chat_id, g, uid, name, guess):
    """Молча применяет букву или слово: сообщение игры правится, новых сообщений нет."""
    g.setdefault("players", set()).add(uid)
    if guess == g["word"]:
        return await hang_finish(bot, chat_id, g, uid, name)
    if len(guess) != 1 or not guess.isalpha() or guess in g["opened"] or guess in g["wrong"]:
        return
    if guess in g["word"]:
        g["opened"].add(guess)
        if all(c in g["opened"] for c in g["word"]):
            return await hang_finish(bot, chat_id, g, uid, name)
    else:
        g["wrong"].add(guess)
        if len(g["wrong"]) >= HANG_MAX:
            return await hang_finish(bot, chat_id, g, lost=True)
    await hang_edit(bot, chat_id, g)


async def on_hang_btn(update, context):
    q = update.callback_query
    chat_id = q.message.chat_id
    g = GAMES.get(chat_id)
    if not g or g["kind"] != "hang" or time.time() > g["until"]:
        return await q.answer("Игра уже закончилась", show_alert=True)
    ch = (q.data or "").split(":")[-1]
    if ch in g["opened"] or ch in g["wrong"]:
        return await q.answer("Эта буква уже была")
    await q.answer()
    await hang_guess(context.bot, chat_id, g, q.from_user.id, disp(q.from_user), ch)


async def _announce(bot, chat_id, text):
    g = GAMES.get(chat_id)
    if g and g["kind"] == "hang":
        m = await bot.send_message(chat_id, hang_text(g), parse_mode=HTML, reply_markup=hang_kb(g))
        g["msg"] = m.message_id
    elif g and g["kind"] == "wordle":
        await _wordle_show(bot, chat_id, g, caption=text)
    else:
        await bot.send_message(chat_id, text, parse_mode=HTML)


WORDLE_PER_USER = 3


def _wordle_caption(g):
    from services.wordle import MAX_ROWS
    return (f"🟩 <b>Слова</b> · попыток осталось: {MAX_ROWS - len(g['rows'])}\n"
            "Пиши <code>слово крыша</code> или отвечай на картинку словом.")


async def _wordle_show(bot, chat_id, g, final=None, caption=None):
    """Картинка поля: правим сообщение игры, а если не вышло, шлём новое."""
    from services.wordle import board_image
    buf = await asyncio.to_thread(board_image, g["rows"], final, g["word"] if final else None)
    cap = caption or _wordle_caption(g)
    mid = g.get("msg")
    if mid:
        try:
            from telegram import InputMediaPhoto
            await bot.edit_message_media(chat_id=chat_id, message_id=mid,
                                         media=InputMediaPhoto(buf, caption=cap, parse_mode=HTML))
            return
        except Exception as ex:
            if "not modified" in str(ex).lower():
                return
            log.warning("wordle edit: %r", ex)
            buf.seek(0)
    m = await bot.send_photo(chat_id, buf, caption=cap, parse_mode=HTML)
    g["msg"] = m.message_id


async def wordle_guess(update, context, g, me, guess):
    from services.wordle import MAX_ROWS, evaluate
    chat_id = update.effective_chat.id
    uid, name = me.id, disp(me)
    if any(r[0] == guess for r in g["rows"]):
        return await reply(update, "Это слово уже пробовали 🙂")
    if g["tries"].get(uid, 0) >= WORDLE_PER_USER and not _is_owner_id(uid):
        return await reply(update, f"У тебя уже {WORDLE_PER_USER} попытки, пусть попробуют другие 🙂")
    g["tries"][uid] = g["tries"].get(uid, 0) + 1
    g.setdefault("players", set()).add(uid)
    g["rows"].append((guess, evaluate(guess, g["word"]), uid, name))
    if guess == g["word"]:
        GAMES.pop(chat_id, None)
        await _wordle_show(context.bot, chat_id, g, "win", "🏆 Слово угадано!")
        await game_win(update, uid, name, f"Слово «{g['word']}», попыток: {len(g['rows'])}. ", context.bot, g)
        return
    if len(g["rows"]) >= MAX_ROWS:
        GAMES.pop(chat_id, None)
        await _wordle_show(context.bot, chat_id, g, "lose", "💀 Попытки закончились.")
        await game_end(context.bot, g)
        return
    await _wordle_show(context.bot, chat_id, g)


async def game_end(bot, g):
    for u in set(g.get("players", set())):
        try:
            await played(bot, u)
        except Exception:
            log.exception("game played")


async def game_win(update, uid, name, extra="", bot=None, g=None):
    db.execute("INSERT INTO game_wins(user_id,wins) VALUES(?,1) ON CONFLICT(user_id) DO UPDATE SET wins=wins+1", (uid,))
    db.commit()
    war_add(uid, PTS_WIN)
    w = db.execute("SELECT wins FROM game_wins WHERE user_id=?", (uid,)).fetchone()["wins"]
    await reply(update, f"🏆 {link(uid, name)} побеждает! {extra}Побед в играх: {w}")
    if bot is not None and g is not None:
        g.setdefault("players", set()).add(uid)
        await game_end(bot, g)


def _day_runs(uid, day):
    from database.db import db
    db.execute("CREATE TABLE IF NOT EXISTS game_runs(user_id INTEGER, day TEXT, n INTEGER, PRIMARY KEY(user_id, day))")
    r = db.execute("SELECT n FROM game_runs WHERE user_id=? AND day=?", (uid, day)).fetchone()
    return r["n"] if r else 0


def _day_runs_add(uid, day):
    from database.db import db
    db.execute("CREATE TABLE IF NOT EXISTS game_runs(user_id INTEGER, day TEXT, n INTEGER, PRIMARY KEY(user_id, day))")
    db.execute("INSERT INTO game_runs(user_id,day,n) VALUES(?,?,1) "
               "ON CONFLICT(user_id,day) DO UPDATE SET n=n+1", (uid, day))
    db.execute("DELETE FROM game_runs WHERE day<>?", (day,))
    db.commit()


def game_day_limit():
    from database.state import state_get
    try:
        return max(0, int(state_get("game_day_limit") or 5))
    except ValueError:
        return 5


def _is_owner_id(uid):
    from handlers.nickpromo import is_owner_id
    return is_owner_id(uid)


def game_launch(chat_id, uid, kind):
    """Запускает игру. -> (ok, текст)"""
    from core.utils import today
    lim = game_day_limit()
    day = today()
    if lim and not _is_owner_id(uid) and _day_runs(uid, day) >= lim:
        return False, f"Лимит игр на сегодня: {lim} запусков на человека. Приходи завтра 🙂"
    g = GAMES.get(chat_id)
    if g and time.time() > g["until"]:
        GAMES.pop(chat_id, None)
        g = None
    if g:
        return False, "Сейчас уже идёт игра, дождись конца или «стоп игра»."
    wait = GAME_COOLDOWN - (time.time() - GAME_LAST.get(chat_id, 0))
    if wait > 0:
        return False, f"Игры можно запускать раз в {GAME_COOLDOWN} сек. Подожди ещё {int(wait) + 1} сек."
    GAME_LAST[chat_id] = time.time()
    _day_runs_add(uid, day)
    if kind in ("croc", "bunker"):
        # Фазы и завершение этих игр контролирует handlers.party.
        GAMES[chat_id] = {"kind":kind, "starter":uid, "until":float("inf")}
        return True, ""
    g = {"kind": kind, "starter": uid, "until": time.time() + GAME_SEC}
    if kind == "number":
        g["n"] = random.randint(1, 100)
        text = (f"🔢 Я загадал число от 1 до 100. Пишите числа, подскажу «больше» или «меньше». "
                f"Время {GAME_SEC // 60} мин.")
    elif kind == "scramble":
        w = random.choice(GAME_WORDS)
        letters = list(w)
        for _ in range(10):
            random.shuffle(letters)
            if "".join(letters) != w:
                break
        g["word"] = w
        text = f"🔤 Анаграмма: <b>{' '.join(letters).upper()}</b>\nКто первым напишет слово? Время {GAME_SEC // 60} мин."
    elif kind == "speed":
        w = random.choice(GAME_WORDS)
        g["word"] = w
        g["until"] = time.time() + 60
        text = f"⚡️ Кто быстрее! Первый, кто напишет слово <b>{w}</b>, побеждает."
    elif kind == "math":
        a, b, c = random.randint(12, 60), random.randint(3, 19), random.randint(2, 9)
        op = random.choice(["+", "-"])
        g["n"] = a * c + b if op == "+" else a * c - b
        g["until"] = time.time() + 90
        text = f"🧮 Быстрый счёт! Кто первым напишет ответ: <b>{a} × {c} {op} {b}</b> = ?"
    elif kind == "tf":
        fact, val = random.choice(TF_FACTS)
        g["word"] = "правда" if val else "ложь"
        g["until"] = time.time() + 60
        text = f"🧠 Правда или ложь?\n<b>{fact}</b>\nКто первым напишет «правда» или «ложь» верно, тот и выигрывает."
    elif kind == "wordle":
        from content.words5 import WORDS
        g["word"] = random.choice(WORDS)
        g["rows"] = []
        g["tries"] = {}
        g["until"] = time.time() + 900
        text = ("🟩 <b>Слова</b>: всем чатом угадываем слово из 5 букв. Попыток 8 на всех, у каждого до 3.\n"
                "Пиши <code>слово крыша</code> или отвечай на картинку словом.\n"
                "🟩 буква на месте · 🟨 есть в слове, но не здесь · ⬛ такой буквы нет. Время 15 минут.")
    elif kind == "emoji":
        e, w = random.choice(list(EMOJI_WORDS.items()))
        g["word"] = w
        g["until"] = time.time() + 90
        text = f"🎭 Угадай эмодзи: {e}\nКто первым напишет слово, что это?"
    else:
        g["word"] = random.choice(GAME_WORDS)
        g["opened"] = set()
        g["wrong"] = set()
        text = (f"🪢 Виселица! Слово из {len(g['word'])} букв:\n<code>{hang_mask(g)}</code>\n"
                f"Пишите по одной букве или слово целиком. Ошибок можно {HANG_MAX}.")
    GAMES[chat_id] = g
    return True, text


def games_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🐊 Крокодил", callback_data="party:start:croc"),
         InlineKeyboardButton("🚪 Бункер", callback_data="party:start:bunker")],
        [InlineKeyboardButton("🔢 Угадай число", callback_data="game:number"),
         InlineKeyboardButton("🔤 Анаграмма", callback_data="game:scramble")],
        [InlineKeyboardButton("⚡️ Кто быстрее", callback_data="game:speed"),
         InlineKeyboardButton("🪢 Виселица", callback_data="game:hang")],
        [InlineKeyboardButton("🧮 Быстрый счёт", callback_data="game:math"),
         InlineKeyboardButton("🎭 Угадай эмодзи", callback_data="game:emoji")],
        [InlineKeyboardButton("🧠 Правда или ложь", callback_data="game:tf"),
         InlineKeyboardButton("🟩 Слова", callback_data="game:wordle")]])


async def on_game_btn(update, context):
    q = update.callback_query
    p = (q.data or "").split(":")
    if len(p) != 2 or p[1] not in GAME_START.values():
        return await q.answer()
    ok, text = game_launch(q.message.chat_id, q.from_user.id, p[1])
    if not ok:
        return await q.answer(text, show_alert=True)
    await q.answer()
    await _announce(context.bot, q.message.chat_id, text)


async def games_text(update, context, clean, text):
    chat_id = update.effective_chat.id
    me = update.effective_user
    g = GAMES.get(chat_id)
    if g and time.time() > g["until"]:
        GAMES.pop(chat_id, None)
        await game_end(context.bot, g)
        g = None
        await reply(update, "⌛ Время игры вышло, никто не справился.")
    if clean.startswith("лимит игр"):
        from handlers.nickpromo import is_owner_id
        if not is_owner_id(me.id):
            return True
        arg = clean.split()[-1]
        if arg.isdigit():
            from database.state import state_set
            state_set("game_day_limit", arg)
        lim = game_day_limit()
        await reply(update, f"🎮 Лимит запусков мини-игр: {lim if lim else 'без лимита'} на человека в сутки. «лимит игр N» (0 = без лимита)")
        return True
    if clean in GAME_LIST_WORDS:
        await reply(update, "🎮 <b>Мини-игры</b> для всех участников\n"
                            "Нажми кнопку или напиши: «крокодил», «бункер», «угадай число», «анаграмма», «кто быстрее», «виселица», «быстрый счёт», «угадай эмодзи», «слова».\n"
                            "Остановить: «стоп игра». Рейтинг побед: «топ игр»",
                    reply_markup=games_kb())
        return True
    if clean in ("топ игр", "рейтинг игр"):
        rows = db.execute("SELECT g.user_id, g.wins, u.name FROM game_wins g LEFT JOIN users u ON u.user_id=g.user_id "
                          "ORDER BY g.wins DESC LIMIT 10").fetchall()
        if not rows:
            await reply(update, "Пока никто не выигрывал. Начни: «мини игры» 🎮")
        else:
            await reply(update, "🏆 <b>Топ игроков</b>\n" + "\n".join(
                f"{i}. <b>{esc(r['name'] or str(r['user_id']))}</b>: {r['wins']}" for i, r in enumerate(rows, 1)))
        return True
    if clean in GAME_STOP_WORDS:
        if not g:
            return False
        if g["starter"] != me.id and rank_of(me) < 1:
            return False
        GAMES.pop(chat_id, None)
        await game_end(context.bot, g)
        await reply(update, "🛑 Игра остановлена.")
        return True
    if clean in GAME_START:
        ok, txt = game_launch(chat_id, me.id, GAME_START[clean])
        if ok:
            await _announce(context.bot, chat_id, txt)
        else:
            await reply(update, txt)
        return True
    if not g:
        return False
    kind = g["kind"]
    if kind == "number" and clean.isdigit() and len(clean) <= 4:
        v = int(clean)
        g.setdefault("players", set()).add(me.id)
        if v == g["n"]:
            GAMES.pop(chat_id, None)
            await game_win(update, me.id, disp(me), f"Число {v}! ", context.bot, g)
        else:
            await reply(update, "⬆️ Больше" if v < g["n"] else "⬇️ Меньше")
        return True
    if kind == "math" and clean.lstrip("-").isdigit() and len(clean) <= 6:
        g.setdefault("players", set()).add(me.id)
        if int(clean) == g["n"]:
            GAMES.pop(chat_id, None)
            await game_win(update, me.id, disp(me), f"Ответ {g['n']}. ", context.bot, g)
        return True
    if kind in ("scramble", "speed", "emoji", "tf") and clean == g["word"]:
        GAMES.pop(chat_id, None)
        await game_win(update, me.id, disp(me), f"Слово «{g['word']}». ", context.bot, g)
        return True
    if kind == "wordle":
        msg = update.effective_message
        cand = None
        if clean.startswith("слово ") and len(clean.split()) == 2:
            cand = clean.split()[1]
        elif (msg is not None and msg.reply_to_message is not None and g.get("msg")
              and msg.reply_to_message.message_id == g["msg"] and len(clean.split()) == 1):
            cand = clean
        if cand is None:
            return False
        from services.wordle import is_word, norm
        cand = norm(cand)
        if not is_word(cand):
            await reply(update, "Нужно слово из 5 букв, например «слово крыша»")
            return True
        await wordle_guess(update, context, g, me, cand)
        return True
    if kind == "hang":
        if clean == g["word"] or (len(clean) == 1 and clean.isalpha()):
            await hang_guess(context.bot, chat_id, g, me.id, disp(me), clean)
            return True
    return False
