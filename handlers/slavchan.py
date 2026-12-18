"""Ответы только на явное обращение в разрешённом групповом чате."""
import asyncio
import time
from collections import OrderedDict, deque

from config import ALLOWED
from core.logger import log
from services import slavchan as ai, qwen_bridge

_history = OrderedDict()
_queues = {}
_slots = asyncio.Semaphore(4)
_TTL = 24 * 3600


def _recent(identity):
    now = time.monotonic()
    while _history and next(iter(_history.values()))[0] <= now:
        _history.popitem(last=False)
    return _history.get(identity,(0,[]))[1]


async def _reply(msg,text):
    await msg.reply_text(text,do_quote=True,disable_web_page_preview=True,parse_mode=None)


async def _worker(identity,queue):
    try:
        while queue and _queues.get(identity) is queue:
            msg,question = queue[0]
            previous = _recent(identity)
            try:
                async with _slots:
                    if _queues.get(identity) is not queue:
                        return
                    answer,error = await ai.ask(previous,question)
            except Exception as exc:
                # Не логируем содержимое запроса, заголовки и ответ провайдера.
                answer,error = None,type(exc).__name__
            if _queues.get(identity) is not queue:
                return
            if error:
                log.warning("Славчан · Qwen · %s",error)
                answer = "сейчас не получается ответить. попробуй чуть позже)"
            try:
                await _reply(msg,answer)
            except Exception as exc:
                log.warning("Славчан · отправка · %s",type(exc).__name__)
            else:
                if not error and _queues.get(identity) is queue:
                    turns = previous + [{"role":"user","content":question},{"role":"assistant","content":answer}]
                    _history[identity] = (time.monotonic()+_TTL,turns[-10:])
                    _history.move_to_end(identity)
                    while len(_history)>512:
                        _history.popitem(last=False)
            queue.popleft()
    finally:
        if _queues.get(identity) is queue:
            del _queues[identity]


async def handle_slavchan(update,context,text):
    msg,user,chat = update.effective_message,update.effective_user,update.effective_chat
    match = ai.CALL.match(text)
    if not match or not msg or not user or user.is_bot or not chat or chat.id not in ALLOWED:
        return False
    if (chat.type not in ("group","supergroup") or msg.sender_chat or msg.forward_origin or msg.via_bot
            or getattr(msg,"business_connection_id",None)):
        return False
    identity = (chat.id,getattr(msg,"message_thread_id",None) if msg.is_topic_message else None,user.id)
    question = text[match.end():].strip()
    if question.startswith("(") and question.endswith(")"):
        question = question[1:-1].strip()
    if question.lower().strip("!.?") in {"забудь","забудь всё","забудь все","очисти память"}:
        _history.pop(identity,None)
        _queues.pop(identity,None)
        await _reply(msg,"забыл наш диалог здесь. сообщения в телеграме остались.")
        return True
    if question.casefold().strip("!.?")=="статус":
        await _reply(msg,"Qwen на связи)" if qwen_bridge.online() else "компьютер со Славчаном пока не на связи.")
        return True
    local = ai.local_answer(question)
    if local or not qwen_bridge.online():
        await _reply(msg,local or "мой компьютер пока не на связи. команды есть в «помощь», правила в «правила».")
        return True
    queue = _queues.get(identity)
    if queue is not None:
        if len(queue)<5:
            queue.append((msg,question))
        else:
            await _reply(msg,"дай секунду, я ещё отвечаю на твои вопросы)")
        return True
    if len(_queues)>=32:
        await _reply(msg,"сейчас много вопросов, попробуй чуть позже)")
        return True
    queue = _queues[identity] = deque([(msg,question)])
    context.application.create_task(_worker(identity,queue))
    return True
