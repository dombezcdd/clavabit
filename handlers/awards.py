"""Выдача наград ответом на сообщение, отзыв и коллекция профиля."""
import re
from datetime import datetime
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest
from config import ALLOWED, HTML, TZ
from core.emoji_scope import themed
from core.helpers import reply, reply_user
from core.ranks import can_act_on, log_admin, rank_of
from core.utils import disp, esc, link, urow
from services import awards

HELP = ("Ответь на сообщение участника\n"
        "<code>наградить редкая | Золотое сердце | За помощь новичкам</code>\n\n"
        "Редкость · обычная, редкая, эпическая, легендарная\n"
        "Название до 32 символов, причина до 120.\n"
        "Без редкости награда будет обычной.")
SIZE = 4


def entry(r):
    date = datetime.fromtimestamp(r["created"], TZ).strftime("%d.%m.%Y в %H:%M")
    return (f"{awards.TIERS[r['tier']]} <b>{esc(r['title'])}</b> · №{r['id']}\n"
            f"{r['tier'].capitalize()} · {date} МСК\n"
            f"{esc(r['reason'])}\nОт {link(r['issuer'], r['issuer_name'])}")


@themed("news")
async def show(update, uid, page=0, edit=False):
    chat = update.effective_chat.id
    viewer = update.effective_user.id
    rows = awards.collection(chat, uid, page*SIZE, SIZE+1)
    if not rows and page:
        return await show(update, uid, 0, edit)
    user = urow(uid)
    name = (user["name"] or user["username"]) if user else None
    text = "🏅 <b>Награды</b> · " + link(uid, name or "Участник")
    text += "\n\n" + ("\n\n".join(entry(r) for r in rows[:SIZE]) or "Наград пока нет.")
    buttons = []
    def button(title, n):
        return B(title, callback_data=f"medal:{viewer}:{uid}:{n}")
    if page:
        buttons.append(button("‹ Новее", page-1))
    buttons.append(button("Обновить", page))
    if len(rows) > SIZE:
        buttons.append(button("Старее ›", page+1))
    kb = K([buttons])
    if not edit:
        return await reply(update, text, reply_markup=kb)
    try:
        return await update.callback_query.edit_message_text(text, parse_mode=HTML, reply_markup=kb)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise


async def on_medal(update, context):
    q = update.callback_query
    match = re.fullmatch(r"medal:([0-9]{1,16}):([0-9]{1,16}):(open|[0-9]{1,8})", q.data or "")
    if (not match or not q.message or update.effective_chat.id not in ALLOWED
            or int(match[1]) != q.from_user.id):
        return await q.answer("Открой награды через свой запрос профиля.")
    await q.answer()
    editing = match[3] != "open"
    return await show(update, int(match[2]), int(match[3]) if editing else 0, editing)


@themed("news")
async def command(update, text):
    msg, actor, chat = update.effective_message, update.effective_user, update.effective_chat.id
    if chat not in ALLOWED:
        return
    low = text.lower()
    if low in ("награды", "мои награды"):
        target = reply_user(update) if low == "награды" else None
        return await show(update, (target or actor).id)
    if rank_of(actor) < 5 or msg.sender_chat or actor.is_bot:
        return await reply(update, "Выдавать и отзывать награды могут админы с 5 ранга.")
    if low.startswith("отозвать награду"):
        match = re.fullmatch(r"отозвать награду\s+[№#]?([0-9]{1,18})", low)
        if not match:
            return await reply(update, "Напиши <code>отозвать награду 15</code>")
        aid = int(match[1])
        row = awards.find(chat, aid)
        if not row:
            return await reply(update, "Такой награды нет или её уже отозвали.")
        if actor.id != row["issuer"] and not can_act_on(actor, row["issuer"]):
            return await reply(update, "Отозвать награду может её автор или админ выше него.")
        if awards.revoke(chat, aid, actor.id):
            log_admin(update, "отозвать награду")
            return await reply(update, f"Награда №{aid} «{esc(row['title'])}» отозвана.")
        return
    target = reply_user(update)
    if not target or msg.reply_to_message.sender_chat:
        return await reply(update, HELP)
    if target.id == actor.id:
        return await reply(update, "Себя наградить нельзя.")
    if not can_act_on(actor, target.id):
        return await reply(update, "Выбери участника с рангом ниже твоего.")
    parts = [" ".join(s.split()) for s in text[len("наградить"):].split("|")]
    if len(parts) == 2:
        parts.insert(0, "обычная")
    if len(parts) != 3:
        return await reply(update, HELP)
    tier, title, reason = parts
    tier = tier.lower()
    if (tier not in awards.TIERS or not 1 <= len(title) <= 32 or not 1 <= len(reason) <= 120
            or re.search(r"[\u202a-\u202e\u2066-\u2069]", title + reason)):
        return await reply(update, HELP)
    aid = awards.grant(chat, msg.message_id, target.id, actor.id, disp(actor), tier, title, reason)
    if aid:
        log_admin(update, "наградить")
        await reply(update, f"🎉 Новая награда для {link(target.id, disp(target))}\n\n" +
                    entry(awards.find(chat, aid)))
