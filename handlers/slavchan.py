"""Only messages addressed to the chat assistant."""
from collections import OrderedDict
from time import monotonic

from config import ALLOWED
from core.utils import is_owner
from services import slavchan

_replies = OrderedDict()


async def handle_slavchan(update, context, text):
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    private = chat.type == "private"
    if (user.is_bot or msg.sender_chat or msg.forward_origin or msg.via_bot
            or getattr(msg, "business_connection_id", None)
            or not private and (chat.type not in ("group", "supergroup") or chat.id not in ALLOWED)):
        return False

    thread = msg.message_thread_id if msg.is_topic_message else 0
    key = (chat.id, thread, user.id)
    parent = msg.reply_to_message
    call = slavchan.CALL.match(text)
    if not call:
        if private or not parent or not parent.from_user or parent.from_user.id != context.bot.id:
            return False
        if _replies.get((chat.id, thread, parent.message_id), 0) <= monotonic():
            return False
    question = text[call.end():].strip() if call else text
    owner = is_owner(user)
    if private and not owner:
        return False
    if not call and slavchan.norm(question).split(" ")[0] in {"одобри","отклони","удали","запомни","забудь","предложить","очисти"}:
        return False
    answer = slavchan.respond(key, question, owner, private)
    sent = await msg.reply_text(answer, do_quote=True, parse_mode=None, disable_web_page_preview=True)
    if not private:
        _replies[(chat.id, thread, sent.message_id)] = monotonic() + 86400
        while len(_replies) > 2048:
            _replies.popitem(last=False)
    return True
