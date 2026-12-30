"""Панель модерации и личные отчёты владельцу."""
import logging
import re
import time
from telegram import InlineKeyboardButton as Button, InlineKeyboardMarkup as Keyboard
from config import ALLOWED, OWNER_ID, TZ
from core.helpers import reply
from core.ranks import MOD_ACTIONS, required_rank, rank_of, set_mod_rank
from core.utils import is_owner, disp
from database.state import state_get

log = logging.getLogger(__name__)
USAGE = {"варн": "варн @ник спам", "мут": "мут @ник 30м флуд",
         "бан": "бан @ник причина", "кик": "кик @ник"}
NAMES = ("warn", "mute", "ban", "kick")


def menu(user, selected=None):
    owner = is_owner(user)
    level = rank_of(user)
    if selected and owner:
        key = selected
        current = required_rank(key)
        rows = [[Button(("✓ " if i == current else "") + str(i),
                        callback_data=f"mod:set:{NAMES[MOD_ACTIONS.index(key)]}:{i}")
                 for i in range(start, start+4)] for start in (1, 5)]
        rows.append([Button("Назад", callback_data="mod:home")])
        return (f"{key.capitalize()} · с ранга {current}\n\nВыбери минимальный ранг для всех чатов бота.", Keyboard(rows))
    buttons = []
    for key, code in zip(MOD_ACTIONS, NAMES):
        minimum = required_rank(key)
        label = ("🔒 " if level < minimum else "") + key.capitalize() + f" · {minimum}"
        buttons.append(Button(label, callback_data="mod:info:"+code))
    rows = [buttons[:2], buttons[2:]]
    if owner:
        rows.append([Button("Настроить ранги", callback_data="mod:settings")])
    return (f"🛡 Админка · ранг {level}/8\n\nЦифра рядом с командой показывает минимальный ранг.", Keyboard(rows))


async def show(update, context):
    user, chat = update.effective_user, update.effective_chat
    if chat.type == "private":
        if not is_owner(user):
            return
    elif chat.id not in ALLOWED or rank_of(user) < required_rank("админка"):
        return
    text, kb = menu(user)
    await reply(update, text, reply_markup=kb)


async def click(update, context):
    q, chat = update.callback_query, update.effective_chat
    user = q.from_user
    owner = is_owner(user)
    if not chat or (chat.id not in ALLOWED and not (chat.type == "private" and owner)):
        return await q.answer("Недоступно", show_alert=True)
    data = q.data
    if data.startswith("mod:info:") and data[9:] in NAMES:
        key = MOD_ACTIONS[NAMES.index(data[9:])]
        minimum = required_rank(key)
        hint = USAGE[key] if rank_of(user) >= minimum else "Недостаточно прав"
        return await q.answer(f"{key.capitalize()} · с ранга {minimum}\n\n{hint}", show_alert=True)
    if not owner:
        return await q.answer("Только для владельца", show_alert=True)
    if data == "mod:settings":
        buttons = [Button(f"{k.capitalize()} · {required_rank(k)}", callback_data="mod:pick:"+c)
                   for k, c in zip(MOD_ACTIONS, NAMES)]
        text = "Выбери команду для настройки ранга."
        kb = Keyboard([buttons[:2], buttons[2:], [Button("Назад", callback_data="mod:home")]])
    elif data == "mod:home":
        text, kb = menu(user)
    elif data.startswith("mod:pick:") and data[9:] in NAMES:
        text, kb = menu(user, MOD_ACTIONS[NAMES.index(data[9:])])
    elif match := re.fullmatch(r"mod:set:(warn|mute|ban|kick):([1-8])", data):
        key = MOD_ACTIONS[NAMES.index(match[1])]
        set_mod_rank(user, key, int(match[2]))
        text, kb = menu(user)
    else:
        return await q.answer("Открой меню заново")
    await q.answer()
    await q.edit_message_text(text, reply_markup=kb)


async def notify(context, chat, action, uid, name, actor, reason="", term="навсегда", direct=True):
    try:
        owner = OWNER_ID or state_get("owner_id")
        if not owner or int(owner) <= 0 or chat.id not in ALLOWED:
            return
        text = (f"{action} · {chat.title or chat.id}\n\nУчастник · {name} ({uid})\n"
                f"Кто выдал · {actor}\nСрок · {term}\nПричина · {reason or 'не указана'}")
        await context.bot.send_message(int(owner), text, parse_mode=None, disable_web_page_preview=True)
        if direct:
            # PTB обрабатывает обновления последовательно. Пропускаем одно собственное эхо.
            pending = context.bot_data.setdefault("mod_echo", {})
            now = time.monotonic()
            for k in list(pending):
                if pending[k] < now:
                    del pending[k]
            pending[chat.id, uid, action] = now + 90
    except Exception:
        log.warning("Не удалось отправить отчёт о модерации владельцу", exc_info=True)


async def changed(update, context):
    event = update.chat_member
    if not event or event.chat.id not in ALLOWED:
        return
    old, new = event.old_chat_member, event.new_chat_member
    def kind(member):
        if member.status == "kicked":
            return "Бан"
        if member.status == "restricted" and member.is_member and not member.can_send_messages:
            return "Мут"
    action = kind(new)
    until = getattr(new, "until_date", None)
    if not action or (kind(old) == action and getattr(old, "until_date", None) == until):
        return
    uid = new.user.id
    if event.from_user.id == context.bot.id:
        pending = context.bot_data.get("mod_echo", {})
        if pending.pop((event.chat.id, uid, action), 0) > time.monotonic():
            return
    term = until.astimezone(TZ).strftime("до %d.%m.%Y %H:%M МСК") if until and until.timestamp() > 0 else "навсегда"
    await notify(context, event.chat, action, uid, disp(new.user),
                 f"{disp(event.from_user)} ({event.from_user.id})", term=term, direct=False)
