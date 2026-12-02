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
SERIES = {}                      # user_id -> [время коротких сообщений]
SERIES_N, SERIES_SEC = 5, 20     # 5 коротких сообщений за 20 секунд = лесенка
WARNED = {}


def enabled():
    return state_get("antiladder_on") != "0"


def _is_ladder_text(text):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if len(lines) < 4:
        return False
    short = sum(1 for l in lines if len(l.split()) <= 2 and len(l) <= 14)
    return short / len(lines) >= 0.75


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
    if rank_of(user) >= 1:
        return False
    bad = _is_ladder_text(msg.text)
    if not bad and _is_short(msg.text):
        now = time.time()
        arr = [t for t in SERIES.get(user.id, []) if now - t < SERIES_SEC] + [now]
        SERIES[user.id] = arr[-10:]
        bad = len(arr) >= SERIES_N
    if not bad:
        return False
    try:
        await msg.delete()
    except Exception as ex:
        log.warning("не смог удалить: %r", ex)
        return False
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
