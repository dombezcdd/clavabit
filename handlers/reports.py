# -*- coding: utf-8 -*-
"""Жалобы. Карточка доступна только в личной переписке с модератором."""

import asyncio
import re
import time

from telegram import ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError

from config import ALLOWED, HTML, NOPREV, OWNER_ID
from core.antispam import cooldown
from core.ranks import can_act_on, has_rank, in_chat, rank_of, rank_of_id, required_rank
from core.utils import disp, esc, is_owner, link
from database.db import db
from database.state import state_get


def _msg_link(chat_id, msg_id):
    s = str(chat_id)
    return f"https://t.me/c/{s[4:]}/{msg_id}" if s.startswith("-100") else ""


async def _source(bot, url):
    """Ссылка определяет чат и сообщение, но не подтверждает личность автора."""
    match = re.fullmatch(r"https://t\.me/(?:c/([1-9]\d{0,14})|([a-zA-Z0-9_]{4,32}))/"
                         r"(?:\d{1,10}/)?([1-9]\d{0,9})(?:\?single)?", url)
    if not match:
        return None
    private_id, username, mid = match.groups()
    if private_id:
        cid = int("-100" + private_id)
        if cid in ALLOWED:
            return cid, int(mid)
    else:
        for cid in ALLOWED:
            try:
                chat = await bot.get_chat(cid)
            except TelegramError:
                continue
            if (chat.username or "").casefold() == username.casefold():
                return cid, int(mid)
    return None


async def _notify(bot, uid, text):
    try:
        await bot.send_message(uid, text, protect_content=True)
    except TelegramError:
        pass  # Никогда не дублируем личное уведомление в группе.


def _moderators():
    owner = OWNER_ID or state_get("owner_id") or ""
    ids = {int(owner)} if str(owner).isdigit() and int(owner) > 0 else set()
    rows = db.execute("SELECT user_id FROM users WHERE arank>=? ORDER BY arank DESC LIMIT 30",
                      (max(1, required_rank("мут")),))
    ids.update(r["user_id"] for r in rows if r["user_id"] > 0)
    return ids


async def _deliver(bot, cid, uid, text, kb):
    if not await in_chat(bot, cid, uid):
        return False
    try:
        await bot.send_message(uid, text, parse_mode=HTML, reply_markup=kb,
                               link_preview_options=NOPREV, protect_content=True)
        return True
    except TelegramError:
        return False


async def cmd_report(update, context):
    msg, me = update.message, update.effective_user
    if not msg or not me or me.is_bot or msg.sender_chat or msg.business_connection_id:
        return
    args = list(context.args or [])
    private = msg.chat.type == "private"
    if not private:
        if msg.chat.id not in ALLOWED:
            return
        try:
            await msg.delete()
        except TelegramError:
            pass
    if private:
        source = await _source(context.bot, args.pop(0)) if args else None
        if not source or not await in_chat(context.bot, source[0], me.id):
            return await _notify(context.bot, me.id,
                                 "Отправь /report и ссылку на сообщение из своего чата, затем причину.")
        cid, mid = source
        target = None
    else:
        tm = msg.reply_to_message
        if not tm or not tm.from_user or tm.sender_chat or tm.chat.id != msg.chat.id:
            return await _notify(context.bot, me.id, "Ответь на сообщение участника или пришли /report со ссылкой.")
        target = tm.from_user
        if target.is_bot or target.id == me.id or rank_of_id(target.id) > 0 or is_owner(target):
            return await _notify(context.bot, me.id, "На это сообщение жалоба недоступна.")
        cid, mid = msg.chat.id, tm.message_id
    if not cooldown(("report", me.id), 60):
        return await _notify(context.bot, me.id, "Подожди минуту перед следующей жалобой.")
    reason = " ".join(args).strip()[:200]
    # Автор обращения и текст причины не нужны для обработки кнопок.
    cur = db.execute("INSERT INTO reports(chat_id,target_id,target_name,msg_id,created,status) "
                     "VALUES(?,?,?,?,?,'open')",
                     (cid, target.id if target else None, disp(target) if target else None, mid, time.time()))
    db.commit()
    rid = cur.lastrowid
    url = _msg_link(cid, mid)
    text = f"🚨 <b>Жалоба #{rid}</b> · чат <code>{cid}</code>\n"
    if target:
        text += f"На: {link(target.id, disp(target))}\n"
    else:
        text += "Проверь сообщение по ссылке. Автор автоматически не определён.\n"
    text += f"Причина: {esc(reason or 'не указана')}\n"
    text += f'<a href="{url}">К сообщению</a>' if url else f"Сообщение №{mid}"
    buttons = []
    if target:
        buttons.extend([
            [InlineKeyboardButton("🔇 Мут 1ч", callback_data=f"rp:mute:{rid}"),
             InlineKeyboardButton("⛔ Бан", callback_data=f"rp:ban:{rid}")],
            [InlineKeyboardButton("🗑 Удалить сообщение", callback_data=f"rp:del:{rid}")],
        ])
    buttons.append([InlineKeyboardButton("Закрыть", callback_data=f"rp:close:{rid}")])
    kb = InlineKeyboardMarkup(buttons)
    delivered = await asyncio.gather(*(_deliver(context.bot, cid, uid, text, kb)
                                       for uid in _moderators() if uid != me.id))
    if any(delivered):
        await _notify(context.bot, me.id, f"Жалоба #{rid} доставлена модераторам.")
    else:
        db.execute("DELETE FROM reports WHERE id=?", (rid,))
        db.commit()
        await _notify(context.bot, me.id, "Не удалось доставить жалобу. Свяжись с администратором лично.")


async def on_report_btn(update, context):
    q = update.callback_query
    actor = q.from_user
    match = re.fullmatch(r"rp:(mute|ban|del|close):([1-9]\d{0,17})", q.data or "")
    if not match or not q.message or q.message.chat.type != "private" or q.message.chat.id != actor.id:
        return await q.answer("Эта карточка недоступна.", show_alert=True)
    act, rid = match[1], int(match[2])
    r = db.execute("SELECT * FROM reports WHERE id=? AND status='open'", (rid,)).fetchone()
    if not r or r["chat_id"] not in ALLOWED:
        return await q.answer("Обращение закрыто или устарело.", show_alert=True)
    cid, uid = r["chat_id"], r["target_id"]
    key = "бан" if act == "ban" else "мут"
    if not await in_chat(context.bot, cid, actor.id) or rank_of(actor) < 1 or not has_rank(actor, key):
        return await q.answer("Недостаточно прав.", show_alert=True)
    if act != "close" and (not uid or not can_act_on(actor, uid)):
        return await q.answer("Действие недоступно.", show_alert=True)

    # Несколько модераторов получили одну жалобу. Захватываем её до обращения к Telegram.
    claim = db.execute("UPDATE reports SET status='processing' WHERE id=? AND status='open'", (rid,))
    db.commit()
    if not claim.rowcount:
        return await q.answer("Уже в работе или закрыто.")
    try:
        if act == "mute":
            until = int(time.time()) + 3600
            await context.bot.restrict_chat_member(cid, uid, ChatPermissions.no_permissions(), until_date=until)
            db.execute("INSERT OR REPLACE INTO chat_mutes(chat_id,user_id,name,until,reason,by_name,created) "
                       "VALUES(?,?,?,?,?,?,?)", (cid, uid, r["target_name"], until,
                                                "Нарушение правил", disp(actor), time.time()))
            result = "Мут на 1 час"
        elif act == "ban":
            await context.bot.ban_chat_member(cid, uid)
            db.execute("DELETE FROM chat_mutes WHERE chat_id=? AND user_id=?", (cid, uid))
            result = "Бан"
        elif act == "del":
            await context.bot.delete_message(cid, r["msg_id"])
            result = "Сообщение удалено"
        else:
            result = "Закрыто"
    except TelegramError:
        db.execute("UPDATE reports SET status='open' WHERE id=?", (rid,))
        db.commit()
        return await q.answer("Не удалось подтвердить действие. Проверь чат.", show_alert=True)
    db.execute("UPDATE reports SET status='done',target_name=NULL WHERE id=?", (rid,))
    db.commit()
    await q.answer("Готово")
    try:
        await q.edit_message_text(f"Жалоба #{rid} · {result}")
    except TelegramError:
        pass
