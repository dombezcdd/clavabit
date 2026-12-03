# -*- coding: utf-8 -*-
"""Антиспам «лесенкой»: удаляет сообщения, где каждое слово на новой строке, и серии коротких сообщений подряд.
Админов (ранг 1+) и владельца не трогает. Владелец: «антилесенка вкл/выкл/статус»."""

import logging
import time

from config import ALLOWED
from core.helpers import reply
from core.ranks import rank_of
from database.state import state_get, state_set

log = logging.getLogger("antispam")
LAST = {}                        # chat_id -> [user_id, подряд коротких, время первого]
SERIES_N, SERIES_SEC = 5, 25     # 5 коротких сообщений ПОДРЯД одного человека (без чужих между ними) за 25 секунд
WARNED = {}


def enabled():
    return state_get("antiladder_on") != "0"


def _is_ladder_text(text):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if len(lines) < 5:
        return False
    short = sum(1 for l in lines if len(l.split()) <= 2 and len(l) <= 12)
    return short / len(lines) >= 0.8


def _is_short(text):
    t = (text or "").strip()
    return 0 < len(t) <= 20 and len(t.split()) <= 2 and not t.startswith(("/", "."))


async def _del_later(context):
    try:
        cid, mid = context.job.data
        await context.bot.delete_message(cid, mid)
    except Exception:
        pass


async def check_ladder(update, context):
    """-> True, если сообщение удалено (дальше его обрабатывать не надо)."""
    msg, user, chat = update.effective_message, update.effective_user, update.effective_chat
    if not enabled() or not msg or not msg.text or chat.id not in ALLOWED:
        return False
    now = time.time()
    # серия учитывается только если человек пишет сам по себе: ответ кому-то или чужое сообщение между ними её обрывает
    st = LAST.get(chat.id)
    short = _is_short(msg.text) and not msg.reply_to_message
    if short and st and st[0] == user.id and now - st[2] < SERIES_SEC:
        st[1] += 1
    elif short:
        LAST[chat.id] = st = [user.id, 1, now]
    else:
        LAST[chat.id] = st = [user.id, 0, now]
    if rank_of(user) >= 1:
        return False
    bad = _is_ladder_text(msg.text) or (short and st[1] >= SERIES_N)
    if not bad:
        return False
    try:
        await msg.delete()
    except Exception as ex:
        log.warning("не смог удалить: %r", ex)
        return False
    try:                                    # спам-лесенка снижает очки в конкурсе
        from services import contest as C
        if C.active():
            C.adjust(user.id, -4)
    except Exception:
        pass
    now = time.time()
    if now - WARNED.get(user.id, 0) > 120:           # предупреждаем не чаще раза в 2 минуты
        WARNED[user.id] = now
        try:
            m = await context.bot.send_message(chat.id, f"🪜 {user.mention_html()}, лесенкой писать нельзя: пиши одним сообщением.",
                                               parse_mode="HTML")
            if context.job_queue:
                context.job_queue.run_once(_del_later, 15, data=(chat.id, m.message_id))
        except Exception:
            pass
    return True


async def handle_antispam_admin(update, context, low):
    if not low.startswith("антилесенка"):
        return False
    if low.endswith(" вкл") or low.endswith(" выкл"):
        state_set("antiladder_on", "1" if low.endswith("вкл") else "0")
    await reply(update, f"🪜 Антилесенка: {'включена ✅' if enabled() else 'выключена ⏸'}\n«антилесенка вкл/выкл»")
    return True
