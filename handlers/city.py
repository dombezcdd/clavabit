"""Городские новости, личные подписки и расписание."""
from datetime import datetime
from html import escape
import logging
import math

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as KB, WebAppInfo
from telegram.error import Forbidden, RetryAfter, TelegramError

from config import CHAT_ID, EXCHANGE_URL, QUIET_HOURS, TZ
from core.utils import now
from database.db import db
from services.callbacks import acknowledge
from database.state import state_get
from services import city
from services.market_stories import STORIES, recent

log = logging.getLogger(__name__)
PAGES = {"газета": "paper", "карта города": "map", "город": "map", "компании": "list",
         "мои подписки": "subs", "подписки": "subs", "пресса": "press",
         "пресс-конференция": "press", "пресс конференция": "press"}
PREFIX = "stk:city:"


def quiet(hour):
    a,b = QUIET_HOURS
    return a <= hour < b if a <= b else hour >= a or hour < b


def symbol(value):
    return next((s for s,c in city.COMPANIES.items()
                 if value.casefold() in (s.casefold(),c[0].casefold())), None)


def deep(bot, page):
    return f"https://t.me/{bot.username}?start=exchange_city_{page}"


def cb(label, action):
    return B(label, callback_data=PREFIX+action)


def public_buttons(bot, sym=None):
    rows = [[cb("Газета","open:paper"),cb("Карта города","open:map")],
            [cb("Событие","open:event"),cb("Встречи","open:press")]]
    if sym:
        rows.insert(0,[cb("Профиль · "+city.COMPANIES[sym][0],"open:"+sym)])
    return KB(rows)


def moment(at):
    return datetime.fromtimestamp(at,TZ).strftime("%d.%m.%Y %H:%M МСК")


def press_list(ts):
    lines = ["🎙 <b>Пресс-конференции</b>"]
    for number,sym,topic,at,_ in city.agenda(db,ts,8):
        status = "Сейчас" if at<=ts else moment(at)
        lines.append(f"<b>№{number} · {sym}</b> · {status}\n{escape(topic)}")
    if len(lines)==1:
        lines.append("Пока встреч нет.")
    return "\n\n".join(lines)


def profile(sym):
    name,area,place,director,about,team,achievement,count,_ = city.COMPANIES[sym]
    return (f"<b>{name} · {sym}</b>\n{area} · {place}\n\n{about}\n\n"
            f"Директор · {director}\nВ команде · {count} чел. ({team})\n\n"
            f"<b>Достижение</b>\n{achievement}")


AREAS = {"tech":"Технопарк", "center":"Центр", "quay":"Набережная", "park":"Парк"}
PAGES.update({"событие города":"event", "события города":"event", "новости города":"paper",
              "пресс-конференции":"press"})
PAGES.update({"район "+area.lower():key for key,area in AREAS.items()})
PUBLIC = (set(PAGES.values()) | set(city.COMPANIES)) - {"subs"}


def district(sym):
    return next(key for key,name in AREAS.items() if city.COMPANIES[sym][1]==name)


def pairs(buttons):
    return [buttons[i:i+2] for i in range(0,len(buttons),2)]


def card(bot, uid, page, *, private=False):
    """Render a text card. Only private chats can include personal data or Web Apps."""
    current = now()
    ts = int(current.timestamp())
    data = city.issue(db,CHAT_ID,current)
    idx,started = data["event"]
    event_sym,title,summary,final = city.INCIDENTS[idx]
    active = started<=ts<started+3600
    stories = [(STORIES[n][:2],STORIES[n][2+b]) for n,b,_ in data["news"]]
    subs = city.following(db,uid) if private else set()
    rows = []
    app_page = page

    def go(label, target):
        return cb(label,("view:" if private else f"g:{uid}:")+target)

    def company_button(s):
        marker = "⚡ " if active and s==event_sym else "✓ " if s in subs else ""
        return go(marker+city.COMPANIES[s][0],s)

    if page in city.COMPANIES:
        body = profile(page)
        area = district(page)
        if page==event_sym:
            body += "\n\n"+("⚡ Сейчас" if active else "Итог дня")+" · "+escape(title)
            rows.append([go("Читать о событии","event")])
        latest = next((headline for symbols,headline in stories if page in symbols),None)
        if latest:
            body += "\n\n<b>Последняя новость</b>\n"+escape(latest)
        for sym,topic,at in data["press"]:
            if sym==page:
                body += f"\n\n🎙 <b>{moment(at)}</b>\n{escape(topic)}"
                break
        if private:
            if page in subs:
                rows.append([cb("Отписаться", "off:"+page)])
            else:
                rows.append([cb("Подписаться на новости", "on:"+page)])
            body += "\n\nВ личку приходят итоги новостей компании и сообщения о событиях с её участием."
        else:
            rows.append([B("🔔 Подписка в личке",url=deep(bot,page))])
        rows.append([go("‹ "+AREAS[area],area)])
    elif page in AREAS:
        members = [s for s,c in city.COMPANIES.items() if c[1]==AREAS[page]]
        body = "📍 <b>"+AREAS[page]+"</b>\n\n" + "\n\n".join(
            f"<b>{s} · {city.COMPANIES[s][0]}</b>\n{city.COMPANIES[s][2]}" for s in members)
        if active and event_sym in members:
            body += "\n\n⚡ "+escape(title)
        rows.extend(pairs([company_button(s) for s in members]))
        app_page = "map"
    elif page=="event":
        label = "⚡ Сейчас в городе" if active else "✅ Событие завершено"
        body = (f"<b>{label}</b>\n{city.COMPANIES[event_sym][1]} · {moment(started)}\n\n"
                f"<b>{escape(title)}</b>\n{escape(summary)}")
        if active:
            body += "\n\nИтог в "+datetime.fromtimestamp(started+3600,TZ).strftime("%H:%M МСК")
        else:
            body += "\n\n<b>Чем закончилось</b>\n"+escape(final)
        rows.append([company_button(event_sym),go("Район",district(event_sym))])
        app_page = "paper"
    elif page in ("list","subs"):
        chosen = [s for s in city.COMPANIES if s in subs or page=="list"]
        body = "<b>Мои подписки</b>" if page=="subs" else "<b>Компании города</b>"
        body += "\n\nВыбери компанию, чтобы открыть профиль." if chosen else "\n\nТы пока ни на кого не подписан."
        rows.extend(pairs([company_button(s) for s in chosen]))
        app_page = "list"
    elif page=="press":
        body = press_list(ts)
        app_page = "paper"
    elif page=="paper":
        body = city.newspaper(data,TZ)
        symbols = dict.fromkeys(s for pair,_ in stories for s in pair)
        rows.extend(pairs([company_button(s) for s in symbols]))
        if active:
            body += "\n\n⚡ "+escape(title)
    else:
        body = ("🗺 <b>Карта города</b>\n\n"
                "Технопарк · Чипы и электроника\n"
                "Центр · Сервисы и кофейни\n"
                "Набережная · Транспорт и доставка\n"
                "Парк · Клубы и фестивали\n\nВыбери район, затем здание.")
        if active:
            body += "\n\n⚡ "+escape(title)
        rows.extend(pairs([go(("⚡ " if active and key==district(event_sym) else "")+name,key)
                           for key,name in AREAS.items()]))
        app_page = "map"
    rows.append([go("Карта","map"),go("Газета","paper"),go("Событие","event")])
    rows.append([go("Компании","list"),go("Встречи","press")])
    if private:
        rows.append([go(f"Подписки · {len(subs)}","subs")])
        if EXCHANGE_URL and EXCHANGE_URL.startswith("https://"):
            try:
                url = city.link(EXCHANGE_URL,bot.username,data,app_page)
            except ValueError:
                log.warning("Город · адрес Mini App недоступен")
            else:
                if len(url.encode("utf-8"))<=2000:
                    rows.append([B("Открыть Mini App ↗",web_app=WebAppInfo(url=url))])
    return dict(text=body,reply_markup=KB(rows),parse_mode="HTML",disable_web_page_preview=True)


def private_card(bot, uid, page):
    return card(bot,uid,page,private=True)


async def open_private(update, context, page):
    user = update.effective_user
    if update.effective_chat.type != "private" or update.effective_chat.id != user.id:
        return
    city.setup(db)
    return await update.effective_message.reply_text(**private_card(context.bot,user.id,page))


async def _edit(q, **kwargs):
    try:
        await q.edit_message_text(**kwargs)
    except TelegramError as exc:
        if "message is not modified" not in str(exc).lower():
            raise


async def _in_group(q, context, action, value):
    if q.message.chat_id!=CHAT_ID or q.message.chat.type not in ("group","supergroup"):
        return await acknowledge(q,"Открой город в основном чате.")
    user = q.from_user
    if action=="g":
        caller,_,page = value.partition(":")
        if caller!=str(user.id):
            return await acknowledge(q,"Это меню другого участника. Напиши «город», чтобы открыть своё.",show_alert=True)
        if page in PUBLIC:
            city.setup(db)
            await acknowledge(q)
            return await _edit(q,**card(context.bot,user.id,page))
    elif action=="open" and value in PUBLIC:
        # Keep the original broadcast or exchange card intact.
        ts = int(now().timestamp())
        if context.user_data.get("city_open_after",0)>ts:
            return await acknowledge(q,"Твоё меню уже открыто. Подожди несколько секунд.")
        context.user_data["city_open_after"] = ts+8
        city.setup(db)
        await acknowledge(q)
        return await q.message.reply_text(**card(context.bot,user.id,value))
    return await acknowledge(q,"Личные действия доступны в переписке с ботом.",show_alert=True)


async def handle_text(update, context, low, text):
    page = PAGES.get(low)
    private = update.effective_chat.type=="private"
    if not private and update.effective_chat.id!=CHAT_ID:
        return False
    msg = update.effective_message
    if private and update.effective_chat.id!=update.effective_user.id:
        return False
    if low.startswith("компания "):
        page = symbol(low.partition(" ")[2].strip())
        if not page:
            return False
    if not page:
        return False
    if private:
        await open_private(update,context,page)
        return True
    if page=="subs":
        await msg.reply_text("Список подписок виден только тебе в личке с ботом.",
                             reply_markup=KB([[B("Мои подписки",url=deep(context.bot,"subs"))]]))
        return True
    city.setup(db)
    user = update.effective_user
    await msg.reply_text(**card(context.bot,user.id,page))
    return True


async def on_button(update, context):
    q = update.callback_query
    user = q.from_user
    if not q.message or user.is_bot or not isinstance(q.data,str) or not q.data.startswith(PREFIX):
        return await acknowledge(q)
    action,_,value = q.data[len(PREFIX):].partition(":")
    if q.message.chat.type!="private":
        return await _in_group(q,context,action,value)
    if q.message.chat_id!=user.id:
        return await acknowledge(q,"Только в личке с ботом.",show_alert=True)
    city.setup(db)
    ts = int(now().timestamp())
    if action in ("on","off") and value in city.COMPANIES:
        city.follow(db,user.id,value,action=="on",ts)
        await acknowledge(q,"Подписка включена" if action=="on" else "Подписка отключена")
    elif action=="view" and (value in city.COMPANIES or value in PAGES.values()):
        await acknowledge(q)
    else:
        return await acknowledge(q,"Открой меню заново.")
    await _edit(q,**private_card(context.bot,user.id,value))


async def _deliver(bot, dest, key, ts, body, buttons=None, edit=None):
    if not city.claim(db,dest,key,ts):
        return
    try:
        kwargs = dict(chat_id=dest,text=body,reply_markup=buttons,parse_mode="HTML",
                      disable_web_page_preview=True)
        if edit is None:
            result = await bot.send_message(**kwargs,disable_notification=True)
        else:
            result = await bot.edit_message_text(**kwargs,message_id=edit)
    except RetryAfter as exc:
        wait = exc.retry_after
        seconds = wait.total_seconds() if hasattr(wait,"total_seconds") else wait
        city.record(db,dest,key,"retry",due=ts+math.ceil(seconds)+1)
        return False
    except Forbidden:
        city.record(db,dest,key,"blocked")
        if dest>0:
            with db:
                db.execute("DELETE FROM city_follow WHERE uid=?",(dest,))
    except TelegramError as exc:
        # A timeout can mean the server accepted the message. Do not send a duplicate.
        city.record(db,dest,key,"unknown")
        log.warning("Город · %s · %s",key,type(exc).__name__)
    else:
        city.record(db,dest,key,"sent",getattr(result,"message_id",edit))
    return True


def _press_header(sym, topic):
    return f"🎙 <b>Пресс-конференция · {city.COMPANIES[sym][0]}</b>\n\n{escape(topic)}"


def _event_header(sym, title):
    return f"<b>{title}</b>\n{city.COMPANIES[sym][1]} · {sym}"


async def _finish_pending(bot, ts):
    # Recover unfinished edits from a previous run, even after the next day's event.
    rows = db.execute("""SELECT d.item,d.mid FROM city_delivery d
        LEFT JOIN city_delivery f ON f.dest=d.dest AND f.item=d.item||':end'
        WHERE d.dest=? AND d.status='sent' AND d.mid IS NOT NULL
          AND (d.item GLOB 'press:*' OR d.item GLOB 'incident:*')
          AND d.item NOT LIKE '%:end' AND (f.item IS NULL OR (f.status='retry' AND f.due<=?))
        ORDER BY d.ts""",(CHAT_ID,ts)).fetchall()
    for key,mid in rows:
        kind,_,value = key.partition(":")
        buttons = None
        if kind=="press":
            row = db.execute("SELECT sym,topic,starts FROM city_press WHERE id=?",(int(value),)).fetchone()
            if not row or ts<row[2]+city.PRESS_MINUTES*60:
                continue
            body = _press_header(row[0],row[1])+"\n\nВстреча завершена. Ответы остались в чате."
        else:
            at = int(value)
            if ts<at+3600:
                continue
            idx,_ = city.incident(datetime.fromtimestamp(at,TZ))
            sym,title,_,final = city.INCIDENTS[idx]
            body = "✅ Завершено · Игровой город\n\n"+_event_header(sym,title)+"\n\n"+final
            buttons = public_buttons(bot,sym)
        await _deliver(bot,CHAT_ID,key+":end",ts,body,buttons,edit=mid)


async def _notify(bot, symbols, start, key, ts, title):
    # One message per story even if both companies are followed.
    rows = db.execute("""SELECT DISTINCT f.uid FROM city_follow f
        LEFT JOIN city_delivery d ON d.dest=f.uid AND d.item=?
        WHERE f.sym IN (?,?) AND f.since<=? AND
          (d.item IS NULL OR (d.status='retry' AND d.due<=?))
        ORDER BY f.uid LIMIT 10""",(key,symbols[0],symbols[-1],start,ts)).fetchall()
    buttons = KB([[cb(sym,"view:"+sym) for sym in symbols],[cb("Мои подписки","view:subs")]])
    for (uid,) in rows:
        if not db.execute("SELECT 1 FROM city_follow WHERE uid=? AND sym IN (?,?) AND since<=?",
                          (uid,symbols[0],symbols[-1],start)).fetchone():
            continue
        if await _deliver(bot,uid,key,ts,title,buttons) is False:
            break


async def city_tick(bot):
    current = now()
    ts = int(current.timestamp())
    city.setup(db)
    with db:
        db.execute("DELETE FROM city_delivery WHERE ts<?",(ts-7*86400,))
        db.execute("DELETE FROM city_press WHERE starts<?",(ts-7*86400,))
    await _finish_pending(bot,ts)
    if quiet(current.hour):
        return
    for number,sym,topic,at,owner in city.agenda(db,ts,1):
        if at>ts or str(state_get("owner_id"))!=str(owner):
            continue
        key = f"press:{number}"
        end = at + city.PRESS_MINUTES*60
        await _deliver(bot,CHAT_ID,key,ts,_press_header(sym,topic)+
                       f"\n\nВладелец отвечает до {datetime.fromtimestamp(end,TZ):%H:%M} МСК."
                       "\nЗадавай вопрос ответом на это сообщение.")
    if current.hour==city.PAPER_HOUR and current.minute<15:
        await _deliver(bot,CHAT_ID,"paper:"+current.date().isoformat(),ts,
                       city.newspaper(city.issue(db,CHAT_ID,current),TZ),public_buttons(bot))
    idx,at = city.incident(current)
    sym,title,summary,_ = city.INCIDENTS[idx]
    key = f"incident:{at}"
    headline = _event_header(sym,title)
    if 0<=ts-at<900:
        body = "⚡ Событие в игровом городе\n\n"+headline+"\n\n"+summary
        await _deliver(bot,CHAT_ID,key,ts,body,public_buttons(bot,sym))
        await _notify(bot,(sym,),at,key,ts,body)
    for story in recent(db,1):
        if story.phase==2 and 0<=ts-story.updated<900:
            await _notify(bot,story.symbols,story.updated,f"news:{story.number}",ts,
                          "<b>Новости компаний · "+" и ".join(story.symbols)+"</b>\n\n"+escape(story.title))
