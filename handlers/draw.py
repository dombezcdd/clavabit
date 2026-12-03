# -*- coding: utf-8 -*-
"""Рисовалка: один рисует в мини-приложении, остальные угадывают в чате. Всё про всё до 10 минут.
«рисовалка» в чате → кнопка получения слова в личке → холст (мини-приложение) → картинка уходит в чат → угадайка 5 минут."""

import io
import json
import logging
import random
import secrets
import time

from PIL import Image, ImageDraw
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo

from config import ALLOWED, DRAW_URL, HTML
from core.helpers import reply
from core.utils import disp, link, touch
from database.db import db
from services.economy import COIN, give_coins

log = logging.getLogger("draw")
GAMES = {}                  # chat_id -> игра
LAST = {}                   # chat_id -> время последнего запуска
COOLDOWN = 300
DRAW_SEC, GUESS_SEC, TAKE_SEC = 180, 300, 120
COLORS = ["#111111", "#e53935", "#fb8c00", "#fdd835", "#43a047", "#1e88e5", "#8e24aa", "#6d4c41", "#ffffff"]
SIZES = [3, 6, 12]
THEMES = {
    "животные": ["кот", "собака", "слон", "жираф", "пингвин", "черепаха", "заяц", "лиса", "медведь", "бабочка", "рыба", "лошадь"],
    "еда": ["пицца", "яблоко", "арбуз", "бургер", "мороженое", "торт", "банан", "яйцо", "сыр", "морковка", "пончик", "суши"],
    "предметы": ["телефон", "зонт", "часы", "очки", "ключ", "лампа", "стул", "чайник", "книга", "гитара", "рюкзак", "велосипед"],
    "природа": ["солнце", "радуга", "гора", "дерево", "цветок", "облако", "молния", "вулкан", "остров", "снеговик", "луна", "ёлка"],
    "транспорт": ["самолёт", "корабль", "ракета", "поезд", "автобус", "вертолёт", "машина", "трактор", "лодка", "самокат"],
    "профессии": ["врач", "повар", "пилот", "полицейский", "художник", "космонавт", "пожарный", "учитель", "музыкант"],
}


def _norm(t):
    return (t or "").lower().replace("ё", "е").strip()


def render(strokes, size=720):
    k = size / 320
    img = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(img)
    for c, w, pts in strokes:
        col = COLORS[c] if 0 <= c < len(COLORS) else "#111111"
        wd = max(2, int(SIZES[w if 0 <= w < len(SIZES) else 1] * k))
        xy = []
        for part in str(pts).split():
            try:
                x, y = part.split(",")
                xy.append((max(0, min(320, int(x))) * k, max(0, min(320, int(y))) * k))
            except ValueError:
                continue
        if len(xy) == 1:
            x, y = xy[0]
            d.ellipse((x - wd / 2, y - wd / 2, x + wd / 2, y + wd / 2), fill=col)
        elif len(xy) > 1:
            d.line(xy, fill=col, width=wd, joint="curve")
            for x, y in (xy[0], xy[-1]):
                d.ellipse((x - wd / 2, y - wd / 2, x + wd / 2, y + wd / 2), fill=col)
    bio = io.BytesIO()
    img.save(bio, "JPEG", quality=90)
    bio.seek(0)
    return bio


async def _end_job(ctx):
    chat_id, gid = ctx.job.data
    g = GAMES.get(chat_id)
    if not g or g["gid"] != gid:
        return
    if g["state"] == "guess":
        GAMES.pop(chat_id, None)
        await ctx.bot.send_message(chat_id, f"⌛ Время вышло, никто не угадал. Слово было: <b>{g['word']}</b>", parse_mode=HTML)
    elif time.time() >= g["until"] - 1:
        GAMES.pop(chat_id, None)
        await ctx.bot.send_message(chat_id, "⌛ Рисунок так и не пришёл, игра отменена.")


async def _hint_job(ctx):
    chat_id, gid = ctx.job.data
    g = GAMES.get(chat_id)
    if g and g["gid"] == gid and g["state"] == "guess":
        w = g["word"]
        await ctx.bot.send_message(chat_id, f"💡 Подсказка: {len(w)} букв, начинается на «{w[0].upper()}»")


def _later(context, fn, sec, chat_id, gid):
    if context.job_queue:
        context.job_queue.run_once(fn, sec, data=(chat_id, gid))


async def handle_draw_text(update, context, low, text):
    chat_id = update.effective_chat.id
    if chat_id not in ALLOWED:
        return False
    me = update.effective_user
    g = GAMES.get(chat_id)
    low = low.strip()
    if g and g["state"] == "guess" and time.time() > g["until"]:
        GAMES.pop(chat_id, None)
        g = None
    if low in ("стоп рисовалка", "стоп рисовалку"):
        if g:
            GAMES.pop(chat_id, None)
            await reply(update, f"🛑 Рисовалка остановлена. Слово было: <b>{g['word']}</b>")
            return True
        return False
    if low in ("рисовалка", "нарисуй", "рисуем", "игра рисовалка"):
        touch(me)
        if g:
            await reply(update, "🎨 Рисовалка уже идёт, дождись конца или «стоп рисовалка»")
            return True
        wait = COOLDOWN - (time.time() - LAST.get(chat_id, 0))
        if wait > 0:
            await reply(update, f"🎨 Следующую рисовалку можно через {int(wait) // 60 + 1} мин")
            return True
        LAST[chat_id] = time.time()
        theme = random.choice(list(THEMES))
        gid = secrets.token_hex(3)
        GAMES[chat_id] = {"gid": gid, "drawer": me.id, "dname": disp(me), "theme": theme, "word": random.choice(THEMES[theme]),
                          "state": "wait", "until": time.time() + TAKE_SEC}
        kb = InlineKeyboardMarkup([[B("🎨 Получить слово", url=f"https://t.me/{context.bot.username}?start=dr_{gid}")]])
        await reply(update, f"🎨 <b>Рисовалка!</b> Рисует {link(me.id, disp(me))}.\nТема: <b>{theme}</b>\n"
                            f"Нажми кнопку (бот пришлёт слово в личку), нарисуй за {DRAW_SEC // 60} мин, а остальные угадывают.",
                    reply_markup=kb)
        _later(context, _end_job, TAKE_SEC, chat_id, gid)
        return True
    if g and g["state"] == "guess" and me.id != g["drawer"]:
        if g["word"] in _norm(text).replace(",", " ").split() or _norm(text) == g["word"]:
            GAMES.pop(chat_id, None)
            touch(me)
            for uid, pts in ((me.id, 3), (g["drawer"], 2)):
                db.execute("UPDATE users SET game_pts=game_pts+? WHERE user_id=?", (pts, uid))
            db.commit()
            await reply(update, f"🎉 {link(me.id, disp(me))} угадал(а): <b>{g['word']}</b>! +3 игровых очка\n"
                                f"Художнику {link(g['drawer'], g['dname'])} тоже +2 очка 🖌")
            return True
    return False


async def draw_start(update, context, code):
    """/start dr_<gid> в личке: художник получает слово и кнопку холста."""
    gid = code[3:]
    me = update.effective_user
    msg = update.effective_message
    g = next((x for x in GAMES.values() if x["gid"] == gid), None)
    if not g or g["state"] != "wait":
        return await msg.reply_text("Эта рисовалка уже закончилась или слово уже выдано.")
    if g["drawer"] != me.id:
        return await msg.reply_text("Слово получает только тот, кто начал рисовалку 🙂")
    g["state"] = "draw"
    g["until"] = time.time() + DRAW_SEC + 30
    chat_id = next(k for k, v in GAMES.items() if v is g)
    from urllib.parse import quote
    url = f"{DRAW_URL}?g={gid}&w={quote(g['word'])}&t={DRAW_SEC}"
    kb = ReplyKeyboardMarkup([[KeyboardButton("🎨 Открыть холст", web_app=WebAppInfo(url=url))]], resize_keyboard=True, one_time_keyboard=True)
    await msg.reply_text(f"🎨 Твоё слово: <b>{g['word']}</b>\nТема: {g['theme']}. Нарисуй за {DRAW_SEC // 60} мин и нажми «Отправить». "
                         "Писать слово на рисунке нельзя!", parse_mode=HTML, reply_markup=kb)
    _later(context, _end_job, DRAW_SEC + 30, chat_id, gid)


async def on_webapp_data(update, context):
    msg = update.effective_message
    me = update.effective_user
    try:
        _d = json.loads(msg.web_app_data.data)
    except Exception:
        _d = None
    if isinstance(_d, dict) and _d.get("a") == "w":
        from handlers.crypto import on_wallet_data
        return await on_wallet_data(update, context, _d)
    try:
        data = json.loads(msg.web_app_data.data)
        gid = str(data["g"])
        strokes = [(int(s[0]), int(s[1]), str(s[2])) for s in data["s"][:400]]
    except Exception:
        return await msg.reply_text("Не удалось прочитать рисунок, попробуй ещё раз.")
    chat_id, g = next(((k, v) for k, v in GAMES.items() if v["gid"] == gid), (None, None))
    if not g or g["drawer"] != me.id or g["state"] != "draw":
        return await msg.reply_text("Эта игра уже закончилась.", reply_markup=ReplyKeyboardRemove())
    try:
        photo = render(strokes)
    except Exception:
        log.exception("draw render")
        return await msg.reply_text("Не получилось нарисовать картинку, попробуй ещё раз.")
    g["state"] = "guess"
    g["until"] = time.time() + GUESS_SEC
    await msg.reply_text("✅ Рисунок отправлен в чат. Следи, как угадывают 😉", reply_markup=ReplyKeyboardRemove())
    try:
        from handlers.menu import menu_kb
        await context.bot.send_message(me.id, "Меню 👇", reply_markup=menu_kb())
    except Exception:
        pass
    await context.bot.send_photo(chat_id, photo, caption=(
        f"🎨 <b>Что нарисовал(а) {link(g['drawer'], g['dname'])}?</b>\nТема: <b>{g['theme']}</b> · слово из {len(g['word'])} букв\n"
        f"Пишите ответ в чат. Время: {GUESS_SEC // 60} мин"), parse_mode=HTML)
    _later(context, _hint_job, GUESS_SEC // 2, chat_id, gid)
    _later(context, _end_job, GUESS_SEC, chat_id, gid)
