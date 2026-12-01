# -*- coding: utf-8 -*-
"""Кодовое слово с автоподарками для «Чат-ботов» Telegram Business.
Владелец подключает бота в Настройки → Telegram для бизнеса → Чат-боты, а настраивает здесь, в личке бота:
  «кодовое слово мишка»      — слово, на которое реагировать
  «кодовый подарок 5170...»  — id подарка (список: «подарки телеграм»)
  «кодовый каждый 2»         — дарить каждому N-му написавшему (1 = всем)
  «кодовый подписка @канал»  — дарить только подписанным («кодовый подписка нет» — всем)
  «кодовый вкл» / «кодовый выкл» / «кодовый статус» / «кодовый сброс»
Подарок получает один человек один раз. Подарок оплачивается звёздами с баланса бота: «кодовый пополнить 100» выставит тебе счёт, «кодовый баланс» покажет остаток. (С баланса владельца Telegram пока запретил — пробуем, при отказе платим с баланса бота.)
Настройка проще всего через панель: «кодовые настройки»."""

import json
import logging
import re

from core.helpers import reply
from database.db import db
from database.state import state_get, state_set

log = logging.getLogger("codeword")
KEY = "codeword_cfg"
DEFAULT = {"on": False, "word": "", "gift": "", "every": 1, "channel": "", "seen": 0, "text": "", "own": True}


def cfg():
    try:
        return {**DEFAULT, **json.loads(state_get(KEY) or "{}")}
    except Exception:
        return dict(DEFAULT)


def save(c):
    state_set(KEY, json.dumps(c, ensure_ascii=False))


def _init():
    db.execute("CREATE TABLE IF NOT EXISTS codeword_sent(user_id INTEGER, word TEXT, ts REAL DEFAULT (strftime('%s','now')), "
               "PRIMARY KEY(user_id, word))")


def _kb(c, gifts=None):
    from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M
    rows = [[B("⏸ Выключить" if c["on"] else "▶️ Включить", callback_data="cw:on")],
            [B("🎁 Выбрать подарок", callback_data="cw:gl")],
            [B(("✅ " if c["every"] == n else "") + f"каждый {n}", callback_data=f"cw:ev:{n}") for n in (1, 2, 3, 5, 10)],
            [B("💰 Платить: " + ("с моего баланса ✅" if c["own"] else "с баланса бота"), callback_data="cw:own")]]
    if c["channel"]:
        rows.append([B("🚫 Не проверять подписку", callback_data="cw:nosub")])
    if gifts:
        rows = [[B(f"{(g.sticker.emoji or '🎁')} {g.star_count}⭐", callback_data=f"cw:g:{g.id}")] for g in gifts]
        rows = [[r[0] for r in rows[i:i + 3]] for i in range(0, len(rows), 3)] + [[B("« Назад", callback_data="cw:back")]]
    return M(rows)


def _status(c):
    return (f"🎁 <b>Кодовое слово</b>: {'включено ✅' if c['on'] else 'выключено ⏸'}\n"
            f"Слово: <b>{c['word'] or 'не задано'}</b>\nПодарок: <code>{c['gift'] or 'не выбран'}</code>\n"
            f"Дарить: каждому {c['every']}-му новому написавшему\n"
            f"Подписка: {c['channel'] or 'не проверяется'}\nОплата: {'с твоего баланса' if c['own'] else 'с баланса бота'}\nУже получили: "
            f"{db.execute('SELECT COUNT(*) c FROM codeword_sent WHERE word=?', (c['word'],)).fetchone()['c'] if c['word'] else 0}")


async def handle_codeword_admin(update, context, low, text):
    """Команды владельца в личке бота. True, если обработано."""
    if not (low.startswith("кодов") or low in ("подарки телеграм", "подарки telegram")):
        return False
    _init()
    c = cfg()
    if low in ("подарки телеграм", "подарки telegram"):
        try:
            gifts = (await context.bot.get_available_gifts()).gifts
        except Exception as ex:
            await reply(update, f"Не получилось получить список подарков: {ex}")
            return True
        gifts = sorted(gifts, key=lambda g: g.star_count)[:25]
        await reply(update, "🎁 <b>Подарки Telegram</b> (id → цена в ⭐)\n" + "\n".join(
            f"{(g.sticker.emoji or '🎁')} <code>{g.id}</code> → {g.star_count}⭐" for g in gifts)
            + "\n\nПроще: «кодовые настройки» → кнопка «Выбрать подарок»")
        return True
    m = re.match(r"^кодовое слово\s+(.+)$", low)
    if m:
        c["word"] = m.group(1).strip()
        save(c)
        await reply(update, f"✅ Кодовое слово: <b>{c['word']}</b>\nОстальное настрой кнопками 👇\n\n" + _status(c),
                    reply_markup=_kb(c))
        return True
    m = re.match(r"^кодовый подарок\s+(\d+)$", low)
    if m:
        c["gift"] = m.group(1)
        save(c)
        await reply(update, f"✅ Подарок: <code>{c['gift']}</code>")
        return True
    m = re.match(r"^кодовый каждый\s+(\d+)$", low)
    if m:
        c["every"] = max(1, int(m.group(1)))
        save(c)
        await reply(update, f"✅ Дарим каждому {c['every']}-му")
        return True
    m = re.match(r"^кодовый подписка\s+(\S+)$", text.strip().lower())
    if m:
        ch = m.group(1)
        c["channel"] = "" if ch in ("нет", "выкл") else ch
        save(c)
        await reply(update, "✅ Подписка не проверяется" if not c["channel"] else
                    f"✅ Дарим только подписанным на {c['channel']} (бот должен быть админом канала)")
        return True
    if low in ("кодовый вкл", "кодовый выкл"):
        c["on"] = low.endswith("вкл")
        save(c)
        if c["on"] and (not c["word"] or not c["gift"]):
            await reply(update, "Включено, но нужны слово и подарок.\n\n" + _status(c))
        else:
            await reply(update, _status(c))
        return True
    if low == "кодовый сброс":
        db.execute("DELETE FROM codeword_sent WHERE word=?", (c["word"],))
        c["seen"] = 0
        save(c)
        await reply(update, "✅ Список получивших и счётчик очищены")
        return True
    m = re.match(r"^кодовый пополнить\s+(\d+)$", low)
    if m:
        n = max(1, min(10000, int(m.group(1))))
        from telegram import LabeledPrice
        await context.bot.send_invoice(chat_id=update.effective_chat.id, title="Баланс бота для подарков",
                                       description=f"{n}⭐ на баланс бота: из них оплачиваются подарки по кодовому слову",
                                       payload=f"cwtop:{n}", currency="XTR", provider_token="", prices=[LabeledPrice("Звёзды", n)])
        return True
    if low == "кодовый тест":
        from core.utils import is_owner
        try:
            await context.bot.send_gift(user_id=update.effective_user.id, gift_id=c["gift"] or "0")
            await reply(update, "✅ Подарок отправлен тебе — оплата и выбор подарка работают. Значит, дело в получении сообщений (проверь подключение бота и «кодовый статус»).")
        except Exception as ex:
            await reply(update, f"❌ Подарок не отправился: {ex}")
        return True
    if low == "кодовый баланс":
        fn = getattr(context.bot, "get_my_star_balance", None)
        try:
            b = await fn() if fn else None
            await reply(update, f"⭐ Баланс бота: {b.amount if b else '?'}")
        except Exception as ex:
            await reply(update, f"Не получилось узнать баланс: {ex}")
        return True
    if low in ("кодовый оплата бот", "кодовый оплата я"):
        c["own"] = low.endswith("я")
        save(c)
        await reply(update, "✅ Звёзды списываются " + ("с твоего баланса" if c["own"] else "с баланса бота"))
        return True
    if low in ("кодовый статус", "кодовое слово", "кодовые настройки", "кодовый"):
        await reply(update, _status(c), reply_markup=_kb(c))
        return True
    await reply(update, "Команды: «кодовое слово ...», «подарки телеграм», «кодовый подарок id», «кодовый каждый N», "
                        "«кодовый подписка @канал/нет», «кодовый пополнить N», «кодовый баланс», «кодовый тест», «кодовый вкл/выкл», «кодовый статус», «кодовый сброс»")
    return True


async def _pay_from_owner(bot, conn_id, gift_id):
    """Переводит с баланса владельца (Business) на баланс бота цену подарка."""
    gifts = (await bot.get_available_gifts()).gifts
    price = next((g.star_count for g in gifts if g.id == gift_id), 0)
    if not price:
        return
    fn = getattr(bot, "transfer_business_account_stars", None)
    if fn:
        await fn(business_connection_id=conn_id, star_count=price)
    else:
        await bot.do_api_request("transferBusinessAccountStars", api_kwargs={"business_connection_id": conn_id, "star_count": price})


async def on_cw_btn(update, context):
    q = update.callback_query
    from core.utils import is_owner
    if not is_owner(q.from_user):
        await q.answer("Только для владельца", show_alert=True)
        return
    c = cfg()
    a = q.data.split(":", 2)[1:]
    gifts = None
    if a[0] == "on":
        c["on"] = not c["on"]
    elif a[0] == "own":
        c["own"] = not c["own"]
    elif a[0] == "nosub":
        c["channel"] = ""
    elif a[0] == "ev":
        c["every"] = int(a[1])
    elif a[0] == "g":
        c["gift"] = a[1]
    elif a[0] == "gl":
        try:
            gifts = sorted((await context.bot.get_available_gifts()).gifts, key=lambda g: g.star_count)[:15]
        except Exception as ex:
            await q.answer(f"Не вышло: {ex}"[:150], show_alert=True)
            return
    save(c)
    _init()
    try:
        await q.edit_message_text(("Выбери подарок 👇" if gifts else _status(c)), parse_mode="HTML",
                                  reply_markup=_kb(c, gifts))
    except Exception:
        pass
    await q.answer("Готово" if not gifts else None)


async def _dbg(context, text):
    """Короткое сообщение владельцу в личку (диагностика)."""
    try:
        from config import OWNER_ID
        oid = str(OWNER_ID) if str(OWNER_ID).isdigit() else (state_get("owner_id") or "")
        if str(oid).isdigit():
            await context.bot.send_message(int(oid), text)
    except Exception:
        pass


async def on_business_message(update, context):
    """Сообщение в личке владельца (через Telegram Business). Реагирует на кодовое слово."""
    bm = getattr(update, "business_message", None)
    if not bm or not bm.text or not bm.from_user or bm.from_user.is_bot:
        return
    log.info("business_message from %s: %r", bm.from_user.id, bm.text[:40])
    c = cfg()
    if c["word"] and c["word"] in bm.text.lower():
        await _dbg(context, f"👀 Слово «{c['word']}» от {bm.from_user.full_name} ({bm.from_user.id}). "
                            f"{'Включено' if c['on'] else 'ВЫКЛЮЧЕНО'}, подарок: {c['gift'] or 'не выбран'}")
    if not c["on"] or not c["word"] or not c["gift"]:
        return
    if c["word"] not in bm.text.lower():
        return
    uid = bm.from_user.id
    from core.utils import is_owner
    if is_owner(bm.from_user):
        return
    _init()
    if db.execute("SELECT 1 FROM codeword_sent WHERE user_id=? AND word=?", (uid, c["word"])).fetchone():
        return
    if c["channel"]:
        try:
            m = await context.bot.get_chat_member(c["channel"], uid)
            if str(getattr(m.status, 'value', m.status)) not in ('member', 'administrator', 'creator'):
                return
        except Exception as ex:
            log.warning("codeword sub check: %r", ex)
            return
    c["seen"] += 1
    save(c)
    if c["seen"] % max(1, c["every"]) != 0:
        return
    try:
        if c["own"]:
            try:
                await _pay_from_owner(context.bot, bm.business_connection_id, c["gift"])
            except Exception as ex:          # Telegram пока ограничил бизнес-ботам звёзды — платим с баланса бота
                log.warning("business stars transfer failed: %r", ex)
        await context.bot.send_gift(user_id=uid, gift_id=c["gift"], text=c.get("text") or None)
        db.execute("INSERT OR IGNORE INTO codeword_sent(user_id, word) VALUES(?,?)", (uid, c["word"]))
        db.commit()
        try:
            await context.bot.send_message(business_connection_id=bm.business_connection_id, chat_id=bm.chat.id,
                                           text="🎁 Лови подарок!")
        except Exception:
            pass
    except Exception as ex:
        log.error("codeword gift failed: %r", ex)
        try:
            from config import OWNER_ID as O
            await context.bot.send_message(O, f"⚠️ Не получилось отправить подарок пользователю {uid}: {ex}")
        except Exception:
            pass
