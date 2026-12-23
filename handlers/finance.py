# -*- coding: utf-8 -*-
"""Бизнес и биржа: «бизнес», «собрать доход», «биржа», «купить акции КЛВ 5», «портфель», «топ инвесторов»."""

import asyncio
import re
import time
from datetime import datetime

from telegram import WebAppInfo, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.error import BadRequest, NetworkError, RetryAfter, TimedOut

from services import market_view as market
from services.finance import STOCKS
from config import EXCHANGE_URL, ALLOWED, CHAT_ID, HTML, QUIET_HOURS, TZ, TZ_HOURS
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
    from handlers.city import handle_text as handle_city
    if await handle_city(update, context, low, text):
        return True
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
    label = ("завтра " if tomorrow else "") + moment.strftime("%H:%M") + f" МСК (UTC{TZ_HOURS:+d})"
    prefix = f"biz:{me.id}:{b.level}:{b.bought}:"

    def btn(title, action):
        return InlineKeyboardButton(title, callback_data=prefix + action)

    icon = "🏭" if b.level >= 4 else "🏪"
    lines = [notice, f"{icon} <b>{b.tier.name} · {b.level} из {len(TIERS)}</b>\n{link(me.id, disp(me))}",
             f"В кассе · <b>{b.cash} {COIN}</b>\nНа балансе · {coins_of(me.id)} {COIN}",
             f"Доход за сутки · <b>{b.tier.daily} {COIN}</b>\nКасса пополняется каждые 3 часа.",
             f"⏳ Следующее начисление · {label}\nВ кассу поступит <b>+{b.upcoming} {COIN}</b>"]
    if t != b.tier:
        lines.append(f"Текущий период завершится по ставке «{t.name}». Новая ставка действует со следующего периода.")
    rows = []
    if details == "cost":
        lines.append(f"📋 <b>{t.name} · расчёт за 3 часа</b>\nВыручка · +{t.sales}\nЗарплаты · −{t.wages}\n"
                     f"Обслуживание · −{t.upkeep}\nНадбавка к выплате · +{b.upcoming-t.profit}\n"
                     f"Итого · <b>+{b.upcoming}</b> {COIN}\n\n"
                     f"Если не забирать доход, в кассе будет {b.cash+b.upcoming} {COIN}.")
    elif details == "levels":
        lines.append(_biz_catalog())
    elif details == "up" and b.level < len(TIERS):
        nxt = TIERS[b.level]
        delta = nxt.daily - b.tier.daily
        lines.append(f"Перейти на «{nxt.name}» за <b>{nxt.price}</b> {COIN}?\n"
                     f"Прибыль за сутки · {b.tier.daily} → {nxt.daily} (+{delta})\n"
                     f"Окупаемость · {nxt.price/delta:.1f} дн.\n\n"
                     "Деньги в кассе и остаток времени сохранятся.")
        lack = nxt.price - coins_of(me.id)
        if lack > 0:
            lines.append(f"Не хватает {lack} {COIN} на балансе.")
        else:
            lines.append(f"После покупки останется <b>{-lack} {COIN}</b>.")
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
                if attempt == 1 and isinstance(ex, NetworkError) and not isinstance(ex, (TimedOut, BadRequest)):
                    await asyncio.sleep(1.5)
                    continue
                break
    if isinstance(target, tuple):
        return await target[0].send_message(target[1], caption, parse_mode=HTML, reply_markup=reply_markup)
    return await target.reply_text(caption, parse_mode=HTML, reply_markup=reply_markup)


def _direction(price, previous):
    if not previous or price == previous:
        return "• 0,00%"
    pct = (price / previous - 1) * 100
    return (("▲ " if pct > 0 else "▼ ") + f"{pct:+.2f}%").replace(".", ",")


def _story_feed():
    from services.market_stories import recent, STORIES
    lines = ["<b>Новости компаний</b> · МСК"]
    buttons = []
    for i, story in enumerate(recent(db)):
        a, b = story.symbols
        when = datetime.fromtimestamp(story.updated, TZ).strftime("%d.%m %H:%M")
        label = "Продолжение" if story.branch else "Новая история"
        text = f"<b>{a} и {b}</b> · {label} · {when}\n"
        if i == 0 and story.branch:
            text += esc(STORIES[story.episode][2]) + "\n"
        text += esc(story.title)
        text += f"\n{a} {_direction(story.a, story.a0)}   {b} {_direction(story.b, story.b0)}"
        lines.append(text)
        buttons.append([InlineKeyboardButton(f"График {s}", callback_data=f"stk:o:{s}:0") for s in (a, b)])
    if not buttons:
        for n in market.reports():
            lines.append(f"{n['sym']} · {_direction(n['after'], n['before'])}")
        if len(lines) == 1:
            lines.append("Первая история появится после расчёта цен.")
    else:
        lines.append("Изменения с начала каждой истории. Новости вымышлены.")
    buttons.append([InlineKeyboardButton("Все акции", callback_data="stk:m")])
    return "\n\n".join(lines), InlineKeyboardMarkup(buttons)


def _story_note(symbol):
    from services.market_stories import recent
    for i, item in enumerate(recent(db)):
        if symbol in item.symbols:
            heading = "Сейчас" if i == 0 else "Ранее"
            return f"<b>{heading}</b> · {esc(item.title)}\n\n"
    return ""


def _caption():
    from services.market_stories import recent
    stocks = db.execute("SELECT * FROM stocks ORDER BY rowid").fetchall()
    up = sum(s["price"] > s["prev"] for s in stocks)
    down = sum(s["price"] < s["prev"] for s in stocks)
    neutral = len(stocks) - up - down
    lines = ["<b>Биржа · с прошлого расчёта</b>",
             f"Выросли {up} · Снизились {down} · Без изменений {neutral}", ""]
    for s in stocks:
        delta = _direction(s["price"], s["prev"])
        lines.append(f"<b>{s['sym']}</b> · {esc(s['name'])}   {s['price']:.2f}   {delta}")
    changed = [s for s in stocks if s["prev"] and s["price"] != s["prev"]]
    if changed:
        by_change = lambda r: r["price"]/r["prev"]
        leaders = []
        if up:
            s = max(changed, key=by_change)
            leaders.append(f"{s['sym']} {_direction(s['price'], s['prev'])}")
        if down:
            s = min(changed, key=by_change)
            leaders.append(f"{s['sym']} {_direction(s['price'], s['prev'])}")
        lines.append("\n<b>Лидеры</b> · " + "   ".join(leaders))
    story = recent(db, 1)
    if story:
        lines.append("\n<b>В центре внимания</b>\n" + esc(story[0].title))
    lines.append(f"\nСледующий расчёт через {_next_update()} мин · комиссия от 4 до 8%\n"
                 f"До {STOCK_DAY_LIMIT} монет в сутки и {STOCK_MAX_QTY} акций одной компании.")
    return "\n".join(lines)


def _personal(username, sym=""):
    url = f"https://t.me/{username}?start=exchange"
    B = InlineKeyboardButton
    return [[B("Портфель", url=url), B("История", url=url+"_history"),
             B("Новости", callback_data="stk:news")],
            [B("Газета", callback_data="stk:city:open:paper"),
             B("Карта города", callback_data="stk:city:open:map")],
            [B("Профиль компании" if sym else "Компании", callback_data="stk:city:open:"+(sym or "list")),
             B("Встречи", callback_data="stk:city:open:press")],
            [B("Открыть Mini App ↗", url=url+("_"+sym if sym else ""))]]


async def exchange_private(update, context, target=""):
    uid = update.effective_user.id
    msg = update.effective_message
    if update.effective_chat.type != "private":
        return
    if target.startswith("city_"):
        from handlers.city import open_private
        return await open_private(update, context, target[5:])
    if not db.execute("SELECT 1 FROM users WHERE user_id=?", (uid,)).fetchone():
        return await msg.reply_text("Сначала напиши «биржа» в чате Clavabit.")
    init_stocks()
    if target not in {x[0] for x in STOCKS} | {"history"}:
        target = ""
    from services.market_stories import fragment
    url = EXCHANGE_URL + "#s=" + market.snapshot(uid, STOCKS, STOCK_FEE, target)
    extra = fragment(db)
    if len((url + extra).encode("utf-8")) <= 2000:
        url += extra
    city_target = "&g=" + context.bot.username
    if len((url + city_target).encode("utf-8")) <= 2000:
        url += city_target
    lines = ["<b>Личная биржа</b> · " + now().strftime("%d.%m %H:%M МСК")]
    if target == "history":
        for t in market.trades(uid):
            sold = t["qty"] < 0
            lines.append(f"{datetime.fromtimestamp(t['ts'], TZ):%d.%m %H:%M} · {t['sym']} × {abs(t['qty'])}\n"
                         + (f"Продажа +{t['amount']} · комиссия {t['fee']} · итог {t['profit']:+d}" if sold
                            else f"Покупка −{t['amount']}"))
        if len(lines) == 1:
            lines.append("Новых сделок пока нет.")
    else:
        cents = cost = 0
        prior = market.turnover(uid)
        for r in db.execute("SELECT h.*,s.price FROM holdings h JOIN stocks s ON h.sym=s.sym WHERE user_id=?", (uid,)):
            value = round(r["price"]*100) * r["qty"]
            cents += value
            cost += r["cost"]
            lines.append(f"{r['sym']} × {r['qty']} · {value/100:.2f} сК до комиссии")
        total, fees = market.quote(cents, STOCK_FEE, prior)
        lines.append(f"При продаже всего портфеля комиссия {fees} сК. К зачислению {total} сК · итог {total-cost:+d} сК" if len(lines)>1 else "Портфель пока пуст.")
        lines.append(f"Продажи сегодня {prior/100:.2f} сК. {market.FEE_TEXT}")
    lines.append("В приложении данные на момент открытия этой карточки. Обнови её после сделки.")
    B = InlineKeyboardButton
    kb = InlineKeyboardMarkup([[B("Открыть Mini App", web_app=WebAppInfo(url=url))],
                               [B("Карта города", callback_data="stk:city:view:map"),
                                B("Компании", callback_data="stk:city:view:list")],
                               [B("Обновить", callback_data="stk:refresh:"+target),
                                B("Портфель" if target=="history" else "История",
                                  callback_data="stk:refresh:" + ("" if target=="history" else "history"))]])
    if update.callback_query:
        try:
            return await msg.edit_text("\n\n".join(lines), parse_mode=HTML, reply_markup=kb)
        except BadRequest as exc:
            if "not modified" not in str(exc):
                raise
            return
    await msg.reply_text("\n\n".join(lines), parse_mode=HTML, reply_markup=kb, protect_content=True)


def _list_kb(username):
    syms = [s["sym"] for s in db.execute("SELECT sym FROM stocks ORDER BY rowid").fetchall()]
    rows = [[InlineKeyboardButton(x, callback_data=f"stk:o:{x}") for x in syms[i:i + 4]] for i in range(0, len(syms), 4)]
    rows.append([InlineKeyboardButton("📡 Табло LIVE", callback_data="lv:new:all")])
    rows.append([InlineKeyboardButton("Топ инвесторов", callback_data="stk:t")])
    rows.append([InlineKeyboardButton("За неделю", callback_data="stk:week"),
                 InlineKeyboardButton("Достижения", callback_data="stk:awards")])
    return InlineKeyboardMarkup(rows + _personal(username))


def _spark(vals, n=16):
    """Мини-график цены из блоков"""
    vals = vals[-n:]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    if hi == lo:
        return "▄" * len(vals)
    return "".join("▁▂▃▄▅▆▇█"[int((v - lo) / (hi - lo) * 7)] for v in vals)


def _card(s, period=1):
    ts = time.time()
    rows = market.points(s["sym"], ts)
    hist = market.window(rows, ts, period, 100000) + [s["price"]]
    change = (s["price"]/hist[0]-1)*100
    label = ("3 ч", "24 ч", "7 дней")[period]
    graph = _spark(market.window(rows, ts, period, 15) + [s["price"]])
    return (f"<b>{esc(s['name'])} · {s['sym']}</b>\n\n"
            f"<b>{s['price']:.2f} сК</b>   {change:+.2f}% · {label}\n"
            f"<code>{graph or 'Собираем данные'}</code>\n"
            f"Мин. {min(hist):.2f}   Макс. {max(hist):.2f}\n\n"
            f"С прошлого расчёта · {_direction(s['price'], s['prev'])}\n"
            f"{_story_note(s['sym'])}"
            f"На цену влияют спрос, новости компании и движение отрасли.\n\n"
            f"Комиссия от 4 до 8% · зависит от продаж за день\n"
            f"Обновлено в {now():%H:%M} МСК · по доступным данным")


def _card_kb(sym, username, period=1):
    B = InlineKeyboardButton
    return InlineKeyboardMarkup([
        [B(("✓ " if i==period else "")+label, callback_data=f"stk:g:{sym}:{i}")
         for i,label in enumerate(("3 ч","24 ч","7 дней"))],
        [B(f"Купить {n}", callback_data=f"stk:b:{sym}:{n}") for n in (1,5,10)],
        [B("Продать "+str(n or "всё"), callback_data=f"stk:s:{sym}:{n}") for n in (1,5,0)],
        [B("Моя комиссия", callback_data=f"stk:fee:{sym}")],
        [B("Обновить", callback_data=f"stk:o:{sym}:{period}"), B("Все акции", callback_data="stk:m")],
        [B("О компании", callback_data=f"stk:info:{sym}"),
           B("За неделю", callback_data="stk:week"), B("Достижения", callback_data="stk:awards")]
    ] + _personal(username, sym))


def _next_update():
    last = float(state_get("stk_tick") or 0)
    left = max(0, (int(last + STOCK_TICK_SEC - time.time()) + 59) // 60)
    return left


async def _market(update, context):
    touch(update.effective_user)
    init_stocks()
    data = await asyncio.to_thread(lambda: overview(_rows()))
    await _send_photo(update.effective_message, data, _caption(), reply_markup=_list_kb(context.bot.username))
    return True


async def on_stock_btn(update, context):
    q = update.callback_query
    if isinstance(q.data, str) and q.data.startswith("stk:city:"):
        from handlers.city import on_button
        return await on_button(update, context)
    if isinstance(q.data, str) and q.data.startswith("stk:desk:"):
        from services.market_desk import answer
        return await answer(q, db, CHAT_ID, now())
    if q.message and q.message.chat.type == "private" and q.data.startswith("stk:refresh:"):
        await q.answer()
        return await exchange_private(update, context, q.data.split(":")[-1])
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
        return await show(_caption(), _list_kb(context.bot.username))
    if act == "p":
        return await q.answer("Открой «биржа» и нажми «Портфель» в новой карточке.", show_alert=True)
    if act == "week":
        market.visit(me.id, "week", "7")
        await q.answer()
        return await show(market.weekly(), InlineKeyboardMarkup([[InlineKeyboardButton("Все акции", callback_data="stk:m")]]))
    if act == "awards":
        return await q.answer(market.awards(me.id), show_alert=True)
    if act == "news":
        await q.answer()
        return await show(*_story_feed())
    if act == "t":
        rows = db.execute("SELECT i.profit, u.name FROM investors i JOIN users u ON u.user_id=i.user_id "
                          "ORDER BY i.profit DESC LIMIT 5").fetchall()
        if not rows:
            return await q.answer("Пока нет закрытых сделок", show_alert=True)
        await q.answer()
        return await show("🏆 <b>Топ инвесторов</b>\n" + "\n".join(
            f"{i}. {esc(r['name'] or '?')}: {r['profit']:+d}" for i, r in enumerate(rows, 1)), _list_kb(context.bot.username))
    s = find_stock(p[2]) if len(p) > 2 else None
    if not s:
        return await q.answer("Компания не найдена", show_alert=True)
    if act == "fee":
        prior = market.turnover(me.id)
        h = holding(me.id, s["sym"])
        lines = [market.FEE_TEXT, f"Сегодня продано на {prior/100:.2f} сК."]
        if h and h["qty"]:
            for qty in sorted({1, min(5, h["qty"]), h["qty"]}):
                net, fee = market.sale(s["price"], qty, STOCK_FEE, prior)
                lines.append(f"{qty} шт. • сбор {fee} • итог {net}")
        return await q.answer("\n".join(lines)[:200], show_alert=True)
    if act == "logo":
        return await q.answer(market.toggle(me.id, s["sym"]), show_alert=True)
    if act == "info":
        sym = s["sym"]
        market.visit(me.id, "info", sym)
        await q.answer()
        B = InlineKeyboardButton
        return await show(f"<b>{esc(s['name'])} · {sym}</b>\n\n{esc(market.ABOUT[sym])}\n\n"
                          "Выбери до трёх логотипов для своего профиля. Нажми повторно, чтобы убрать.",
                          InlineKeyboardMarkup([[B("Добавить / убрать логотип", callback_data=f"stk:logo:{sym}")],
                                                [B("К графику", callback_data=f"stk:o:{sym}"),
                                                 B("Все акции", callback_data="stk:m")]]))
    if act in ("o","g"):
        period = int(p[3]) if len(p)==4 and p[3] in ("0","1","2") else 1
        await q.answer()
        if act == "g":
            market.visit(me.id, "period", str(period))
        return await show(_card(s, period), _card_kb(s["sym"], context.bot.username, period))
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
            await q.answer((f"Продано {res[3]} шт.: +{res[0]} {COIN} (комиссия {res[2]}, итог {res[1]:+d})" if ok else res) + __import__("re").sub("<[^>]+>", "", pop_event()), show_alert=not ok)
            if ok:
                from services.xp import quest_hit
                await quest_hit(context.bot, me.id, "stock", q.message.chat_id)
        return await show(_card(find_stock(s["sym"])), _card_kb(s["sym"], context.bot.username))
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
    username = update.get_bot().username
    await update.effective_message.reply_text("Портфель и история доступны в личке.",
        reply_markup=InlineKeyboardMarkup(_personal(username)[:1]))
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
    from services.market_posts import publish
    init_stocks()
    tick_prices()
    await publish(bot, db, CHAT_ID, now(), QUIET_HOURS)
    from handlers.city import city_tick
    await city_tick(bot)
