"""Команды для общения, подведение итогов и карточка раздачи."""
import asyncio
import json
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
    return (_demo(chat) + "🎁 <b>Раздача за 48 часов</b>\n\n"
            "Напиши от 200 сообщений за два дня. Бот случайно выберет до двух победителей.\n\n"
            "🧸 От 200 до 499 сообщений · мишка\n🌹 От 500 сообщений · роза\n\n"
            "Шансы у всех равны. Флуд и повторы не считаются.\n\n"
            f"Итоги {activity.finish_time(start)} по Москве.\nЧтобы проверить прогресс, напиши «раздача».")


def _result(row):
    lines = [_demo(row["chat"]) + f"🎁 <b>Итоги раздачи</b> · {activity.finish_time(row['start'])}",
             f"\nПрошли порог · {row['eligible']}"]
    for uid, count in json.loads(row["winners"]):
        user = urow(uid)
        lines.append(f"{link(uid, user['name'] if user else str(uid))} · {count} · {activity.prize(count)}")
    if not row["eligible"]:
        lines.append("Никто не набрал 200 сообщений.")
    elif row["chat"] == CHAT_ID:
        lines.append("Подарки вручит владелец чата.")
    return "\n".join(lines)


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
    row = db.execute("SELECT * FROM activity_results WHERE chat=? AND sent=0 ORDER BY start LIMIT 1",
                     (CHAT_ID,)).fetchone()
    slot = (ts - start) // activity.REPORT
    previous = db.execute("SELECT report FROM activity_cycles WHERE chat=?", (CHAT_ID,)).fetchone()[0]
    if row:
        await bot.send_message(CHAT_ID, _result(row) + "\n\n" + _rules(CHAT_ID, start),
                               parse_mode=HTML, disable_notification=quiet)
        with db:
            db.execute("UPDATE activity_results SET sent=1 WHERE chat=? AND start=?", (CHAT_ID, row["start"]))
            db.execute("UPDATE activity_cycles SET report=? WHERE chat=?", (slot, CHAT_ID))
    elif not quiet and slot > previous:
        msg = _rules(CHAT_ID, start)
        if previous >= 0:
            users, ready = activity.totals(CHAT_ID)
            msg = (f"🎁 <b>Раздача</b> · прошли порог {ready} из {users} участников.\n"
                   f"Итоги {activity.finish_time(start)} по Москве.\n\nПроверь прогресс командой «раздача».")
        await bot.send_message(CHAT_ID, msg, parse_mode=HTML)
        with db:
            db.execute("UPDATE activity_cycles SET report=? WHERE chat=?", (slot, CHAT_ID))
    if not quiet:
        for chat in ALLOWED:
            await _quote_result(bot, chat, today())


@themed("news")
async def handle_activity(update, context, low):
    me, msg, chat = update.effective_user, update.effective_message, update.effective_chat.id
    if low == "раздача":
        start = activity.cycle(chat, int(time.time()))
        count = activity.progress(chat, me.id)
        caption = (_rules(chat, start) + f"\n{link(me.id, disp(me))} · учтено {count}. " +
                   (f"До участия ещё {activity.ENTRY-count}." if count < activity.ENTRY else "Ты участвуешь!"))
        from handlers.flow_ui import present
        from services.hub_art import contest
        await present(update, caption, render=contest, args=(count, activity.finish_time(start)))
    elif low in ("итоги раздачи", "раздача итоги"):
        row = db.execute("SELECT * FROM activity_results WHERE chat=? ORDER BY start DESC LIMIT 1",
                         (chat,)).fetchone()
        await reply(update, _result(row) if row else "Первая раздача ещё идёт.")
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
