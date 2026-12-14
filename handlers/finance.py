# -*- coding: utf-8 -*-
"""Бизнес и биржа: «бизнес», «собрать доход», «биржа», «купить акции КЛВ 5», «портфель», «топ инвесторов»."""

import asyncio
import re
import time
from datetime import datetime

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.error import BadRequest, NetworkError, RetryAfter, TimedOut

from config import ALLOWED, CHAT_ID, HTML, QUIET_HOURS, TZ, TZ_HOURS
from core.logger import log
from core.helpers import reply
from core.utils import disp, esc, link, now, touch
from database.db import db
from database.state import state_get
from handlers.monopoly import SLOW
from services.charts import alert, overview
from services.business import PERIOD, TIERS, BusinessError, open_business, status, upgrade, withdraw
from services.economy import COIN, coins_of
from services.finance import (STOCK_ALERT, STOCK_DAY_LIMIT, STOCK_FEE, STOCK_MAX_QTY,
                              buy_stock, find_stock, history, holding, pop_event,
                              init_stocks, sell_stock, spent_today, tick_prices, STOCK_TICK_SEC)

BUY_RE = re.compile(r"^купить акци[июя]\s+(\S+)(?:\s+(\d+))?$")
SELL_RE = re.compile(r"^продать акци[июя]\s+(\S+)(?:\s+(\d+|все|всё))?$")


async def handle_finance_text(update, context, low, text):
    if update.effective_chat.id not in ALLOWED:
        return False
    me = update.effective_user
    if low in ("бизнес", "мой бизнес"):
        return await _business(update, me, "view")
    if low in ("купить бизнес", "открыть бизнес"):
        return await _business(update, me, "buy")
    if low in ("улучшить бизнес", "прокачать бизнес"):
        return await _business(update, me, "up")
    if low in ("собрать доход", "доход", "собрать"):
        return await _business(update, me, "take")
    if low == "продать бизнес":
        return await _business(update, me, "ask_sell")
    if low in ("биржа", "акции", "курс акций", "котировки"):
        return await _market(update, context)
    if low in ("портфель", "мои акции"):
        return await _portfolio(update, me)
    if low in ("топ инвесторов", "инвесторы"):
        return await _top(update)
    m = BUY_RE.match(low)
    if m:
        return await _buy(update, me, m.group(1), int(m.group(2) or 1))
    m = SELL_RE.match(low)
    if m:
        q = m.group(2)
        return await _sell(update, me, m.group(1), None if q in ("все", "всё") else int(q or 1))
    return False


# ---------------- бизнес ----------------
_biz_slot = asyncio.Semaphore(1)


def _biz_catalog():
    lines = ["🏪 <b>Уровни бизнеса</b>", "Цена перехода · чистая прибыль за сутки", ""]
    for i, t in enumerate(TIERS, 1):
        lines.append(f"{i}. {t.name} · {t.price} → <b>+{t.daily}</b> {COIN}")
    lines.append("\nКасса пополняется каждые 3 часа, даже когда ты офлайн. Лимита нет. "
                 "В суточной сумме учтены расходы и надбавка за восемь полных периодов.")
    return "\n".join(lines)


def _biz_view(me, b, notice="", details=""):
    t = b.current
    moment = datetime.fromtimestamp(b.next_at, TZ)
    tomorrow = moment.date() != datetime.fromtimestamp(b.stamp, TZ).date()
    label = ("завтра " if tomorrow else "") + moment.strftime("%H:%M") + f" UTC{TZ_HOURS:+d}"
    prefix = f"biz:{me.id}:{b.level}:{b.bought}:"

    def btn(title, action):
        return InlineKeyboardButton(title, callback_data=prefix + action)

    lines = [notice, f"🏪 <b>{b.tier.name}</b> · {link(me.id, disp(me))}\n"
             f"Касса · <b>{b.cash}</b> {COIN}\nБаланс · {coins_of(me.id)} {COIN}",
             f"⏳ {label} · +{b.upcoming} {COIN}\nЗа 8 полных периодов · +{b.tier.daily} {COIN}"]
    if t != b.tier:
        lines.append(f"Текущий период завершится по ставке «{t.name}». Новая ставка действует со следующего периода.")
    rows = []
    if details == "cost":
        lines.append(f"📋 <b>Ближайшее начисление</b>\nВыручка · +{t.sales}\nЗарплаты · −{t.wages}\n"
                     f"Обслуживание · −{t.upkeep}\nНадбавка к выплате · +{b.upcoming-t.profit}\n"
                     f"Итого · <b>+{b.upcoming}</b> {COIN}\n\n"
                     f"Надбавка за 3 часа · {t.bonus_quarters/4:g}. Дробная часть переходит в следующий период.")
    elif details == "levels":
        lines.append(_biz_catalog())
    elif details == "up" and b.level < len(TIERS):
        nxt = TIERS[b.level]
        delta = nxt.daily - b.tier.daily
        lines.append(f"Перейти на «{nxt.name}» за <b>{nxt.price}</b> {COIN}?\n"
                     f"Прибыль за сутки · {b.tier.daily} → {nxt.daily} (+{delta})\n"
                     f"Окупаемость в днях · {nxt.price/delta:.1f}\n"
                     "Деньги в кассе и остаток времени сохранятся.")
        lack = nxt.price - coins_of(me.id)
        if lack > 0:
            lines.append(f"Не хватает {lack} {COIN} на балансе.")
        else:
            rows.append([btn(f"Улучшить за {nxt.price}", "confirm")])
    elif details == "ask_sell":
        lines.append(f"Продать «{b.tier.name}»? Ты получишь {b.resale} {COIN} за бизнес и деньги из кассы "
                     "с учётом возможных удержаний. Уровень сбросится.")
        rows.append([btn("Подтвердить продажу", "sell")])
    if details:
        rows.append([btn("Назад", "view")])
    else:
        take = btn(f"Забрать {b.cash}", "take") if b.cash else btn("Обновить", "view")
        rows.append([take] + ([btn("Улучшить", "up")] if b.level < len(TIERS) else []))
        rows.extend([[btn("Расчёт", "cost"), btn("Уровни", "levels")], [btn("Продать", "ask_sell")]])
    return label, "\n\n".join(filter(None, lines)), InlineKeyboardMarkup(rows)


async def _biz_show(update, me, notice="", details=""):
    b = status(me.id)
    if not b:
        return await reply(update, notice or (_biz_catalog() + "\n\nНапиши «купить бизнес», чтобы открыть ларёк."))
    label, caption, kb = _biz_view(me, b, notice, details)
    q = update.callback_query
    from services.community import compact
    if compact(me.id) or (q and not q.message.photo):
        if q:
            try:
                if q.message.photo:
                    return await q.edit_message_caption(caption=caption, parse_mode=HTML, reply_markup=kb)
                return await q.edit_message_text(caption, parse_mode=HTML, reply_markup=kb)
            except BadRequest as exc:
                if "not modified" in str(exc):
                    return
        return await reply(update, caption, reply_markup=kb)
    try:
        from services.business_card import render
        from services.profile_flow import background
        async with _biz_slot:
            data = await asyncio.to_thread(render, b, label, PERIOD, len(TIERS), background(me.id))
    except Exception:
        log.exception("Flow: бизнес")
        return await reply(update, caption, reply_markup=kb)
    if q and q.message.photo:
        try:
            await q.edit_message_media(media=InputMediaPhoto(media=data, caption=caption, parse_mode=HTML),
                                       reply_markup=kb)
            return
        except BadRequest as exc:
            if "not modified" in str(exc):
                return
            data.seek(0)
    return await _send_photo(update.effective_message, data, caption, reply_markup=kb)


async def _business(update, me, action, expected=None):
    q = update.callback_query
    touch(me)
    notice = ""
    try:
        if action == "buy":
            open_business(me.id)
            notice = f"Ларёк открыт за {TIERS[0].price} {COIN}."
        elif action == "confirm":
            price = upgrade(me.id, expected)
            notice = f"Бизнес улучшен. Списано {price} {COIN}."
        elif action in ("take", "sell"):
            sale = action == "sell"
            b, paid = withdraw(me.id, expected, sell=sale)
            notice = f"Из кассы на баланс: <b>+{paid}</b> {COIN}."
            if paid != b.cash:
                notice += f" Удержание конкурса: {b.cash - paid}."
            if sale:
                if q:
                    try:
                        await q.answer("Бизнес продан")
                        await q.edit_message_reply_markup(reply_markup=None)
                    except (BadRequest, NetworkError):
                        pass
                await reply(update, f"Бизнес продан. Возврат {b.resale} {COIN}. {notice}\n"
                                    f"Баланс: {coins_of(me.id)} {COIN}")
                return True
            notice += f" Баланс: {coins_of(me.id)}."
    except BusinessError as exc:
        if q:
            await q.answer(str(exc), show_alert=True)
        else:
            await reply(update, str(exc))
        return True
    if q:
        try:
            await q.answer()
        except (BadRequest, NetworkError):
            pass
    if action == "take":
        try:
            from services.xp import quest_hit
            await quest_hit(update.get_bot(), me.id, "biz", update.effective_chat.id)
        except Exception:
            log.exception("Квест сбора дохода")
    await _biz_show(update, me, notice, action if action in ("cost", "levels", "up", "ask_sell") else "")
    return True


async def on_business_btn(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if (not q.message or q.message.chat_id not in ALLOWED or len(parts) != 5
            or parts[1] != str(q.from_user.id)
            or parts[-1] not in {"view", "up", "confirm", "cost", "take", "levels", "ask_sell", "sell"}):
        return await q.answer("Открой свою карточку командой «бизнес».")
    b = status(q.from_user.id)
    if not b or parts[2:4] != [str(b.level), str(b.bought)]:
        return await q.answer("Карточка устарела. Напиши «бизнес».", show_alert=True)
    await _business(update, q.from_user, parts[-1], (b.level, b.bought))


# ---------------- биржа ----------------
def _rows():
    return [(s["sym"], s["name"], s["price"], s["prev"], history(s["sym"])) for s in
            db.execute("SELECT * FROM stocks ORDER BY rowid").fetchall()]


UPLOAD_T = dict(read_timeout=25, write_timeout=25, connect_timeout=10, pool_timeout=10)
FAST_T = dict(read_timeout=10, write_timeout=10, connect_timeout=8, pool_timeout=8)


async def _send_photo(target, data, caption, reply_markup=None, key=None, **kw):
    """target: сообщение (reply_photo) или (bot, chat_id).
    key: постоянная картинка (карточка роли и т. п.): после первой загрузки шлём её по file_id, без загрузки файла.
    data: BytesIO или функция, которая его создаёт. Одна попытка загрузки, при провале сразу текст."""
    from database.state import state_get, state_set

    async def go(photo, t):
        if isinstance(target, tuple):
            return await target[0].send_photo(target[1], photo, caption=caption, parse_mode=HTML,
                                              reply_markup=reply_markup, **t, **kw)
        return await target.reply_photo(photo, caption=caption, parse_mode=HTML, reply_markup=reply_markup, **t, **kw)

    fid = state_get("fid_" + key) if key else None
    if fid:
        try:
            return await go(fid, FAST_T)
        except Exception as ex:
            log.warning("фото по file_id (%s): %r", key, ex)
            if isinstance(ex, (TimedOut, NetworkError)) and not isinstance(ex, BadRequest):
                fid = "timeout"
            else:
                state_set("fid_" + key, "")
    if fid != "timeout":
        for attempt in (1, 2):
            try:
                photo = data() if callable(data) else data
                if not callable(data) and hasattr(photo, "seek"):
                    photo.seek(0)
                m = await go(photo, UPLOAD_T)
                if key and getattr(m, "photo", None):
                    state_set("fid_" + key, m.photo[-1].file_id)
                return m
            except Exception as ex:
                log.warning("send_photo (%s) попытка %d: %r", key or "без ключа", attempt, ex)
                # серверная ошибка Telegram/прокси (500, 502) обычно разовая: одна быстрая повторная попытка; таймаут не повторяем
                if attempt == 1 and isinstance(ex, NetworkError) and not isinstance(ex, TimedOut):
                    await asyncio.sleep(1.5)
                    continue
                break
    if isinstance(target, tuple):
        return await target[0].send_message(target[1], caption, parse_mode=HTML, reply_markup=reply_markup)
    return await target.reply_text(caption, parse_mode=HTML, reply_markup=reply_markup)


def _why_txt(sym):
    from services.stock_news import last_why
    w = last_why(sym)
    return esc(w[0]) if w else ""


def _caption():
    init_stocks()
    lines = ["📈 <b>Биржа</b>"]
    for s in db.execute("SELECT * FROM stocks ORDER BY rowid").fetchall():
        ch = (s["price"] - s["prev"]) / s["prev"] * 100 if s["prev"] else 0
        lines.append(f"{'🟢' if ch >= 0 else '🔴'} <b>{s['sym']}</b> {esc(s['name'])}: {s['price']:.2f} ({ch:+.1f}%)")
    ch = [((x["price"] - x["prev"]) / x["prev"] * 100 if x["prev"] else 0, x["sym"])
          for x in db.execute("SELECT * FROM stocks").fetchall()]
    if ch:
        up, dn = max(ch), min(ch)
        lines.append(f"\n🚀 Рост: <b>{up[1]}</b> {up[0]:+.1f}% · 📉 Падение: <b>{dn[1]}</b> {dn[0]:+.1f}%")
        for sym, mark in ((up[1], "🚀"), (dn[1], "📉")):
            w = _why_txt(sym)
            if w:
                lines.append(f"{mark} <b>{sym}</b>: {w}")
    lines.append(f"\n«купить акции SVD 5» · «продать акции SVD все» · «портфель»\n"
                 f"Цены меняются раз в 45 мин (следующее обновление через ~{_next_update()} мин). Лимит вложений {STOCK_DAY_LIMIT} {COIN}/сутки, "
                 f"до {STOCK_MAX_QTY} акций одной компании, комиссия {int(STOCK_FEE * 100)}% при продаже")
    return "\n".join(lines)


def _list_kb():
    syms = [s["sym"] for s in db.execute("SELECT sym FROM stocks ORDER BY rowid").fetchall()]
    rows = [[InlineKeyboardButton(x, callback_data=f"stk:o:{x}") for x in syms[i:i + 4]] for i in range(0, len(syms), 4)]
    rows.append([InlineKeyboardButton("📡 Табло LIVE", callback_data="lv:new:all")])
    rows.append([InlineKeyboardButton("💼 Портфель", callback_data="stk:p"),
                 InlineKeyboardButton("🏆 Топ инвесторов", callback_data="stk:t")])
    return InlineKeyboardMarkup(rows)


def _spark(vals, n=16):
    """Мини-график цены из блоков"""
    vals = vals[-n:]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return "▄" * len(vals)
    return "".join("▁▂▃▄▅▆▇█"[int((v - lo) / (hi - lo) * 7)] for v in vals)


def _card(uid, s):
    h = holding(uid, s["sym"])
    ch = (s["price"] - s["prev"]) / s["prev"] * 100 if s["prev"] else 0
    hist = history(s["sym"])
    lines = [f"{'🟢' if ch >= 0 else '🔴'} <b>{s['sym']}</b> · {esc(s['name'])}",
             f"Цена: <b>{s['price']:.2f}</b> {COIN} ({ch:+.1f}%) · за сутки: {min(hist):.2f}…{max(hist):.2f}",
             f"<code>{_spark(hist)}</code>" + (" · ⚠️ высокий риск (мемкоин)" if s["vol"] >= 0.10 else ""),
             f"У тебя: {h['qty'] if h else 0} шт. · баланс {coins_of(uid)} {COIN}",
             f"Лимит вложений сегодня: {spent_today(uid)}/{STOCK_DAY_LIMIT} · комиссия продажи {int(STOCK_FEE * 100)}%"]
    if h:
        now_v = int(s["price"] * h["qty"])
        net = int(now_v * (1 - STOCK_FEE)) - (h["cost"] or 0)
        pc = net / h["cost"] * 100 if h["cost"] else 0
        lines.append(f"Вложено {h['cost']}, сейчас {now_v} · итог после комиссии: <b>{'+' if net >= 0 else ''}{net}</b> ({pc:+.1f}%)")
    w = _why_txt(s["sym"])
    if w:
        lines.append(f"💬 Новость: {w}")
    return "\n".join(lines)


def _card_kb(sym):
    B = InlineKeyboardButton
    return InlineKeyboardMarkup([
        [B(f"📥 Купить {n}", callback_data=f"stk:b:{sym}:{n}") for n in (1, 5, 10)],
        [B("📤 Продать 1", callback_data=f"stk:s:{sym}:1"), B("📤 Продать 5", callback_data=f"stk:s:{sym}:5"),
         B("📤 Всё", callback_data=f"stk:s:{sym}:0")],
        [B("🔄 Обновить", callback_data=f"stk:o:{sym}"), B("◀ Все акции", callback_data="stk:m")]])


def _next_update():
    last = float(state_get("stk_tick") or 0)
    left = max(0, int(last + STOCK_TICK_SEC - time.time()) // 60)
    return left


async def _market(update, context):
    touch(update.effective_user)
    init_stocks()
    data = await asyncio.to_thread(lambda: overview(_rows()))
    await _send_photo(update.effective_message, data, _caption(), reply_markup=_list_kb())
    return True


async def on_stock_btn(update, context):
    q = update.callback_query
    if not q.message or q.message.chat_id not in ALLOWED:
        return await q.answer()
    me = q.from_user
    touch(me)
    init_stocks()
    p = (q.data or "").split(":")
    act = p[1] if len(p) > 1 else ""

    async def show(text, kb):
        try:
            if q.message.photo:          # сообщение с картинкой: меняем подпись, а не шлём новое
                await q.edit_message_caption(caption=text[:1000], parse_mode=HTML, reply_markup=kb)
            else:
                await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb)
        except BadRequest:
            pass            # «message is not modified»
        except RetryAfter:
            pass            # слишком частые нажатия: карточка обновится при следующем

    if act == "m":
        await q.answer()
        return await show(_caption(), _list_kb())
    if act == "p":
        await q.answer()
        rows = db.execute("SELECT h.*, s.price, s.name FROM holdings h JOIN stocks s ON s.sym=h.sym WHERE h.user_id=?",
                          (me.id,)).fetchall()
        if not rows:
            return await q.answer("Портфель пуст", show_alert=True)
        total = sum(int(r["price"] * r["qty"]) for r in rows)
        txt = "💼 <b>Портфель</b> · " + esc(disp(me)) + "\n" + "\n".join(
            f"{r['sym']}: {r['qty']} шт. · {int(r['price'] * r['qty'])} {COIN}" for r in rows) + f"\nВсего: {total} {COIN}"
        return await show(txt, _list_kb())
    if act == "t":
        rows = db.execute("SELECT i.profit, u.name FROM investors i JOIN users u ON u.user_id=i.user_id "
                          "ORDER BY i.profit DESC LIMIT 5").fetchall()
        if not rows:
            return await q.answer("Пока нет закрытых сделок", show_alert=True)
        await q.answer()
        return await show("🏆 <b>Топ инвесторов</b>\n" + "\n".join(
            f"{i}. {esc(r['name'] or '?')}: {r['profit']:+d}" for i, r in enumerate(rows, 1)), _list_kb())
    s = find_stock(p[2]) if len(p) > 2 else None
    if not s:
        return await q.answer("Компания не найдена", show_alert=True)
    if act == "o":
        await q.answer()
        return await show(_card(me.id, s), _card_kb(s["sym"]))
    if act in ("b", "s") and len(p) == 4 and p[3].isdigit():
        n = int(p[3])
        if act == "b":
            ok, res = buy_stock(me.id, s, n)
            await q.answer((f"Куплено {n} шт. за {res} {COIN}" if ok else res) + __import__("re").sub("<[^>]+>", "", pop_event()), show_alert=not ok)
            if ok:
                from services.xp import quest_hit
                await quest_hit(context.bot, me.id, "stock", q.message.chat_id)
        else:
            h = holding(me.id, s["sym"])
            ok, res = sell_stock(me.id, s, n or (h["qty"] if h else 1))
            await q.answer((f"Продано {res[3]} шт.: +{res[0]} {COIN} (итог {res[1]:+d})" if ok else res) + __import__("re").sub("<[^>]+>", "", pop_event()), show_alert=not ok)
            if ok:
                from services.xp import quest_hit
                await quest_hit(context.bot, me.id, "stock", q.message.chat_id)
        return await show(_card(me.id, s), _card_kb(s["sym"]))
    await q.answer()


async def _buy(update, me, name, qty):
    touch(me)
    init_stocks()
    s = find_stock(name)
    if not s:
        await reply(update, "Нет такой компании. Список: «биржа»")
        return True
    ok, res = buy_stock(me.id, s, qty)
    if not ok:
        await reply(update, res)
        return True
    from services.xp import quest_hit
    await quest_hit(update.get_bot(), me.id, "stock", update.effective_chat.id)
    await reply(update, f"📥 {link(me.id, disp(me))} купил(а) {qty} шт. <b>{s['sym']}</b> по {s['price']:.2f} "
                        f"за {res} {COIN}. Сегодня вложено {spent_today(me.id)} из {STOCK_DAY_LIMIT}" + pop_event())
    return True


async def _sell(update, me, name, qty):
    touch(me)
    init_stocks()
    s = find_stock(name)
    if not s:
        await reply(update, "Нет такой компании. Список: «биржа»")
        return True
    h = holding(me.id, s["sym"]) if s else None
    if h and qty is None:
        qty = h["qty"]
    ok, res = sell_stock(me.id, s, qty or 1)
    if not ok:
        await reply(update, res)
        return True
    net, profit, fee, n = res
    from services.xp import quest_hit
    await quest_hit(update.get_bot(), me.id, "stock", update.effective_chat.id)
    await reply(update, f"📤 {link(me.id, disp(me))} продал(а) {n} шт. <b>{s['sym']}</b> по {s['price']:.2f}: "
                        f"+{net} {COIN} (комиссия {fee}). Итог сделки: {'📈 +' if profit >= 0 else '📉 '}{profit} {COIN}" + pop_event())
    return True


async def _portfolio(update, me):
    touch(me)
    init_stocks()
    rows = db.execute("SELECT h.*, s.price, s.name FROM holdings h JOIN stocks s ON s.sym=h.sym WHERE h.user_id=?",
                      (me.id,)).fetchall()
    if not rows:
        await reply(update, "Портфель пуст. Купить: «купить акции SVD 5», список: «биржа»")
        return True
    total, cost, lines = 0, 0, ["💼 <b>Портфель</b>"]
    for r in sorted(rows, key=lambda r: -r["price"] * r["qty"]):
        val = int(r["price"] * r["qty"])
        total += val
        cost += r["cost"]
        diff = val - r["cost"]
        pct = diff / r["cost"] * 100 if r["cost"] else 0
        lines.append(f"{'🟢' if diff >= 0 else '🔴'} {r['sym']} {esc(r['name'])}: {r['qty']} шт. · {val} {COIN} "
                     f"({'+' if diff >= 0 else ''}{diff}, {pct:+.1f}%)")
    d = total - cost
    lines.append(f"\nВложено {cost}, сейчас {total}: <b>{'+' if d >= 0 else ''}{d}</b> {COIN} ({(d / cost * 100 if cost else 0):+.1f}%)")
    lines.append(f"Баланс: {coins_of(me.id)} {COIN}")
    await reply(update, "\n".join(lines))
    return True


async def _top(update):
    rows = db.execute("SELECT i.profit, u.user_id, u.name FROM investors i JOIN users u ON u.user_id=i.user_id "
                      "ORDER BY i.profit DESC LIMIT 10").fetchall()
    if not rows:
        await reply(update, "Пока нет закрытых сделок. Купи и продай акции: «биржа»")
        return True
    lines = ["🏆 <b>Топ инвесторов</b> (прибыль от продаж)"]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. <b>{esc(r['name'] or '?')}</b> · {'+' if r['profit'] >= 0 else ''}{r['profit']} {COIN}")
    await reply(update, "\n".join(lines))
    return True


async def stocks_tick(bot):
    """Планировщик: раз в 45 минут двигает цены и присылает картинку при сильном скачке."""
    init_stocks()
    moves = tick_prices()
    if not moves or QUIET_HOURS[0] <= now().hour < QUIET_HOURS[1]:
        return
    s, old, new = max(moves, key=lambda m: abs(m[2] - m[1]) / m[1])
    if abs(new - old) / old < STOCK_ALERT:
        return
    try:
        data = await asyncio.to_thread(lambda: alert(s["sym"], s["name"], new, old, history(s["sym"])))
        up = new > old
        await _send_photo((bot, CHAT_ID), data,
                          f"{'🚀' if up else '📉'} <b>{s['sym']}</b> {esc(s['name'])}: "
                          f"{'взлетает' if up else 'падает'} {abs(new - old) / old * 100:.1f}% → {new:.2f}"
                          + (f"\n💬 Причина: {_why_txt(s['sym'])}" if _why_txt(s['sym']) else ""))
    except Exception:
        log.exception("stocks alert")
