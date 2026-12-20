# -*- coding: utf-8 -*-
"""Отношения: предложение, ответы, дети, обиды, кнопки и ежедневное содержание."""

import random
import re
import time
from core.emoji_scope import themed
from types import SimpleNamespace

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from telegram.error import BadRequest, EndPointNotFound
from services.pair_history import FILTERS, page as history_page
from config import CHAT_ID, HTML, ALLOWED
from core.helpers import reply, target_user
from core.logger import log
from core.utils import disp, esc, fmt_when, link, today, touch, urow
from database.db import db
from database.state import state_del, state_get, state_set
from handlers.dates_gifts import date_kb
from handlers.houses_pets import life_houses, life_pet_shop
from services.certificate import send_certificate
from services.economy import coins_of, give_coins
from services.jobs import HOUSES
from services.media import send_with_pic
from services.relations import ACCEPT, DATE_WORDS, DAUGHTERS, DECLINE, DIVORCE_COST, KIDS_MAX, KID_COST, LEAVE, LIST_WORDS, PROPOSE, REL_ASK_SEC, REL_START, REL_TXT_ACCEPT, REL_TXT_DECLINE, REL_TXT_PROPOSE, SONS, SPARK_RATE, STATUS_OTHER, STATUS_SELF, TOPPAIRS, delete_pair, ea, fmt_dur, kids_of, offended_block, pair_by_id, pair_of, partner_of, spark_add, spark_level, uname, upkeep


def pair_profile_text(row, uid, own=True):
    p = partner_of(row, uid)
    kids = kids_of(row["id"])
    me_r, p_r = urow(uid), urow(p)
    hs = [HOUSES[r["house"]][0] for r in (me_r, p_r) if r and r["house"] in HOUSES]
    pets = db.execute("SELECT * FROM pets WHERE owner IN (?,?)", (uid, p)).fetchall()
    title = "Ваши отношения" if own else "Отношения"
    lines = [f"💗 <b>{title}</b>\n",
             f"{link(uid, uname(uid))} × {link(p, uname(p))}",
             f"Вместе · <b>{fmt_dur(time.time() - row['since'])}</b>"]
    if row["married_at"]:
        lines.append(f"💍 В браке с {fmt_when(row['married_at'])}")
    amount = f"{row['love']:,}".replace(",", " ")
    lines.extend([f"\n🔥 Искры · <b>{amount}</b>",
                  f"Уровень отношений · <b>{spark_level(row['love'])}</b>",
                  f"Ежедневный расход · <b>{upkeep(row)} искр</b>",
                  f"\n🏠 Дом · {esc(hs[0]) if hs else 'Пока нет'}",
                  f"Дети · {len(kids)}", f"Питомцы · {len(pets)}"])
    if row["offended"]:
        lines.append(f"🙁 {esc(uname(row['offended']))} обиделся(ась)")
    return "\n".join(lines)


async def _action_card(update, row, uid, expanded=True, edit=False):
    from services.pair_actions import counts
    from services.pair_table import render
    pid = row["id"]
    members = [uid, partner_of(row, uid)]
    people = [urow(i) for i in members]
    homes = [HOUSES[p["house"]][0] for p in people if p and p["house"] in HOUSES]
    names = "  +  ".join(" ".join(uname(i).split())[:20] for i in members)
    rich, plain = render(names, fmt_dur(time.time()-row["since"]), homes[0] if homes else "Пока нет",
            str(row["love"]), counts(pid), pid, uid, expanded)
    B = InlineKeyboardButton
    buttons = [[B("Свернуть" if expanded else "✨ Действия",
                  callback_data=f"rel:table:{pid}:{int(not expanded)}:{uid}"),
                B("Обновить", callback_data=f"rel:table:{pid}:{int(expanded)}:{uid}")],
               [B("Меню пары", callback_data=f"rel:profile:{pid}:{uid}"),
                B("История искр", callback_data=f"rel:history:{pid}:{uid}")]]
    kb = InlineKeyboardMarkup(buttons)
    msg = update.effective_message
    edit = edit and not msg.photo
    payload = {"chat_id": msg.chat.id, "rich_message": {"html": rich}}
    if edit:
        payload["message_id"] = msg.message_id
    else:
        payload["reply_parameters"] = {"message_id": msg.message_id, "allow_sending_without_reply": True}
        if msg.is_topic_message:
            payload["message_thread_id"] = msg.message_thread_id
    try:
        # PTB 22 may not have a public send_rich_message wrapper.
        return await msg.get_bot().do_api_request("editMessageText" if edit else "sendRichMessage", payload)
    except (BadRequest, EndPointNotFound) as exc:
        if "not modified" in str(exc).lower():
            return
        log.warning("Таблица пары недоступна, отправляем текст (%s)", type(exc).__name__)
    if edit:
        try:
            return await update.callback_query.edit_message_text(plain, parse_mode=HTML, reply_markup=kb)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                raise
            return
    return await reply(update, plain, reply_markup=kb)


def pair_kb(uid, pid):
    def btn(title, kind):
        return InlineKeyboardButton(title, callback_data=f"rel:{kind}:{pid}:{uid}")
    return InlineKeyboardMarkup([
        [btn("✨ Действия", "open"), btn("Свидание", "date")],
        [btn("Семья", "family"), btn("Дом", "house")],
        [btn("История искр", "history")]])


def family_info(row, uid):
    pid = row["id"]
    kids = kids_of(pid)
    sons = sum(k["gender"] == "м" for k in kids)
    pets = db.execute("SELECT name FROM pets WHERE owner IN (?,?)", (row["a"],row["b"]))
    names = ", ".join(esc(p["name"]) for p in pets) or "Пока нет"
    text = (f"💗 <b>Семья · пара №{pid}</b>\n\nСыновья · {sons}\nДочери · {len(kids)-sons}"
            f"\nПитомцы · {names}\n\nСовместные действия · {row['actions'] or 0}")
    def btn(label, key):
        return InlineKeyboardButton(label, callback_data=f"rel:menu:{key}:{uid}")
    return text, InlineKeyboardMarkup([
        [btn("Дети", "kids"),btn("Питомцы", "pets")],
        [btn("Купить искры", "buy")],
        [InlineKeyboardButton("Моя пара", callback_data=f"rel:profile:{pid}:{uid}")]])


def date_prompt(row, uid):
    if offended_block(uid, partner_of(row, uid)):
        return "Сейчас свидание недоступно. Сначала помиритесь.", None
    if row["date_day"] == today():
        return "Сегодня вы уже были на свидании. Следующее доступно завтра.", None
    return "🌹 <b>Свидание</b>\n\nКуда пойдёте? Платит тот, кто выбирает место.", date_kb(uid)


@themed("love")
async def rel_answer(bot, chat_id, me_id, accept, reply_to=None, token=None):
    """Ответ на предложение отношений (слова или кнопки). True, если предложение было."""
    pr = db.execute("SELECT * FROM proposals WHERE to_id=?", (me_id,)).fetchone()
    if not pr:
        return False
    if token is not None and int(pr["created"]) != token:
        return False                            # кнопка от старого предложения
    db.execute("DELETE FROM proposals WHERE to_id=?", (me_id,))
    db.commit()
    a = pr["from_id"]

    async def out(text, pic=None):
        await send_with_pic(bot, chat_id, text, ["отн:" + pic] if pic else [], reply_to=reply_to)

    if time.time() - pr["created"] > REL_ASK_SEC:
        await out("Время на ответ вышло. Предложение отменено.")
        return True
    if not accept:
        await out(random.choice(REL_TXT_DECLINE).format(a=link(a, uname(a)), b=link(me_id, uname(me_id)),
                                                         ea=ea(me_id)))
    elif pair_of(a) or pair_of(me_id):
        await out("Кто-то из вас уже в отношениях.")
    else:
        cur = db.execute("INSERT INTO pairs(a,b,love,since,last_action) VALUES(?,?,?,?,?)",
                         (a, me_id, REL_START, time.time(), time.time()))
        db.execute("INSERT INTO spark_log(pair_id,delta,reason,who,ts,bal) VALUES(?,?,?,?,?,?)",
                   (cur.lastrowid, REL_START, "начало отношений", "", time.time(), REL_START))
        db.commit()
        pair = pair_of(me_id)
        pid = pair["id"]
        txt = (REL_TXT_ACCEPT[0].format(a=link(a, uname(a)), b=link(me_id, uname(me_id))) +
               f"\n\n🔥 Начальный баланс · <b>{REL_START} искр</b>\n\n"
               "Ходите на свидания и обнимайтесь, чтобы пополнять запас искр.")
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("Наши отношения", callback_data=f"rel:shared:{pid}:profile"),
            InlineKeyboardButton("Свидание", callback_data=f"rel:shared:{pid}:date")]])
        if not await send_certificate(bot, chat_id, pair, False, reply_to, caption=txt, markup=kb):
            await send_with_pic(bot, chat_id, txt, ["отн:пара"], reply_to=reply_to, markup=kb)
    return True


@themed("love")
async def rel_leave_ask(update, context):
    me = update.effective_user
    row = pair_of(me.id)
    if not row:
        return False
    p = partner_of(row, me.id)
    married = int(bool(row["married_at"]))
    cost = f"\n\nСтоимость развода · <b>{DIVORCE_COST} славКоин</b>" if married else ""
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("Расстаться", callback_data=f"rel:leave:{row['id']}:{married}:{me.id}"),
        InlineKeyboardButton("Отмена", callback_data=f"rel:cancel:{me.id}")]])
    text = (f"💔 <b>Завершить отношения?</b>\n\nТы собираешься расстаться с {link(p, uname(p))}.\n\n"
            "После расставания вы потеряете все искры и детей. Средства семейного счёта разделятся поровну."
            + cost + "\n\n<b>Восстановить отношения будет невозможно.</b>")
    await send_with_pic(context.bot, update.effective_chat.id, text, [],
                        reply_to=update.effective_message.message_id, markup=kb)
    return True


@themed("love")
async def rel_leave_do(bot, chat_id, uid, reply_to=None, expected=None):
    row = pair_of(uid)
    if not row or (expected and expected != (str(row["id"]), str(int(bool(row["married_at"]))))):
        return False
    p = partner_of(row, uid)
    married = bool(row["married_at"])
    if married:
        if coins_of(uid) < DIVORCE_COST:
            await send_with_pic(bot, chat_id, f"Развод стоит {DIVORCE_COST} славКоин, а у тебя {coins_of(uid)}.", [],
                                reply_to=reply_to)
            return True
        give_coins(uid, -DIVORCE_COST)
    delete_pair(row["id"])
    await send_with_pic(bot, chat_id,
                        f"💔 {link(p, uname(p))}, к сожалению, {link(uid, uname(uid))} решил{ea(uid)} "
                        f"расторгнуть ваши отношения" + (f" (−{DIVORCE_COST} славКоин)." if married else "."),
                        ["отн:развод" if married else "отн:расставание"], reply_to=reply_to,
                        api_cat="cry")
    return True


@themed("love")
async def rel_offend(update, context):
    me = update.effective_user
    row = pair_of(me.id)
    if not row:
        return False
    p = partner_of(row, me.id)
    if row["offended"] == me.id:
        db.execute("UPDATE pairs SET offended=0 WHERE id=?", (row["id"],))
        db.commit()
        txt = f"😊 {link(p, uname(p))}, твоя половинка больше не обижается. Все действия снова доступны!"
    elif row["offended"]:
        txt = "🙁 Ваша половинка уже обижена на вас, сначала помиритесь."
    else:
        db.execute("UPDATE pairs SET offended=? WHERE id=?", (me.id, row["id"]))
        db.commit()
        txt = (f"🙁 {link(p, uname(p))}, твоя половинка обиделась. Все действия будут временно заблокированы, "
               f"пока она не передумает.\n💭 {link(me.id, disp(me))}, чтобы перестать обижаться, "
               f"введите эту команду ещё раз.")
    await send_with_pic(context.bot, update.effective_chat.id, txt, ["отн:обида"],
                        reply_to=update.effective_message.message_id)
    return True


@themed("love")
async def rel_kid_ask(update, context):
    me = update.effective_user
    row = pair_of(me.id)
    if not row or not row["married_at"]:
        return await reply(update, "Дети бывают только в браке 💍. Сначала «предложить брак».")
    if len(kids_of(row["id"])) >= KIDS_MAX:
        return await reply(update, f"В семье уже {KIDS_MAX} детей, это максимум 👨‍👩‍👧‍👦")
    if row["love"] < KID_COST + 100:
        return await reply(update, f"Ребёнок стоит {KID_COST} искр, а в запасе должно остаться ещё 100. "
                                   f"Сейчас у пары {row['love']}. Пополни запас искр.")
    p = partner_of(row, me.id)
    state_set(f"kidreq:{p}", f"{me.id}:{time.time()}")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("👶 Да", callback_data=f"rel:kidyes:{p}"),
                                InlineKeyboardButton("Нет", callback_data=f"rel:kidno:{p}")]])
    await send_with_pic(context.bot, update.effective_chat.id,
                        f"👶 {link(me.id, disp(me))} мечтает о ребёнке! {link(p, uname(p))}, вы согласны? "
                        f"(2 минуты, стоит {KID_COST} искр)", [], reply_to=update.effective_message.message_id,
                        markup=kb)


@themed("love")
async def rel_kid_born(bot, chat_id, uid, reply_to=None):
    row = pair_of(uid)
    req = state_get(f"kidreq:{uid}")
    state_del(f"kidreq:{uid}")
    if not row or not req or time.time() - float(req.split(":")[1]) > REL_ASK_SEC:
        return "Время вышло или запрос уже не актуален."
    if not row["married_at"] or len(kids_of(row["id"])) >= KIDS_MAX or row["love"] < KID_COST + 100:
        return "Сейчас это невозможно."
    g = random.choice(["м", "ж"])
    name = random.choice(SONS if g == "м" else DAUGHTERS)
    db.execute("INSERT INTO kids(pair_id,name,gender,born) VALUES(?,?,?,?)", (row["id"], name, g, time.time()))
    db.commit()
    spark_add(row["id"], -KID_COST, "рождение ребёнка", uname(uid))
    a, b = row["a"], row["b"]
    await send_with_pic(bot, chat_id,
                        f"👶🎉 В семье пополнение! У {link(a, uname(a))} и {link(b, uname(b))} "
                        f"родил{'ся сын' if g == 'м' else 'ась дочь'}: <b>{esc(name)}</b>\n"
                        f"Переименовать: «назвать ребёнка Имя». Расход искр вырос на 10%.",
                        ["отн:ребёнок"], reply_to=reply_to, api_cat="happy")
    return None


@themed("love")
async def rel_kids_list(update, context):
    row = pair_of(update.effective_user.id)
    kids = kids_of(row["id"]) if row else []
    if not kids:
        return await reply(update, "Детей пока нет. В браке: «завести ребёнка» 👶")
    lines = ["👨‍👩‍👧‍👦 <b>Дети</b>"]
    for k in kids:
        lines.append(f"{'👦' if k['gender'] == 'м' else '👧'} {esc(k['name'])}, {fmt_dur(time.time() - k['born'])}")
    await reply(update, "\n".join(lines))


@themed("love")
async def rel_kid_rename(update, context, new):
    row = pair_of(update.effective_user.id)
    kids = kids_of(row["id"]) if row else []
    new = new.strip()[:20]
    if not kids:
        return await reply(update, "У вас нет детей.")
    if not new:
        return await reply(update, "Напиши имя: «назвать ребёнка Артём»")
    db.execute("UPDATE kids SET name=? WHERE id=?", (new, kids[-1]["id"]))
    db.commit()
    await reply(update, f"✏️ Теперь младшего зовут <b>{esc(new)}</b>")


async def _show_history(update, row, uid, mode="all", cursor=0, edit=False):
    text, newer, older = history_page(row, mode, cursor)
    pid = row["id"]

    def button(label, key, anchor=0):
        return InlineKeyboardButton(label, callback_data=f"rel:log:{pid}:{key}:{anchor}:{uid}")

    filters = [button(("✓ " if key == mode else "") + label, key)
               for key, label in FILTERS.items()]
    nav = [button("Обновить", mode)]
    if newer:
        nav.insert(0, button("‹ Новее", mode, newer))
    if older:
        nav.append(button("Старее ›", mode, older))
    back = InlineKeyboardButton("К действиям", callback_data=f"rel:open:{pid}:{uid}")
    kb = InlineKeyboardMarkup([filters, nav, [back]])
    if not edit:
        return await reply(update, text, reply_markup=kb)
    try:
        return await update.callback_query.edit_message_text(text, parse_mode=HTML, reply_markup=kb)
    except BadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


def top_text(cat):
    if cat == "act":
        rows = db.execute("SELECT * FROM pairs ORDER BY actions DESC LIMIT 10").fetchall()
        val = lambda r: f"{r['actions'] or 0} действий"
        title = "🔄 Общая активность"
    elif cat == "sp":
        rows = db.execute("SELECT * FROM pairs ORDER BY love DESC LIMIT 10").fetchall()
        val = lambda r: f"{r['love']} 🔥"
        title = "🔥 Искры"
    else:
        rows = db.execute("SELECT * FROM pairs ORDER BY since ASC LIMIT 10").fetchall()
        val = lambda r: fmt_dur(time.time() - r["since"])
        title = "⏳ Длительность"
    if not rows:
        return "Пока нет ни одной пары 💔"
    return f"🏆 <b>Топ по «{title}»</b>\n\n" + "\n".join(
        f"{i}. {esc(uname(r['a']))} + {esc(uname(r['b']))} · {val(r)}" for i, r in enumerate(rows, 1))


def top_kb(uid):
    B = InlineKeyboardButton
    return InlineKeyboardMarkup([[B("🔄 Общая активность", callback_data=f"rel:top:act:{uid}")],
                                 [B("🔥 Искры", callback_data=f"rel:top:sp:{uid}")],
                                 [B("⏳ Длительность", callback_data=f"rel:top:dur:{uid}")]])


@themed("love")
async def handle_relation(update, context, low):
    clean = re.sub(r"[!.?,]+$", "", low).strip()
    if clean in ("история искр", "отн история"):
        uid = update.effective_user.id
        if update.effective_chat.id not in ALLOWED:
            return False
        row = pair_of(uid)
        if row:
            await _show_history(update, row, uid)
        else:
            await reply(update, "История искр появится, когда у тебя будет пара.")
        return True
    if clean in ("отн", "отн действия", "действия пары"):
        uid = update.effective_user.id
        row = pair_of(uid)
        if row:
            await _action_card(update, row, uid)
            return True
        clean = "моя пара"
    if not (clean in PROPOSE or clean in ACCEPT or clean in DECLINE or clean in LEAVE
            or clean in STATUS_SELF or clean in STATUS_OTHER or clean in DATE_WORDS
            or clean in TOPPAIRS or clean in LIST_WORDS):
        return False
    msg, me, chat = update.effective_message, update.effective_user, update.effective_chat
    bot = context.bot

    async def say(text, pic=None, markup=None):
        await send_with_pic(bot, chat.id, text, ["отн:" + pic] if pic else [], reply_to=msg.message_id,
                            markup=markup)

    if clean in PROPOSE:
        other = target_user(update)
        if not other or other.id == me.id:
            await say("Ответь на сообщение участника командой <code>предложить отношения</code>.")
        elif pair_of(me.id):
            await say("Ты уже в отношениях. Сначала «расстаться».")
        elif pair_of(other.id):
            await say(f"У {esc(disp(other))} уже есть пара.")
        else:
            touch(other)
            ts = int(time.time())
            db.execute("INSERT OR REPLACE INTO proposals(to_id,from_id,created,msg_id) VALUES(?,?,?,?)",
                       (other.id, me.id, ts, msg.message_id))
            db.commit()
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("💗 Принять", callback_data=f"rel:yes:{ts}:{other.id}"),
                                        InlineKeyboardButton("Отказаться", callback_data=f"rel:no:{ts}:{other.id}")]])
            await say(random.choice(REL_TXT_PROPOSE).format(a=link(me.id, disp(me)),
                                                            b=link(other.id, disp(other))),
                      "предложение", kb)
        return True

    if clean in ACCEPT or clean in DECLINE:
        return await rel_answer(bot, chat.id, me.id, clean in ACCEPT, msg.message_id)

    if clean in LEAVE:
        return await rel_leave_ask(update, context)

    if clean in STATUS_SELF or clean in STATUS_OTHER:
        u = target_user(update) if clean in STATUS_OTHER else None
        if clean in STATUS_OTHER and not u:
            return False
        u = u or me
        row = pair_of(u.id)
        if not row:
            await say("💌 <b>У тебя пока нет пары</b>\n\nЧтобы начать отношения, ответь на сообщение участника командой <code>предложить отношения</code>."
                      if u.id == me.id else f"У {esc(disp(u))} нет пары.")
        else:
            await say(pair_profile_text(row, u.id, own=u.id == me.id), None, pair_kb(u.id, row["id"]) if u.id == me.id else None)
        return True

    if clean in DATE_WORDS:
        row = pair_of(me.id)
        if not row:
            return False
        text, kb = date_prompt(row, me.id)
        await say(text, None, kb)
        return True

    if clean in LIST_WORDS:
        rows = db.execute("SELECT * FROM pairs ORDER BY since LIMIT 30").fetchall()
        if not rows:
            await say("Пока нет ни одной пары 💔")
        else:
            await say("💞 <b>Пары чата</b>\n" + "\n".join(
                f"{i}. {'💍' if r['married_at'] else '❤️'} {esc(uname(r['a']))} + {esc(uname(r['b']))} "
                f"({fmt_dur(time.time() - r['since'])})" for i, r in enumerate(rows, 1)))
        return True

    await say("📊 Выбери категорию рейтинга пар.", None, top_kb(me.id))
    return True


@themed("love")
async def on_rel_btn(update, context):
    q = update.callback_query
    p = (q.data or "").split(":")
    if len(p) < 3 or p[0] != "rel":
        return await q.answer()
    kind = p[1]
    uid = int(p[-1]) if p[-1].isdigit() else 0
    if kind == "shared":
        uid = q.from_user.id
        if len(p) != 4 or p[3] not in ("profile", "date"):
            return await q.answer()
        kind = p[3]
    if q.from_user.id != uid:
        return await q.answer("Это кнопка для другого человека 🙂", show_alert=True)
    chat = q.message.chat.id
    mid = q.message.message_id
    bot = context.bot
    shim = SimpleNamespace(effective_user=q.from_user, effective_chat=q.message.chat,
                                 effective_message=q.message)

    async def drop_markup():
        try:
            await q.edit_message_reply_markup(None)
        except Exception:
            pass

    if kind in ("yes", "no"):
        touch(q.from_user)
        tok = int(p[2]) if len(p) == 4 and p[2].isdigit() else -1
        pr = db.execute("SELECT created FROM proposals WHERE to_id=?", (uid,)).fetchone()
        if not pr or int(pr["created"]) != tok:
            return await q.answer("Предложение уже неактуально")
        await q.answer()
        await rel_answer(bot, chat, uid, kind == "yes", mid, tok)
        return await drop_markup()
    if kind == "leave":
        row = pair_of(uid)
        if (chat not in ALLOWED or len(p) != 5 or not row or str(row["id"]) != p[2]
                or str(int(bool(row["married_at"]))) != p[3]):
            return await q.answer("Подтверждение устарело. Напиши «расстаться» заново.", show_alert=True)
        await q.answer()
        await drop_markup()
        return await rel_leave_do(bot, chat, uid, mid, expected=(p[2],p[3]))
    if kind == "cancel":
        await q.answer("Отменено")
        return await drop_markup()
    if kind in ("kidyes", "kidno"):
        await drop_markup()
        if kind == "kidno":
            state_del(f"kidreq:{uid}")
            return await q.answer("Отказано")
        err = await rel_kid_born(bot, chat, uid, mid)
        return await q.answer(err or "Поздравляем!", show_alert=bool(err))
    if kind == "top":
        await q.answer()
        try:
            await q.edit_message_text(top_text(p[2]), parse_mode=HTML,
                                      reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(
                                          "< Назад", callback_data=f"rel:topback:{uid}")]]))
        except Exception:
            pass
        return
    if kind == "topback":
        await q.answer()
        try:
            await q.edit_message_text("📊 Выбери категорию рейтинга пар.", reply_markup=top_kb(uid))
        except Exception:
            pass
        return
    row = pair_of(uid)
    if not row:
        return await q.answer("У тебя нет пары", show_alert=True)
    if kind == "log":
        if (chat not in ALLOWED or len(p) != 6 or p[2] != str(row["id"])
                or p[3] not in FILTERS or not re.fullmatch(r"-?[0-9]{1,19}", p[4])
                or abs(int(p[4])) >= 2**63):
            return await q.answer("Открой историю заново через «отн».", show_alert=True)
        await q.answer()
        return await _show_history(update, row, uid, p[3], int(p[4]), edit=True)
    if kind in ("open", "table", "profile", "history", "refresh", "family", "house", "date"):
        if (chat not in ALLOWED or len(p) != (5 if kind=="table" else 4)
                or p[2] != str(row["id"])):
            return await q.answer("Открой актуальную карточку командой «отн».", show_alert=True)
        await q.answer()
        if kind == "date":
            text, kb = date_prompt(row, uid)
            return await reply(update, text, reply_markup=kb)
        if kind == "family":
            text, kb = family_info(row, uid)
            return await reply(update, text, reply_markup=kb)
        if kind == "house":
            return await life_houses(shim, context)
        if kind == "history":
            return await _show_history(update, row, uid)
        if kind == "profile":
            return await reply(update, pair_profile_text(row, uid), reply_markup=pair_kb(uid, row["id"]))
        return await _action_card(update, row, uid, kind != "table" or p[3] == "1", kind in ("table", "refresh"))
    if kind == "menu":
        what = p[2]
        await q.answer()
        if what == "buy":
            B = InlineKeyboardButton
            kb = InlineKeyboardMarkup([[B(f"{c} славКоин → {c * SPARK_RATE} искр", callback_data=f"rel:buy2:{c}:{uid}")]
                                       for c in (50, 200, 500)])
            return await send_with_pic(bot, chat, f"💰 Купить искры. Курс: 1 славКоин = {SPARK_RATE} искр. "
                                                  f"У тебя {coins_of(uid)} славКоин", [], reply_to=mid, markup=kb)
        if what == "house":
            return await life_houses(shim, context)
        if what == "pets":
            return await life_pet_shop(shim, context)
        if what == "kids":
            return await rel_kids_list(shim, context)
        if what == "hist":
            return await _show_history(update, row, uid)
        return
    if kind == "buy2":
        c = int(p[2])
        if c not in (50, 200, 500):
            return await q.answer()
        if coins_of(uid) < c:
            return await q.answer(f"Не хватает славКоинов: нужно {c}, у тебя {coins_of(uid)}", show_alert=True)
        give_coins(uid, -c)
        new = spark_add(row["id"], c * SPARK_RATE, "покупка искр", uname(uid))
        await q.answer("Готово")
        await drop_markup()
        return await send_with_pic(bot, chat, f"💰 {link(uid, uname(uid))} купил(а) {c * SPARK_RATE} искр "
                                              f"за {c} славКоин. Всего искр: {new}", [], reply_to=mid)
    await q.answer()


@themed("love")
async def rel_daily(bot):
    """Раз в сутки: списываем содержание пар. Данные читаются заново и меняются без пауз между чтением и записью."""
    d = today()
    for pid in [r["id"] for r in db.execute("SELECT id FROM pairs").fetchall()]:
        try:
            row = pair_by_id(pid)
            if not row or (row["maint_day"] or "") == d:
                continue                                    # пары нет или сегодня уже обслужена
            up = upkeep(row)
            a, b = row["a"], row["b"]
            names = f"{link(a, uname(a))} и {link(b, uname(b))}"
            if row["love"] - up <= 0 and not row["married_at"]:
                dur = fmt_dur(time.time() - row["since"])
                delete_pair(pid)
                await send_with_pic(bot, CHAT_ID,
                                    f"💔 Отношения между {names}, длившиеся {dur}, были завершены: "
                                    f"искры закончились.", ["отн:расставание"])
                continue
            # одна короткая операция: относительное списание + отметка «обслужена»
            db.execute("UPDATE pairs SET love=CASE WHEN love-?<=0 THEN 10 ELSE love-? END, maint_day=? WHERE id=?",
                       (up, up, d, pid))
            fresh = pair_by_id(pid)
            db.execute("INSERT INTO spark_log(pair_id,delta,reason,who,ts,bal) VALUES(?,?,?,?,?,?)",
                       (pid, fresh["love"] - row["love"], "ежедневное содержание", "", time.time(), fresh["love"]))
            db.commit()
            new = fresh["love"]
            nxt = upkeep(fresh)
            if new < nxt and not fresh["married_at"]:
                await send_with_pic(
                    bot, CHAT_ID,
                    f"🚨 Отношения между {names} на грани распада! Осталось {new} искр, а для содержания "
                    f"нужно {nxt}. Пополни запас искр («моя пара», кнопка «Купить искры» или "
                    f"«поцеловать», «свидание»), иначе отношения будут разрушены!", ["отн:скучаю"])
        except Exception:
            log.exception("rel_daily")
