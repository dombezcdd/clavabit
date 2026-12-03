# -*- coding: utf-8 -*-
"""Мемкоины игроков и кошелёк: команды в чате и мини-приложение (docs/wallet.html)."""

import json
import re
import time
from urllib.parse import quote

from telegram import KeyboardButton, ReplyKeyboardMarkup, ReplyKeyboardRemove, WebAppInfo

from config import ALLOWED, CHAT_ID, HTML, WALLET_URL
from core.helpers import reply, resolve_target
from core.logger import log
from core.utils import disp, esc, find_by_username, link, touch, urow
from database.db import db
from database.state import state_get, state_set
from services import crypto as cx
from services.economy import COIN


def _stock_rows(uid):
    try:
        return db.execute("SELECT h.sym, h.qty, s.price FROM holdings h JOIN stocks s ON s.sym=h.sym "
                          "WHERE h.user_id=? AND h.qty>0", (uid,)).fetchall()
    except Exception:
        return []


def wallet_url(uid):
    row = urow(uid)
    coins = {c["sym"]: c for c in cx.all_coins()}
    d = {"u": uid, "ad": cx.address_of(uid), "sk": row["coins"] or 0,
         "bx": (db.execute("SELECT chips FROM users WHERE user_id=?", (uid,)).fetchone() or {"chips": 0})["chips"] or 0,
         "c": [[h["sym"], h["name"], h["qty"], cx.price(coins[h["sym"]])] for h in cx.portfolio(uid) if h["sym"] in coins],
         "s": [[r["sym"], r["qty"], r["price"]] for r in _stock_rows(uid)],
         "t": int(time.time())}
    return WALLET_URL + "#d=" + quote(json.dumps(d, ensure_ascii=False, separators=(",", ":")))


def _coin_line(c):
    pr = cx.price(c)
    m = cx._mult(c)
    mark = " 🚀" if m > 1.05 else " 📉" if m < 0.95 else ""
    return f"<b>{esc(c['sym'])}</b> · {esc(c['name'])} — {pr} {COIN}{mark} (выпущено {c['supply']:g})"


async def handle_crypto_text(update, context, low, text):
    chat = update.effective_chat
    if chat.type != "private" and chat.id not in ALLOWED:
        return False
    me = update.effective_user
    parts = text.split()
    lp = low.split()
    if not lp:
        return False
    if low in ("монеты", "крипто", "мемкоины"):
        touch(me)
        cs = cx.all_coins()
        body = "\n".join(_coin_line(c) for c in cs) if cs else "Пока ни одной монеты. Создай первую!"
        await reply(update, f"🪙 <b>Монеты игроков</b>\n{body}\n\n"
                            f"Создать: «создать монету ТИКЕР Название» ({cx.CREATE_COST} {COIN})\n"
                            "Купить/продать: «купить монету ТИКЕР 10», «продать монету ТИКЕР 10»\n"
                            "Перевод: «перевести ТИКЕР 5 @юз»\nКошелёк-приложение: «крипто кошелёк» (в личке с ботом)")
        return True
    if low.startswith("создать монету") and len(parts) >= 4:
        touch(me)
        code, res = cx.create(me.id, parts[2], " ".join(parts[3:]))
        if code != "ok":
            await reply(update, f"❌ {res}")
        else:
            await reply(update, f"🪙 Монета <b>{esc(res[1])}</b> ({esc(res[0])}) создана!\n"
                                f"Ты получаешь {int(cx.CREATOR_FEE * 100)}% с покупок. Кто-нибудь купит: «купить монету {esc(res[0])} 10»")
        return True
    m = re.match(r"^(купить|продать)\s+монету\s+(\w+)\s+(\d{1,4})$", low)
    if m:
        touch(me)
        fn = cx.buy if m.group(1) == "купить" else cx.sell
        code, res = fn(me.id, m.group(2), int(m.group(3)))
        if code != "ok":
            await reply(update, f"❌ {res}")
        else:
            verb = "Куплено" if m.group(1) == "купить" else "Продано"
            await reply(update, f"✅ {verb} {m.group(3)} шт. {m.group(2).upper()}: {res} {COIN}")
        return True
    if lp[0] in ("перевести", "передать") and len(lp) >= 3 and lp[1].upper() not in ("ФИШКИ",):
        asset = parts[1]
        if not (asset.upper() in ("СК", "SK", "БАКС") or cx.coin(asset)):
            return False
        touch(me)
        uid, name, rest, err = resolve_target(update, parts[2:])
        if err:
            await reply(update, err)
            return True
        if not uid:
            await reply(update, "Укажи получателя: ответом на сообщение или @юз")
            return True
        amt = next((x for x in rest if x.isdigit()), None)
        if not amt:
            await reply(update, "Укажи сумму: «перевести СК 50 @юз»")
            return True
        code, res = cx.transfer(me.id, uid, asset, int(amt))
        await reply(update, f"✅ Переведено {res} {esc(asset.upper())} → {link(uid, name)}" if code == "ok" else f"❌ {res}")
        return True
    if low in ("крипто кошелёк", "крипто кошелек", "мой адрес", "адрес кошелька"):
        touch(me)
        if chat.type != "private":
            await reply(update, "Открой кошелёк в личке с ботом: напиши мне «крипто кошелёк» там 👛")
            return True
        kb = ReplyKeyboardMarkup([[KeyboardButton("👛 Открыть кошелёк", web_app=WebAppInfo(url=wallet_url(me.id)))]],
                                 resize_keyboard=True, one_time_keyboard=True)
        await reply(update, f"👛 <b>Твой кошелёк</b>\nАдрес для пополнения: <code>{cx.address_of(me.id)}</code>\n"
                            "Внутри: балансы, «перевести» и «пополнить».", reply_markup=kb)
        return True
    return False


async def on_wallet_data(update, context, d):
    msg, me = update.effective_message, update.effective_user
    op = d.get("op")
    if op == "dep":
        return await msg.reply_text(f"📥 Пополнение: пусть друг переведёт на твой адрес\n{cx.address_of(me.id)}\n"
                                    "(в боте: «перевести СК 50 SKXXXXXXXXXXXX»)", reply_markup=ReplyKeyboardRemove())
    if op != "send":
        return await msg.reply_text("Не понял действие.", reply_markup=ReplyKeyboardRemove())
    to = str(d.get("to") or "").strip()
    uid = None
    if to.upper().startswith("SK"):
        uid = cx.uid_by_addr(to)
    elif to.startswith("@"):
        r = find_by_username(to)
        uid = r["user_id"] if r else None
    if not uid:
        return await msg.reply_text("Получатель не найден: нужен адрес SK… или @юз", reply_markup=ReplyKeyboardRemove())
    try:
        n = int(d.get("n"))
    except (TypeError, ValueError):
        return await msg.reply_text("Сумма должна быть целым числом.", reply_markup=ReplyKeyboardRemove())
    code, res = cx.transfer(me.id, uid, str(d.get("asset") or ""), n)
    await msg.reply_text(f"✅ Переведено {res} {str(d.get('asset')).upper()}" if code == "ok" else f"❌ {res}",
                         reply_markup=ReplyKeyboardRemove())
    if code == "ok":
        try:
            await context.bot.send_message(uid, f"📥 Тебе перевели {res} {str(d.get('asset')).upper()} от {disp(me)}")
        except Exception:
            pass


async def crypto_tick(bot):
    cx.init()
    last = float(state_get("cx_event") or 0)
    if time.time() - last < 3 * 3600:
        return
    state_set("cx_event", str(time.time()))
    news = cx.event_roll()
    if news:
        try:
            await bot.send_message(CHAT_ID, "🪙 <b>Крипторынок</b>\n" + news, parse_mode=HTML)
        except Exception:
            log.exception("crypto news")
