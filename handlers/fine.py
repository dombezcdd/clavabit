# -*- coding: utf-8 -*-
"""Штраф славКоинами за бессмысленный спам. Только владелец, без ограничения суммы.
«штраф @юзер 20% причина», «штраф @юзер 500 причина» или ответом на сообщение: «штраф 20% причина»."""

import re

from core.helpers import reply
from core.utils import esc, find_by_username, is_owner, link, touch, urow
from database.db import db
from services.economy import COIN

RX = re.compile(r"^штраф\s+(?:@(\w+)\s+)?(\d+%?|все|всё)(?:\s+(.*))?$", re.I | re.S)
USAGE = ("Формат: «штраф @юзер 20% причина» или «штраф @юзер 500 причина». "
         "Можно ответом на сообщение: «штраф 20% причина». «штраф все» забирает всё.")


async def handle_fine_text(update, context, low, text):
    if not low.startswith("штраф"):
        return False
    me = update.effective_user
    if not is_owner(me):
        return False
    m = RX.match(text.strip())
    if not m:
        await reply(update, USAGE)
        return True
    un, amt, reason = m.group(1), m.group(2).lower(), (m.group(3) or "").strip()
    rep = update.effective_message.reply_to_message
    if un:
        row = find_by_username(un)
        if not row:
            await reply(update, "Не нашёл такого участника. Проверь @юзернейм или ответь на его сообщение.")
            return True
        uid, name = row["user_id"], row["name"]
    elif rep and rep.from_user and not rep.from_user.is_bot:
        touch(rep.from_user)
        uid, name = rep.from_user.id, rep.from_user.full_name
    else:
        await reply(update, USAGE)
        return True
    if is_owner_id(uid):
        await reply(update, "Себя штрафовать нельзя 🙂")
        return True
    row = urow(uid)
    bal = (row["coins"] or 0) if row else 0
    if amt in ("все", "всё"):
        take = bal
    elif amt.endswith("%"):
        pct = int(amt[:-1])
        if not 1 <= pct <= 100:
            await reply(update, "Процент от 1 до 100.")
            return True
        take = bal * pct // 100
    else:
        take = min(int(amt), bal)
    if take <= 0:
        await reply(update, f"У {esc(name)} нет славКоинов, забирать нечего.")
        return True
    db.execute("UPDATE users SET coins=coins-? WHERE user_id=?", (take, uid))
    db.execute("CREATE TABLE IF NOT EXISTS fines(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, amt INTEGER, reason TEXT, ts REAL)")
    import time
    db.execute("INSERT INTO fines(user_id, amt, reason, ts) VALUES(?,?,?,?)", (uid, take, reason[:200], time.time()))
    db.commit()
    await reply(update, f"⚖️ {link(uid, esc(name))} оштрафован(а) на <b>{take}</b> {COIN}"
                        + (f"\nПричина: {esc(reason)}" if reason else "\nПричина: бессмысленный спам")
                        + f"\nОстаток: {bal - take} {COIN}")
    return True


def is_owner_id(uid):
    from config import OWNER_ID
    from database.state import state_get
    oid = str(OWNER_ID) if OWNER_ID else (state_get("owner_id") or "")
    return str(uid) == str(oid)
