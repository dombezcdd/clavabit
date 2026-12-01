# -*- coding: utf-8 -*-
"""Карточки с котятами: «карточка» (раз в 30 минут) и «коллекция котят». Фото берётся с TheCatAPI в момент выпадения."""

import asyncio
import json
import random
import time
import urllib.request

from telegram import InputMediaPhoto

from config import ALLOWED, HTML
from core.helpers import reply
from core.utils import disp, esc, link, touch
from database.db import db

CD_SEC = 30 * 60
RARITY = [("Обычная", "⚪", 60), ("Редкая", "🔵", 25), ("Эпическая", "🟣", 10), ("Легендарная", "🟡", 4), ("Мифическая", "🔴", 1)]
NAMES = ["Мурзик", "Барсик", "Пушок", "Снежок", "Рыжик", "Тигра", "Симба", "Багира", "Кузя", "Персик", "Мишка", "Соня", "Ушастик",
         "Космос", "Оладушек", "Бублик", "Шерлок", "Маркиз", "Лаки", "Дымка", "Пират", "Зефир", "Масяня", "Тоша"]
FALLBACK = ["LSaDk6OjY", "ZocD-pQxd", "hBXicehMA", "bhs"]
API = "https://api.thecatapi.com/v1/images/search?mime_types=jpg,png"


def _init():
    db.execute("CREATE TABLE IF NOT EXISTS cat_cards(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, img_id TEXT, "
               "url TEXT, name TEXT, rarity INTEGER, created REAL)")


def _fetch():
    try:
        req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read().decode())[0]
        return d["id"], d["url"]
    except Exception:
        i = random.choice(FALLBACK)
        return i, f"https://cdn2.thecatapi.com/images/{i}.jpg"


def _roll():
    return random.choices(range(len(RARITY)), weights=[r[2] for r in RARITY])[0]


def _stats(uid):
    rows = db.execute("SELECT rarity, COUNT(*) c FROM cat_cards WHERE user_id=? GROUP BY rarity", (uid,)).fetchall()
    return {r["rarity"]: r["c"] for r in rows}


def _kb(uid):
    from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup
    return InlineKeyboardMarkup([[B("🃏 Ещё карточка", callback_data=f"cc:new:{uid}"),
                                  B("📚 Коллекция", callback_data=f"cc:col:{uid}")]])


async def _collection(bot, chat_id, me, reply_to=None):
    st = _stats(me.id)
    total = sum(st.values())
    if not total:
        return await bot.send_message(chat_id, "У тебя пока нет карточек. Напиши «карточка» 🐱", reply_markup=_kb(me.id))
    lines = [f"🐱 <b>Коллекция {link(me.id, disp(me))}</b>: {total} шт."]
    for i, (n, e, _) in enumerate(RARITY):
        lines.append(f"{e} {n}: {st.get(i, 0)}")
    best = db.execute("SELECT * FROM cat_cards WHERE user_id=? ORDER BY rarity DESC, id DESC LIMIT 6", (me.id,)).fetchall()
    try:
        media = [InputMediaPhoto(b["url"], caption="\n".join(lines) if k == 0 else None, parse_mode=HTML)
                 for k, b in enumerate(best)]
        await bot.send_media_group(chat_id, media, reply_to_message_id=reply_to)
        await bot.send_message(chat_id, "Ещё?", reply_markup=_kb(me.id))
    except Exception:
        await bot.send_message(chat_id, "\n".join(lines), parse_mode=HTML, reply_markup=_kb(me.id))


async def _new_card(bot, chat_id, me, reply_to=None):
    """-> секунд до следующей карточки, если ещё рано, иначе 0"""
    last = db.execute("SELECT MAX(created) m FROM cat_cards WHERE user_id=?", (me.id,)).fetchone()["m"] or 0
    left = int(last + CD_SEC - time.time())
    if left > 0:
        return left
    img_id, url = await asyncio.to_thread(_fetch)
    r = _roll()
    name = random.choice(NAMES)
    db.execute("INSERT INTO cat_cards(user_id,img_id,url,name,rarity,created) VALUES(?,?,?,?,?,?)",
               (me.id, img_id, url, name, r, time.time()))
    db.commit()
    n, e, _ = RARITY[r]
    total = db.execute("SELECT COUNT(*) c FROM cat_cards WHERE user_id=?", (me.id,)).fetchone()["c"]
    cap = (f"🃏 <b>Новая карточка!</b>\n🐱 Кот: <b>{esc(name)}</b>\n{e} Редкость: <b>{n}</b>\n"
           f"В коллекции: {total}")
    try:
        await bot.send_photo(chat_id, url, caption=cap, parse_mode=HTML, reply_markup=_kb(me.id),
                             reply_to_message_id=reply_to)
    except Exception:
        await bot.send_message(chat_id, cap, parse_mode=HTML, reply_markup=_kb(me.id))
    return 0


async def handle_cat_text(update, context, low, text):
    low = low.strip()
    new = low in ("карточка", "новая карточка", "котик", "карточка кота")
    coll = low in ("коллекция котят", "моя коллекция", "коллекция карточек", "мои карточки", "коллекция")
    if not (new or coll) or update.effective_chat.id not in ALLOWED:
        return False
    me = update.effective_user
    touch(me)
    _init()
    chat_id, mid = update.effective_chat.id, update.effective_message.message_id
    if coll:
        await _collection(context.bot, chat_id, me, mid)
    else:
        left = await _new_card(context.bot, chat_id, me, mid)
        if left:
            await reply(update, f"⏳ Следующая карточка через {left // 60 + 1} мин.", reply_markup=_kb(me.id))
    return True


async def on_cat_btn(update, context):
    q = update.callback_query
    p = (q.data or "").split(":")
    if len(p) != 3 or not p[2].isdigit():
        return await q.answer()
    if q.from_user.id != int(p[2]):
        return await q.answer("Это кнопки другого игрока. Напиши «карточка»", show_alert=True)
    _init()
    if p[1] == "col":
        await q.answer()
        return await _collection(context.bot, q.message.chat_id, q.from_user)
    left = await _new_card(context.bot, q.message.chat_id, q.from_user)
    if left:
        return await q.answer(f"Следующая карточка через {left // 60 + 1} мин ⏳", show_alert=True)
    await q.answer()
