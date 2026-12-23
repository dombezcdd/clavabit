"""Публикация двух этапов игровых новостей в основном чате."""
from datetime import datetime, timedelta
from html import escape
import logging
import math

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyParameters
from telegram.error import RetryAfter, TelegramError
from services.market_stories import STORIES, recent
from services import market_desk as desk

log = logging.getLogger(__name__)
MAX_AGE = 600


def _quiet(hour, period):
    start, end = period
    return start <= hour < end if start <= end else hour >= start or hour < end


def _change(symbol, first, last):
    delta = (last / first - 1) * 100
    pct = f"{delta:+.2f}" if abs(delta) >= .005 else "0.00"
    return f"<b>{escape(symbol)}</b> {pct.replace('.', ',').replace('-', '−')}%"


def _message(story, replying):
    a, b = story.symbols
    heading = "📰 Новости биржи" if not story.branch else "🗞 Чем всё закончилось"
    lines = [f"<b>{heading}</b> · {a} и {b}"]
    if story.branch and not replying:
        lines.append(escape(STORIES[story.episode][2]))
    lines.append(escape(story.title))
    lines.append("С начала истории\n" + _change(a, story.a0, story.a) + "   " +
                 _change(b, story.b0, story.b))
    return "\n\n".join(lines)


def _claim(db, key, ts):
    """Claim before the first await. Unknown delivery must never be replayed blindly."""
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS market_chat_posts(
            chat INTEGER NOT NULL, story INTEGER NOT NULL, part INTEGER NOT NULL,
            status TEXT NOT NULL, due INTEGER NOT NULL DEFAULT 0, mid INTEGER,
            PRIMARY KEY(chat,story,part))""")
        claimed = db.execute("""INSERT INTO market_chat_posts(chat,story,part,status)
            VALUES(?,?,?,'sending') ON CONFLICT(chat,story,part) DO UPDATE SET status='sending'
            WHERE status='retry' AND due<=?""", (*key, ts))
        if not claimed.rowcount:
            return False, None
        chat, number, part = key
        db.execute("DELETE FROM market_chat_posts WHERE chat=? AND story<=?", (chat, number-56))
        first = db.execute("""SELECT mid FROM market_chat_posts
            WHERE chat=? AND story=? AND part=0 AND status='sent'""", (chat, number)).fetchone() if part else None
        return True, first[0] if first else None


def _record(db, key, status, mid=None, due=0, deadline=None):
    with db:
        db.execute("""UPDATE market_chat_posts SET status=?,mid=?,due=?
            WHERE chat=? AND story=? AND part=? AND status='sending'""", (status, mid, due, *key))
        if status == "sent" and deadline is not None:
            desk.register(db, key, mid, deadline)


def _chart_rows(username, story):
    if not username:
        return []
    return [[InlineKeyboardButton(f"📊 {symbol}", url=f"https://t.me/{username}?start=exchange_{symbol}")
             for symbol in story.symbols]]


async def publish(bot, db, chat, current, quiet_hours):
    if not chat:
        return
    story = next(iter(recent(db, 1)), None)
    closed = desk.close_due(db, chat, current, story)
    if closed:
        number, mid = closed
        rows = _chart_rows(bot.username, story) if story and number == story.number else []
        try:
            await bot.edit_message_reply_markup(chat_id=chat, message_id=mid,
                                                reply_markup=InlineKeyboardMarkup(rows) if rows else None)
        except TelegramError:
            # Closed server-side even if Telegram no longer lets us edit the original.
            log.info("Не удалось убрать кнопки выпуска %s", number)
    if not story or story.phase not in (0, 2) or _quiet(current.hour, quiet_hours):
        return
    ts = int(current.timestamp())
    if not 0 <= ts - story.updated < MAX_AGE:
        return
    if _quiet(datetime.fromtimestamp(story.updated, current.tzinfo).hour, quiet_hours):
        return
    key = (chat, story.number, story.phase)
    claimed, first_id = _claim(db, key, ts)
    if not claimed:
        return
    reply = ReplyParameters(message_id=first_id, allow_sending_without_reply=True) if first_id else None
    text = _message(story, bool(first_id))
    rows = []
    deadline = None
    if story.phase == 0 and story.episode in desk.ANGLES:
        end = desk.cutoff(story, current.tzinfo)
        # Never offer a vote when its follow-up is scheduled during quiet hours.
        if current < end and not _quiet(end.hour, quiet_hours) and not _quiet((end+timedelta(minutes=3)).hour, quiet_hours):
            deadline = int(end.timestamp())
            question, rows = desk.prompt(story, current.tzinfo)
            text += "\n\n" + question
    elif story.phase == 2:
        outcome = desk.result(db, chat, story)
        if outcome:
            text += "\n\n" + outcome
    rows.extend(_chart_rows(bot.username, story))
    buttons = InlineKeyboardMarkup(rows) if rows else None
    try:
        posted = await bot.send_message(
            chat_id=chat, text=text, parse_mode="HTML",
            reply_markup=buttons, reply_parameters=reply, disable_notification=True,
        )
    except RetryAfter as exc:
        # A rate-limit rejection is explicit. Never retry a timeout with an uncertain result.
        delay = exc.retry_after
        seconds = delay.total_seconds() if hasattr(delay, "total_seconds") else float(delay)
        _record(db, key, "retry", due=ts + max(1, math.ceil(seconds)))
    except TelegramError as exc:
        _record(db, key, "unconfirmed")
        log.warning("Доставка новости биржи %s/%s не подтверждена (%s)",
                    story.number, story.phase, type(exc).__name__)
    else:
        _record(db, key, "sent", mid=posted.message_id, deadline=deadline)
