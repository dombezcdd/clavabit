"""Фильтр до подсчёта сообщений, настройки владельца и защита при массовом входе."""
import logging
import time
from telegram import ChatPermissions, InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.ext import ApplicationHandlerStop
from telegram.error import TelegramError
from config import ALLOWED, OWNER_ID
from core.emoji_scope import themed
from core.ranks import rank_of
from core.utils import disp, is_owner
from database.state import state_get
from services import chat_guard as guard

log = logging.getLogger("antispam")
errors = {}


async def notify(bot, chat, text):
    owner = OWNER_ID or state_get("owner_id")
    if not owner or "dm" in guard.disabled(chat):
        return
    try:
        await bot.send_message(int(owner), f"🛡 Антиспам · чат {chat}\n\n{text}")
    except TelegramError:
        log.warning("Не удалось отправить отчёт владельцу")


async def issue(bot, chat, kind):
    now = time.time()
    if now-errors.get((chat,kind),0) >= 300:
        errors[chat,kind] = now
        await notify(bot, chat, kind + ". Проверь права бота в группе.")


async def joined(update, context):
    chat = update.effective_chat
    if not chat or chat.id not in ALLOWED:
        return
    change = update.chat_member
    if change:
        def present(member):
            return member.status not in ("left","kicked") and getattr(member,"is_member",True)
        if present(change.old_chat_member) or not present(change.new_chat_member):
            return
        users = [change.new_chat_member.user]
    else:
        users = update.effective_message.new_chat_members or []
    ids = {u.id for u in users if not u.is_bot and rank_of(u)<1}
    if ids and guard.join(chat.id, ids, int(time.time())):
        await notify(context.bot, chat.id, "За минуту вошли 8 или больше участников. "
                     "На 10 минут включена усиленная проверка новичков. Вход открыт.")


def panel(chat):
    off = guard.disabled(chat)
    left = max(0, int(guard.raids.get(chat,0)-time.time()))
    status = f"Усиленная проверка · ещё {left//60}:{left%60:02d}" if left else "Сейчас усиленной проверки нет"
    text = ("🛡 Антиспам · настройки чата\n\n"
            "Флуд · 7 сообщений за 10 секунд\nПовторы · 3 одинаковых текста за минуту\n"
            "Стикеры · 5 за 10 секунд\nGIF · 4 за 10 секунд\n"
            "Накрутка · 3 набора букв за 30 секунд\nЛесенка · 5 коротких подряд за 25 секунд или 5 коротких строк\n\n"
            "Антинабег · 8 входов за минуту. На 10 минут для новичков порог составит 4 сообщения за 10 секунд.\n"
            + status + "\n\nПредупреждение → мут на 5 минут → мут на 30 минут\n"
            "После предупреждения и короткого мута помню нарушение 6 часов, после длинного сутки.")
    buttons = [B(("⚪ " if key in off else "✅ ")+title, callback_data=f"guard:{key}:{int(key in off)}")
               for key,title in guard.RULES.items()]
    return text, K([buttons[i:i+2] for i in range(0,len(buttons),2)])


async def on_guard(update, context):
    q = update.callback_query
    chat = update.effective_chat
    if not chat or chat.id not in ALLOWED or not is_owner(q.from_user):
        return await q.answer("Только для владельца")
    parts = q.data.split(":")
    if len(parts)!=3 or parts[1] not in guard.RULES or parts[2] not in ("0","1"):
        return await q.answer()
    key = parts[1]
    off = guard.disabled(chat.id)
    if parts[2]=="1":
        off.discard(key)
    else:
        off.add(key)
    guard.save(chat.id, off)
    await q.answer("Сохранено")
    text, kb = panel(chat.id)
    try:
        await q.edit_message_text(text, reply_markup=kb)
    except TelegramError as exc:
        if "not modified" not in str(exc).lower():
            raise


@themed("mod")
async def moderate(update, context):
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if (not chat or chat.id not in ALLOWED or not user or user.is_bot or msg.sender_chat
            or not (msg.text or msg.sticker or msg.animation or msg.photo or msg.video
                    or msg.document or msg.voice or msg.audio or msg.video_note)):
        return
    cid, uid = chat.id, user.id
    if rank_of(user)>=1:
        guard.series.pop(cid, None)
        return
    now = int(time.time())
    rule = guard.detect(cid,uid,msg,now,guard.disabled(cid))
    if not rule:
        return
    bot = context.bot
    try:
        member = await bot.get_chat_member(cid,uid)
    except TelegramError:
        await issue(bot,cid,"Не удалось проверить статус участника")
        return
    if member.status in ("creator","administrator"):
        return
    try:
        await msg.delete()
    except TelegramError:
        await issue(bot,cid,"Не удалось удалить лишнее сообщение")
        raise ApplicationHandlerStop
    stage = guard.next_stage(cid,uid,now)
    if not stage:
        guard.reset_window(cid,uid)
        raise ApplicationHandlerStop
    reason = guard.RULES[rule]
    if stage>1:
        # Не заменяем ручные или частичные ограничения автоматическим мутом.
        if member.status != "member":
            raise ApplicationHandlerStop
        seconds = 300 if stage==2 else 1800
        try:
            await bot.restrict_chat_member(cid,uid,ChatPermissions.no_permissions(),until_date=now+seconds)
        except TelegramError:
            await issue(bot,cid,"Не удалось ограничить отправку сообщений")
            raise ApplicationHandlerStop
        from handlers.mod_panel import notify as mod_notify
        await mod_notify(context, chat, "Мут", uid, disp(user), "Антиспам", reason, f"{seconds//60} мин")
    guard.record(cid,uid,stage,now,disp(user),reason)
    if rule=="ladder":
        try:
            from services import contest
            if contest.active():
                contest.adjust(uid,-4)
        except Exception:
            log.exception("Не удалось обновить очки конкурса")
    action = ("","предупреждение. За повтор в течение 6 часов будет мут на 5 минут",
              "мут на 5 минут","мут на 30 минут")[stage]
    if stage == 1:
        await notify(bot,cid,f"{disp(user)} · ID {uid}\n{reason} · {action}")
    try:
        await bot.send_message(cid, f"🛡 {user.mention_html()}, {reason.lower()} · {action}.",
                               parse_mode="HTML", message_thread_id=msg.message_thread_id if msg.is_topic_message else None)
    except TelegramError:
        log.warning("Не удалось показать предупреждение")
    raise ApplicationHandlerStop


async def handle_antispam_admin(update, context, low):
    if low not in ("антиспам","антилесенка","антилесенка статус","антилесенка вкл","антилесенка выкл"):
        return False
    chat = update.effective_chat.id
    if chat not in ALLOWED or not is_owner(update.effective_user):
        return False
    off = guard.disabled(chat)
    if low.endswith((" вкл"," выкл")):
        if low.endswith(" вкл"):
            off.discard("ladder")
        else:
            off.add("ladder")
        guard.save(chat,off)
    text, kb = panel(chat)
    await update.effective_message.reply_text(text, reply_markup=kb)
    return True
