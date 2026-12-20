"""Команды для общения, подведение итогов и карточка раздачи."""
import asyncio
from database.state import state_get
from config import OWNER_ID
import random
import time

from core.emoji_scope import themed
from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from config import ALLOWED, CHAT_ID, HTML, QUIET_HOURS
from core.helpers import reply
from core.logger import log
from core.utils import disp, esc, link, now, today, urow
from database.db import db

from services import chat_activity as activity

_render = asyncio.Semaphore(1)
TOPICS = (
    ("Что делает игру интереснее?", "Сильный сюжет", "Свобода действий"),
    ("Что лучше для общения?", "Голосовые", "Текст"),
    ("Как смотреть сериал?", "По серии в неделю", "Весь сезон сразу"),
    ("Куда поехать с друзьями?", "В горы", "К морю"),
    ("Кто сильнее в мафии?", "Тот, кто молчит", "Тот, кто ведёт обсуждение"),
    ("Что стоит вернуть?", "Старые игры", "Старые мемы"),
    ("Фильмы лучше смотреть…", "С субтитрами", "С озвучкой"),
    ("Что ценнее в команде?", "Точный план", "Импровизация"),
)
PROMPTS = {
    "truth": (
        "Какое твоё мнение изменилось за последний год?",
        "Какая песня тебе нравится, хотя друзья её не понимают?",
        "Какой вымышленный мир ты выберешь для жизни?",
        "Какую игру ты хотел бы пройти заново с чистой памятью?",
        "Какой мем у тебя ассоциируется с этим чатом?",
        "Какой навык ты хотел бы освоить за день?",
        "Какая привычка делает твой день лучше?",
        "Когда тебе в последний раз удалось кого-то рассмешить?",
    ),
    "dare": (
        "Опиши любимый фильм тремя эмодзи. Пусть чат угадает.",
        "Придумай название сериала про наш чат.",
        "Напиши прогноз погоды для выдуманной планеты.",
        "Объясни слово «интернет», как будто ты из Средневековья.",
        "Придумай персонажу мафии нелепое алиби.",
        "Составь короткую загадку про предмет рядом с тобой.",
        "Придумай название для команды из трёх котов.",
        "Опиши свой день одной строчкой в рифму.",
    ),
}


def _demo(chat):
    return "" if chat == CHAT_ID else "<b>Тест · без выдачи подарков</b>\n"


def _rules(chat, start):
    return (_demo(chat) + "🧸 <b>Мишка за общение</b>\n\n"
            "Каждые 300 сообщений за два дня дают мишку. Максимум один в день по Москве.\n"
            "Флуд, ссылки и повторы не считаются. Подарки отправляет владелец.\n\n"
            f"До {activity.finish_time(start)} МСК. Проверь счёт командой «активность».")


async def _deliver(bot, quiet):
    owner = OWNER_ID or state_get("owner_id")
    for field, target in (("chat_sent", CHAT_ID), ("owner_sent", owner)):
        if not target:
            continue
        rows = db.execute(f"SELECT rowid, * FROM activity_bears WHERE chat=? AND {field}=0 "
                          "ORDER BY start, rowid LIMIT 5", (CHAT_ID,)).fetchall()
        for row in rows:
            uid = row["uid"]
            user = urow(uid)
            who = link(uid, user["name"] if user else str(uid))
            count = row["tier"] * activity.ENTRY
            text = (f"🧸 {who}, поздравляем! За {count} сообщений тебе полагается "
                    + ("второй мишка!" if row["tier"] == 2 else "мишка!")
                    + "\n\nПодарок отправит владелец.")
            if field == "owner_sent":
                text = (f"🧸 <b>Отправь мишку</b>\n\n{who} · ID <code>{uid}</code>\n"
                        f"{count} сообщений · {row['day']} МСК\nЗаявка №{row['rowid']}")
            try:
                await bot.send_message(int(target), text, parse_mode=HTML, disable_notification=quiet)
            except Exception:
                log.exception("Не отправлено уведомление о мишке %s", row["rowid"])
                break
            with db:
                db.execute(f"UPDATE activity_bears SET {field}=1 WHERE rowid=?", (row["rowid"],))


@themed("news")
async def _quote_result(bot, chat, date):
    row = db.execute("SELECT day,mid,COUNT(*) n FROM quote_votes WHERE chat=? AND day<? "
                     "GROUP BY day,mid ORDER BY day DESC,n DESC,mid LIMIT 1", (chat, date)).fetchone()
    if not row:
        return
    from telegram import ReplyParameters
    from telegram.error import BadRequest
    from services.hub_art import quote_result
    caption = f"💬 Цитата дня за {row['day']} · голосов: {row['n']}"
    rp = ReplyParameters(message_id=row["mid"], allow_sending_without_reply=False)
    try:
        async with _render:
            data = await asyncio.to_thread(quote_result, row["day"], row["n"])
    except Exception:
        log.exception("Цитата: карточка")
        data = None
    try:
        if data:
            await bot.send_photo(chat, data, caption=caption, reply_parameters=rp)
        else:
            await bot.send_message(chat, caption, reply_parameters=rp)
    except BadRequest as exc:
        if "not found" not in str(exc).lower():
            try:
                await bot.send_message(chat, caption, reply_parameters=rp)
            except BadRequest as retry:
                if "not found" not in str(retry).lower():
                    raise
    with db:
        db.execute("DELETE FROM quote_votes WHERE chat=? AND day<?", (chat, date))


@themed("news")
async def activity_tick(bot):
    ts = int(time.time())
    start = activity.cycle(CHAT_ID, ts)
    n = now()
    quiet = QUIET_HOURS[0] <= n.hour < QUIET_HOURS[1]
    activity.reconcile(CHAT_ID, start, ts)
    await _deliver(bot, quiet)
    slot = (ts - start) // activity.REPORT
    previous = db.execute("SELECT report FROM activity_cycles WHERE chat=?", (CHAT_ID,)).fetchone()[0]
    if not quiet and slot > previous:
        msg = _rules(CHAT_ID, start)
        await bot.send_message(CHAT_ID, msg, parse_mode=HTML)
        with db:
            db.execute("UPDATE activity_cycles SET report=? WHERE chat=?", (slot, CHAT_ID))
    if not quiet:
        for chat in ALLOWED:
            await _quote_result(bot, chat, today())


@themed("news")
async def handle_activity(update, context, low):
    me, msg, chat = update.effective_user, update.effective_message, update.effective_chat.id
    if low in ("активность", "раздача", "итоги раздачи", "раздача итоги"):
        ts = int(time.time())
        start = activity.cycle(chat, ts)
        count = activity.progress(chat, me.id)
        bears = activity.earned(chat, start, me.id)
        goal = min(2, bears + 1) * activity.ENTRY
        if low in ("итоги раздачи", "раздача итоги"):
            users, ready = activity.totals(chat)
            await reply(update, _demo(chat) + f"🧸 Цель выполнили {ready} из {users} участников.\n"
                        f"Цикл завершится {activity.finish_time(start)} МСК.")
            return True
        status = (f"Осталось сообщений · {goal-count}" if count < goal else
                  "Обе цели выполнены!" if bears == 2 else "Цель достигнута! Действует дневной лимит.")
        caption = (f"{link(me.id, disp(me))} · {count} сообщений\n{status}\n\n" + _rules(chat, start))
        from handlers.flow_ui import present
        from services.hub_art import contest
        await present(update, caption, render=contest, args=(count, activity.finish_time(start), bears))
    elif low == "битва мнений":
        day = today()
        key = f"opinion_{chat}"
        from database.state import state_get, state_set
        if state_get(key) == day:
            await reply(update, "Сегодняшняя битва уже началась. Новая тема будет завтра.")
        else:
            question, a, b = TOPICS[now().date().toordinal() % len(TOPICS)]
            await context.bot.send_poll(chat, question, [a, b], is_anonymous=True)
            state_set(key, day)
    elif low in ("цитата дня", "цитата"):
        target = msg.reply_to_message
        author = target.from_user if target else None
        if (not author or author.is_bot or author.id == me.id or not target.text or target.sender_chat
                or target.chat_id != chat or target.forward_origin or target.message_id <= 0):
            await reply(update, "Ответь словом «цитата» на сообщение другого участника.\n\nУ тебя один голос в день. Свой выбор можно изменить.")
        else:
            with db:
                db.execute("INSERT INTO quote_votes VALUES(?,?,?,?) ON CONFLICT(chat,day,uid) "
                           "DO UPDATE SET mid=excluded.mid", (chat, today(), me.id, target.message_id))
            from services.battlepass import daily
            bonus = daily(me.id, "quote")
            await reply(update, "✅ Голос засчитан. Утром узнаем, чья фраза стала цитатой дня." +
                        ("\n\nПасс · +20 очков" if bonus else ""))
    elif low == "правда или действие":
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=f"talk:{me.id}:{kind}")
                                    for label, kind in (("Правда", "truth"), ("Действие", "dare"))]])
        await reply(update, f"{link(me.id, disp(me))}, выбирай. Любое задание можно пропустить.", reply_markup=kb)
    else:
        return False
    return True


@themed("news")
async def on_talk_btn(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if (not q.message or q.message.chat_id not in ALLOWED or len(parts) != 3 or
            parts[1] != str(q.from_user.id) or parts[2] not in PROMPTS):
        return await q.answer("Начни свою игру командой «правда или действие».")
    await q.answer()
    label = "Правда" if parts[2] == "truth" else "Действие"
    prompt = random.choice(PROMPTS[parts[2]])
    await q.edit_message_text(f"{link(q.from_user.id, disp(q.from_user))} · <b>{label}</b>\n{esc(prompt)}",
                              parse_mode=HTML)
