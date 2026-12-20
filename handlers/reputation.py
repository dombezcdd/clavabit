"""Профиль репутации, история и оценки."""
import re
from datetime import datetime

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from config import ALLOWED, CHAT_ID, HTML, TZ
from core.emoji_scope import themed
from core.helpers import reply, reply_user
from core.ranks import in_chat
from core.utils import disp, esc, find_by_username, link, touch, urow
from handlers.flow_ui import present
from services import community, hub_art, reputation
from services.xp import bump, check_quests

VOTE = re.compile(r"^([+\-\u2212\u2013\u2014])\s?(?:реп|rep)\b\s*(@\w+)?(?:\s+([\s\S]*))?$", re.I)
VIEW = re.compile(r"^репутация(?:\s+(@\w+))?$", re.I)
PAGE = 4


def _name(row):
    return "@" + row["username"] if row["username"] else (row["name"] or "Участник")[:40]


def _line(item):
    stamp = datetime.fromisoformat(item["day"]).strftime("%d.%m.%y")
    if item["ts"]:
        stamp = datetime.fromtimestamp(item["ts"], TZ).strftime("%d.%m.%y в %H:%M")
    if item["sign"] < 0:
        label = "−1 · Анонимно"
    else:
        author = item["author"] or "Участник"
        label = "+1 · " + ("@" if item["username"] else "") + esc(author[:32])
    note = "\n<i>" + esc(item["note"]) + "</i>" if item["note"] else ""
    return f"{label} · {stamp}{note}"


@themed("reputation")
async def show(update, context, target, page=None):
    viewer = update.effective_user.id
    row = urow(target)
    if not row:
        return await reply(update, "Не нашёл участника.")
    group = update.effective_chat.id in ALLOWED
    def btn(label, action):
        return B(label, callback_data=f"rv:{viewer}:{target}:{action}")
    title = esc(_name(row))
    edit = bool(update.callback_query)
    if page is not None:
        items = reputation.recent(target, page*PAGE, PAGE+1)
        if page and not items:
            return await show(update, context, target, 0)
        lines = [_line(r) for r in items[:PAGE]]
        cap = f"💎 <b>История оценок · {title}</b>\nВремя по Москве\n\n"
        cap += "\n\n".join(lines) or "Оценок пока нет."
        nav = []
        if page:
            nav.append(btn("‹ Новее", str(page-1)))
        if len(items)>PAGE:
            nav.append(btn("Старее ›", str(page+1)))
        rows = [nav] if nav else []
        rows.append([btn("К репутации", "view")])
        return await present(update, cap, K(rows), edit=edit)
    plus, minus, people = community.votes(target)
    net = row["rep"] or 0
    cap = (f"💎 <b>Репутация · {title}</b>\n\nВсего · <b>{net:+d}</b>\n"
           f"Получено · {plus} плюсов и {minus} минусов\n"
           f"Выдано плюсов · {row['rep_given'] or 0}\nОценили · {people} чел.\n\n"
           "<b>Последние оценки</b>\n")
    cap += "\n".join(_line(r) for r in reputation.recent(target)) or "Оценок пока нет."
    cap += "\n\nИстория с v204 · Время МСК"
    rows = []
    if group and viewer != target:
        rows.append([btn("+1", "up"),btn("−1", "down")])
        cap += "\nМинус по кнопке анонимный."
    rows.append([btn("История оценок", "0")])
    if group:
        rows[-1].append(btn("Мой профиль", "me"))
    return await present(update, cap, K(rows), hub_art.reputation,
                         (net, plus, minus, people), edit=edit, uid=target)


@themed("reputation")
async def _apply(update, context, target, sign, note=""):
    actor, q = update.effective_user, update.callback_query
    error, left = reputation.rate(actor.id,target,sign,note)
    if error:
        if q:
            return await q.answer(error, show_alert=True)
        return await reply(update, error.replace("Дневной лимит","<b>Дневной лимит</b>"))
    if sign == 1:
        bump(actor.id, "repgiven")
    row = urow(target)
    if q:
        status = "Плюс засчитан" if sign==1 else "Минус засчитан анонимно. Открой карточку заново для обновления"
        await q.answer(f"{status}. Осталось оценок сегодня · {left}/5")
        if sign == 1:
            await show(update, context, target)
    else:
        score = f"Репутация · <b>{row['rep']:+d}</b>"
        rest = f"Осталось оценок сегодня · <b>{left}/5</b>"
        who = link(target,_name(row))
        if sign == 1:
            cap = f"💎 <b>Репутация повышена</b>\n\n{link(actor.id,disp(actor))} поставил +1 участнику {who}"
            if note:
                cap += f"\n<i>{esc(note)}</i>"
            await reply(update, f"{cap}\n\n{score}\n{rest}")
        elif update.effective_chat.type=="private":
            await reply(update, f"💎 <b>Оценка принята</b>\n\n{who} · −1\n{rest}\n\n"
                        "В истории виден комментарий без твоего имени.")
        else:
            # Отправляем отдельно, без цитирования автора команды.
            msg = update.effective_message
            await context.bot.send_message(update.effective_chat.id,
                f"💎 <b>Репутация обновлена</b>\n\n{who} · −1\n{score}",
                parse_mode=HTML, message_thread_id=msg.message_thread_id if msg.is_topic_message else None)
    if sign == 1:
        await check_quests(context.bot, actor.id)


async def handle(update, context, text):
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    private = chat.type == "private"
    vote, view = VOTE.fullmatch(text), VIEW.fullmatch(text)
    if (not vote and not view) or msg.sender_chat or msg.forward_origin or user.is_bot:
        return False
    if private:
        if not vote or vote[1]=="+":
            return False
        if not await in_chat(context.bot,CHAT_ID,user.id):
            await reply(update,"Не удалось подтвердить участие в чате.")
            return True
        touch(user)
    elif chat.id not in ALLOWED:
        return False
    username = vote[2] if vote else view[1]
    if username:
        row = find_by_username(username)
        target = row["user_id"] if row else None
    elif not private and msg.reply_to_message:
        other = reply_user(update)
        target = other.id if other and not msg.reply_to_message.sender_chat else None
    else:
        target = None if vote else user.id
    if not target:
        await reply(update, "Укажи участника по @нику." if username or private else
                    "Ответь на сообщение участника или укажи @ник после команды.")
    elif view:
        await show(update,context,target)
    elif private and not await in_chat(context.bot,CHAT_ID,target):
        await reply(update,"Не удалось подтвердить участие получателя в чате.")
    else:
        note = " ".join((vote[3] or "").split())
        await _apply(update,context,target,1 if vote[1]=="+" else -1,note)
    return True


async def on_vote(update, context):
    q, chat = update.callback_query, update.effective_chat
    m = re.fullmatch(r"rv:([0-9]{1,16}):([0-9]{1,16}):(up|down|me|view|[0-9]{1,8})",q.data or "")
    if not m or not chat or not q.message or int(m[1]) != q.from_user.id:
        return await q.answer("Открой свою карточку командой «репутация @ник».")
    uid, target, action = int(m[1]), int(m[2]), m[3]
    if chat.id not in ALLOWED and not (chat.type=="private" and chat.id==uid==target and action not in ("me","up","down")):
        return await q.answer()
    if action in ("up","down"):
        return await _apply(update,context,target,1 if action=="up" else -1)
    await q.answer()
    if action=="me":
        from handlers.profiles import send_profile
        return await send_profile(update,context,q.from_user)
    return await show(update,context,target,None if action=="view" else int(action))
