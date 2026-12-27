"""Anonymous submissions in private replies, numbered vote buttons in the group."""
import time
from telegram import ForceReply, InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import TelegramError

from config import ALLOWED
from services.phrase import MAX_CHARS, MAX_ENTRIES, VOTE_SECONDS, WRITE_SECONDS

TITLE = "✍️ Продолжи фразу"


def board(g, username):
    def btn(label, action):
        return B(label, callback_data=f"party:{g.token}:{g.step}:{action}")
    if g.phase == "done":
        return TITLE + "\n\n" + g.result, None
    if g.phase == "write":
        text = (f"{TITLE}\n\n{g.story}\n\n"
                "Пришли своё продолжение в личку по кнопке. "
                "Потом весь чат выберет лучшее. До итогов имена скрыты.\n\n"
                f"Вариантов · {len(g.answers)} из {MAX_ENTRIES}\n"
                f"На ответы {WRITE_SECONDS} сек. Нужно хотя бы два автора.")
        rows = [[B("✍️ Написать вариант", url=f"https://t.me/{username}?start=party_{g.token}")]]
        if len(g.answers) >= 2:
            rows.append([btn("Перейти к голосованию", "poll")])
    else:
        entries = "\n\n".join(f"{i}. {g.answers[uid]}" for i, uid in enumerate(g.candidates, 1))
        text = (f"🗳 Выбери продолжение\n\n{g.story}\n\n{entries}\n\n"
                f"Голосует весь чат, даже зрители. У вас {VOTE_SECONDS} сек. "
                "Выбор можно изменить. За себя нельзя.\n"
                f"Проголосовали · {len(g.votes)}")
        choices = [btn(str(i), f"pick{i}") for i in range(1, len(g.candidates)+1)]
        rows = [choices[i:i+5] for i in range(0, len(choices), 5)]
    rows.append([btn("Остановить игру", "stop")])
    return text, K(rows)


async def member(bot, chat, user):
    try:
        info = await bot.get_chat_member(chat_id=chat, user_id=user)
    except TelegramError:
        return None
    return (info.status in ("creator", "administrator", "member") or
            (info.status == "restricted" and info.is_member and info.can_send_messages))


async def invite(update, context, chat, game):
    """Called outside the group lock. Opening a shared start link is not proof of membership."""
    from handlers.party import current
    msg, user = update.effective_message, update.effective_user
    ok = await member(context.bot, chat, user.id)
    if ok is None:
        return await msg.reply_text("Не удалось проверить участие в чате. Ещё раз нажми «Написать вариант».")
    if not ok:
        return await msg.reply_text("Участвовать могут только участники чата с правом писать сообщения.")
    if current(chat) is not game or game.phase != "write" or time.monotonic() >= game.deadline:
        return await msg.reply_text("Приём вариантов уже закончился.")
    await ask(msg, context, chat, game, "")


async def ask(msg, context, chat, game, error):
    prompt = await msg.reply_text(
        error + TITLE + "\n\n" + game.story + "\n\n"
        f"Ответь на это сообщение одной фразой до {MAX_CHARS} символов. "
        "В чат попадёт только продолжение. При победе или ничьей покажу твоё имя.\n\n"
        "Пока идёт сбор, новый ответ заменяет предыдущий.",
        reply_markup=ForceReply(input_field_placeholder="Твоё продолжение"), protect_content=True)
    prompts = context.user_data.setdefault("phrase_inbox", {})
    prompts[prompt.message_id] = (chat, game.token)
    while len(prompts) > 6:
        prompts.pop(next(iter(prompts)))


async def accept(update, context):
    """Only take explicit replies to this player's private prompt, never unrelated DMs."""
    from handlers.party import current, lock, name, refresh
    msg, user = update.effective_message, update.effective_user
    target = msg.reply_to_message
    if (msg.chat.type != "private" or user.is_bot or msg.chat_id != user.id
            or not target or target.chat_id != user.id or not target.from_user
            or target.from_user.id != context.bot.id or getattr(msg, "business_connection_id", None)):
        return False
    prompts = context.user_data.get("phrase_inbox", {})
    record = prompts.get(target.message_id)
    if not record:
        return False
    chat, token = record
    if chat not in ALLOWED:
        return False
    if msg.forward_origin or msg.via_bot or msg.sender_chat:
        await msg.reply_text("Напиши вариант сам, без пересылки.")
        return True
    game = current(chat)
    if game and game.token == token and game.phase == "write" and time.monotonic() < game.deadline:
        ok = await member(context.bot, chat, user.id)
        if not ok:
            await msg.reply_text("Не удалось проверить участие. Попробуй ещё раз." if ok is None else
                                 "Для отправки варианта нужно право писать в чате игры.")
            return True
    retry = None
    markup = None
    async with lock(chat):
        game = current(chat)
        if (not game or game.kind != "phrase" or game.token != token
                or game.phase != "write" or time.monotonic() >= game.deadline):
            prompts.pop(target.message_id, None)
            feedback = "Для этой фразы ответы уже не принимаются."
        else:
            try:
                changed = game.submit(user.id, name(user), msg.text or "")
            except ValueError as exc:
                retry = str(exc) + "\n\n"
            else:
                feedback = ("Вариант обновлён." if changed else "Вариант принят.") + " Вернись в чат к голосованию."
                if game.phase == "choose":
                    await refresh(context.bot, chat, game, True)
                if game.room_link:
                    markup = K([[B("Вернуться в чат", url=game.room_link)]])
    if retry:
        await ask(msg, context, chat, game, retry)
    else:
        await msg.reply_text(feedback, reply_markup=markup)
    return True
