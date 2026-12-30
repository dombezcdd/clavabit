"""Clavabit World. Group panels and a private, one-intent Telegram Web App."""
import asyncio
import logging
import re

from telegram import (InlineKeyboardButton as B, InlineKeyboardMarkup, InputMediaPhoto,
                      KeyboardButton, ReplyKeyboardMarkup, WebAppInfo)
from telegram.error import TelegramError

from config import ALLOWED, CHAT_ID, TEST_CHAT_ID, WORLD_URL
from core.utils import is_owner, touch
from database.db import db
from services.world import PROJECTS, ROLES, WorldError, _title, run, snapshot
from services.world_bridge import preview_url, make_url, take, ticket, web_action
from services.world_panel import panel, _trim
from services.world_story import CHAPTERS, cost

log = logging.getLogger(__name__)
_render = asyncio.Semaphore(2)
VIEWS = {"мой участок":"plot","дома":"plot","мой двор":"plot","магазин домов":"plot",
         "вокзал":"rail","железные дороги":"rail","выставки":"expo","выставка города":"expo",
         "альбом города":"album","проекты города":"projects","голосование жителей":"projects",
         "страна": "main", "моя страна": "country", "страны": "main",
         "карта мира": "main", "мир стран": "main", "моя столица": "city",
         "стройка города": "city", "работа в городе": "jobs", "жители": "resident",
         "письма жителей": "resident", "власть страны": "government",
         "выборы страны": "ballot", "дипломатия": "diplomacy", "газета мира": "news",
         "топ стран": "rank", "паспорт страны": "passport", "мой паспорт": "passport",
         "создать страну": "found", "карта стран": "main", "мировая газета": "news"}
ROLES_CMD = {"назначить мэра": "mayor", "назначить министра финансов": "finance",
             "назначить министра развития": "minister", "снять министра": "none"}
_PRIVATE = "cw_private_source"
CONFIRM = {"place","station","poll","support","publish","create", "build", "migrate", "join", "house", "contribute", "choose", "border",
           "transfer", "appoint", "remove", "trade", "raid", "digest", "election", "vote"}
IDENTITY = {"view", "profile", "open"}


def _key(chat):
    return "test" if TEST_CHAT_ID and chat == TEST_CHAT_ID else "main"


async def _scope(update, context, chat=None):
    """The chat in the private link is a request, never proof of membership."""
    u, here = update.effective_user, update.effective_chat
    if not u or u.is_bot or not here:
        raise WorldError("Нужен профиль участника.")
    if here.type == "private":
        chat = chat or context.user_data.get(_PRIVATE, CHAT_ID)
        if chat not in ALLOWED:
            raise WorldError("Выбери группу заново.")
        try:
            member = await context.bot.get_chat_member(chat, u.id)
        except TelegramError:
            raise WorldError("Не удалось проверить участие в группе. Открой «страна» в самом чате.") from None
        if member.status not in ("creator", "administrator", "member") and not (
                member.status == "restricted" and member.is_member):
            raise WorldError("Эта карта доступна только участникам группы.")
        context.user_data[_PRIVATE] = chat
    elif here.id not in ALLOWED or (chat is not None and chat != here.id):
        raise WorldError("Для этой группы карта недоступна.")
    else:
        chat = here.id
    return chat


def _keyboard(update, context, chat, revision, rows, current):
    uid, source = update.effective_user.id, update.effective_chat.id
    operations = []
    key = ticket(uid, chat, source, revision, operations)
    keys = []
    for row in rows:
        buttons = []
        for label, action, args in row:
            if action == "public_url":
                buttons.append(B(label,url=args["url"]))
            elif action == "open" and source == chat:
                dest = f"https://t.me/{context.bot.username}?start=cw_{_key(chat)}"
                buttons.append(B(label, url=dest))
            else:
                operations.append((action, args, current))
                buttons.append(B(label, callback_data=f"cw:{key}:{len(operations)-1}"))
        if buttons:
            keys.append(buttons)
    return InlineKeyboardMarkup(keys)


async def _art(state, spec, chat, update, context):
    if not spec:
        return None
    uid = update.effective_user.id
    from services.world_art import map_card, country_card
    async with _render:
        if spec[0] == "map":
            return await asyncio.to_thread(map_card, state, spec[1], spec[2])
        if spec[0] == "passport":
            from services.profile_flow import card
            return await card(context.bot, uid, chat_id=chat)
        if spec[0] == "country":
            from services.profile_flow import background
            return await asyncio.to_thread(country_card, state, spec[1], background(uid))
        if spec[0] == "plot":
            from services.world_homes import plot_card
            return await asyncio.to_thread(plot_card, spec[1])
        if spec[0] == "postcard":
            from services.world_district import district_card
            return await asyncio.to_thread(district_card, spec[1], True)
        if spec[0] == "city":
            from services.world_district import district_card
            return await asyncio.to_thread(district_card, state["countries"][str(spec[1])])


async def _post(update, context, chat, state, text, rows, current, art=None):
    text = _trim(text, 1018)
    q, msg = update.callback_query, update.effective_message
    keyboard = _keyboard(update, context, chat, state["rev"], rows, current)
    data = None
    if art:
        try:
            data = await _art(state, art, chat, update, context)
        except Exception:
            log.exception("World · карточка недоступна")
    # Keep one panel for the whole interaction, including text-only sections.
    if q:
        if data and (msg.photo or msg.text):
            try:
                return await q.edit_message_media(
                    media=InputMediaPhoto(data, caption=text, parse_mode=None), reply_markup=keyboard)
            except TelegramError:
                data.seek(0)
        if msg.photo and not data:
            return await q.edit_message_caption(caption=text, reply_markup=keyboard, parse_mode=None)
        if msg.text and not data:
            return await q.edit_message_text(text, reply_markup=keyboard, parse_mode=None)
    if data:
        try:
            return await msg.reply_photo(data, caption=text, reply_markup=keyboard, parse_mode=None)
        except TelegramError as exc:
            from telegram.error import BadRequest
            if not isinstance(exc, BadRequest):
                raise
            log.warning("World · Telegram отклонил карточку")
    return await msg.reply_text(text, reply_markup=keyboard, parse_mode=None)


async def _show(update, context, chat, view="main", arg=0, notice="", state=None):
    user = update.effective_user
    private = update.effective_chat.type == "private"
    state = state or snapshot(db, chat, user.id)
    me = state["members"].get(str(user.id))
    if view == "passport" and me:
        from services.world_press import honors
        c = state["countries"][str(me["country"])]
        role = "Президент" if c["president"] == user.id else ROLES.get(c["roles"].get(str(user.id)), "Гражданин")
        text = f"Паспорт · {c['name']}\nСтолица · {c['capital']}\nДолжность · {role}"
        if c["founder"] == user.id:
            text += "\nОснователь страны"
        if private:
            text += f"\nЛичный счёт · {me['cash']} крон"
        badges = honors(db, chat, user.id)
        if badges:
            text += "\n\n" + "\n".join(badges[:4])
        rows = [[("Моя страна","view",{"view":"country"}),("Мой город","view",{"view":"city"})],
                [("Карта мира","view",{"view":"main"}),("Открыть Mini App","open",{})]]
        art = ("passport",)
    else:
        if view == "passport":
            view, notice = "main", "У тебя пока нет гражданства."
        if view == "country" and not arg and not me:
            view = "main"
        text, rows, art = panel(state, user.id, view, arg, owner=is_owner(user), private=private)
        if view == "city" and me:
            art = ("city", me["country"])
        if private and not any(op == "open" for row in rows for _,op,_ in row):
            rows.append([("Открыть Mini App","open",{})])
    if view == "country" and art and art[0] == "country":
        try:
            url = preview_url(WORLD_URL,state,art[1],_key(chat))
            rows.insert(0,[("Посмотреть в браузере ↗","public_url",{"url":url})])
        except WorldError:
            pass
    if notice:
        text = notice + "\n\n" + text
    await _post(update, context, chat, state, text, rows, (view,arg), art)


async def _open(update, context, chat, mode=None, page=None):
    if update.effective_chat.type != "private":
        raise WorldError("Открой Mini App в личке с ботом.")
    uid = update.effective_user.id
    state = snapshot(db, chat, uid)
    url = make_url(WORLD_URL, state, uid, chat, mode, page)
    kb = ReplyKeyboardMarkup([[KeyboardButton("🌍 Открыть карту", web_app=WebAppInfo(url=url))]],
                             resize_keyboard=True, one_time_keyboard=True)
    label = "Тестовый чат" if chat == TEST_CHAT_ID else "Основной чат"
    await update.effective_message.reply_text(
        f"🌍 Clavabit World · {label}\n\nНажми «Открыть карту» под полем ввода. "
        "Кнопка работает 15 минут и отправляет одно действие. Новая карта · «страна».",
        reply_markup=kb, parse_mode=None)


def _following(op,args):
    if op == "place":
        return "plot",0
    if op in ("support","poll"):
        return "projects",0
    if op in ("station","publish","ride"):
        return {"station":"rail","publish":"expo","ride":"album"}[op],0
    if op in ("work","contribute","house"):
        return "jobs",0
    if op in ("build","repair"):
        return "city",0
    if op in ("choose","next"):
        return "resident",0
    if op in ("candidate","vote","election"):
        return "ballot",0
    if op in ("tax","flag","transfer","appoint"):
        return "government",0
    if op in ("ally","border","trade","defend","raid"):
        return "diplomacy",args.get("id",0)
    if op == "digest":
        return "news",0
    return "country",0


def _description(s,uid,op,a):
    me = s["members"].get(str(uid))
    own = s["countries"].get(str(me["country"])) if me else None
    other = s["countries"].get(str(a.get("id")))
    if op in ("join","migrate") and not other:
        raise WorldError("Страна не найдена.")
    name = other["name"] if other else "страна"
    if op == "place":
        from services.world_homes import description
        if not me:
            raise WorldError("Сначала получи гражданство.")
        return description(me,a)
    if op == "station":
        return "Построить вокзал за 8 000 крон из казны? Союзники с вокзалом смогут приезжать уже сегодня."
    if op == "poll":
        return "Открыть голосование на сутки? Следующее можно начать через неделю."
    if op in ("support","publish"):
        verb = "Отдать единственный голос за" if op=="support" else "Открыть выставку и показать всем городам"
        return f"{verb} «{PROJECTS[a['id']][0]}»?"
    if op == "create":
        if a["mode"] not in ("peace","pvp") or not 0 <= a["flag"] <= 4:
            raise WorldError("Нужны флаг от 1 до 5 и режим мир или пвп.")
        return (f"Основать страну «{_title(a['name'])}»?\nСтолица · {_title(a['capital'])}\n"
                f"Флаг {a['flag']+1} · {'PvP' if a['mode']=='pvp' else 'Песочница'}\n\n"
                "Спишется 5 000 славКоинов. Обратного обмена нет. Одна страна на игрока в чате.")
    if op == "build":
        if not 0 <= a["id"] < len(PROJECTS):
            raise WorldError("Такого здания нет.")
        title, price, sec, _, _ = PROJECTS[a["id"]]
        from services.world_city import price as project_price
        price = project_price(own or {}, a["id"])
        return f"Построить «{title}»?\n\nИз казны уйдёт {price:,} крон. Время · {sec} сек.".replace(","," ")
    if op == "choose":
        step,idx = a["step"],a["choice"]
        if not own or not 0 <= step < len(CHAPTERS) or idx not in (0,1):
            raise WorldError("Недоступная глава.")
        return f"{CHAPTERS[step][4+idx][0]}?\n\nРасход из казны · {cost(own,step,idx)} крон."
    if op in ("vote","transfer","remove","appoint"):
        label = {"vote":"Отдать голос", "transfer":"Передать пост президента",
                 "remove":"Назначить преемника вместо президента",
                 "appoint":ROLES.get(a.get("role"),"Снять назначение")}[op]
        target = s["members"].get(str(a["uid"]),{}).get("name","Игрок")
        return f"{label}?\n\n{target} · ID {a['uid']}"
    if op == "raid":
        return f"Начать поход за флагом страны «{name}»?\nОтряды · "+ " / ".join(map(str,a["units"]))
    if op == "border":
        label = "Открыть" if own and a["id"] in own["closed"] else "Закрыть"
        return f"{label} границу со страной «{name}»?"
    return {"migrate":f"Сменить гражданство на «{name}»? Должность в предыдущей стране освободится.",
            "join":f"Бесплатно вступить в страну «{name}»?\nСтолица · {other['capital']} · {'PvP' if other['mode']=='pvp' else 'Песочница'}",
            "house":"Обставить квартиру за 2 500 крон с личного счёта?",
            "contribute":"Перевести 1 000 личных крон в казну? Взнос нельзя вернуть.",
            "trade":f"Подтвердить обмен ресурсами со страной «{name}»?",
            "election":"Открыть выборы на 24 часа?",
            "digest":"Включить газету для группы в 20:00 МСК?" if a.get("enabled") else "Выключить газету?",
            }.get(op,"Применить действие?")


async def _confirm(update, context, chat, state, op, args, prev):
    text = _description(state, update.effective_user.id, op, args)
    rows = [[("Подтвердить","confirm",{"op":op,"args":args}),
             ("Отмена","view",{"view":prev[0],"arg":prev[1]})]]
    await _post(update, context, chat, state, text, rows, prev)


async def _perform(update, context, chat, rev, op, args, prev=("main",0)):
    user = update.effective_user
    if op == "view":
        return await _show(update, context, chat,args["view"],args.get("arg",0))
    if op == "profile":
        return await _show(update,context,chat,"passport")
    if op == "open":
        return await _open(update, context, chat)
    if op in CONFIRM:
        s = snapshot(db,chat,user.id)
        if s["rev"] != rev:
            raise WorldError("Мир изменился. Открой действие заново.")
        return await _confirm(update,context,chat,s,op,args,prev)
    if op == "confirm":
        op, args = args["op"], args["args"]
    s, message = run(db, chat, user.id, op, dict(args, _rev=rev), owner=is_owner(user))
    view, index = _following(op,args)
    return await _show(update,context,chat,view,index,message,s)


async def on_world_button(update, context):
    q = update.callback_query
    try:
        _,key,num = q.data.split(":")
        if not num.isascii() or not num.isdigit() or len(num)>3:
            raise ValueError
        chat, rev, ops = take(key,update.effective_user.id,update.effective_chat.id)
        (op,args,prev) = ops[int(num)]
    except (ValueError,TypeError,IndexError) as e:
        try:
            return await q.answer(str(e) if isinstance(e,WorldError) else "Открой «страна» заново.",show_alert=True)
        except TelegramError:
            return
    try:
        await q.answer()
    except TelegramError:
        pass
    try:
        await _scope(update,context,chat)
    except WorldError as exc:
        return await update.effective_message.reply_text(str(exc),parse_mode=None)
    try:
        await _perform(update,context,chat,rev,op,args,prev)
    except WorldError as exc:
        await _show(update,context,chat,prev[0],prev[1],str(exc))


async def on_webapp_data(update,context):
    data = update.effective_message.web_app_data.data
    if not isinstance(data,str) or not data.startswith("cw1:"):
        from handlers.draw import on_webapp_data as legacy
        return await legacy(update,context)
    user = update.effective_user
    if update.effective_chat.type != "private" or not user or user.is_bot:
        return
    try:
        chat,rev,op,args = web_action(data,user.id)
        await _scope(update,context,chat)
        if op == "page":
            return await _open(update,context,chat,args["mode"],args["page"])
        if op == "panel":
            return await _show(update,context,chat,args["view"])
        await _perform(update,context,chat,rev,op,args)
    except WorldError as exc:
        await update.effective_message.reply_text(str(exc)+"\n\nНовая карта · «страна».",parse_mode=None)


async def world_start(update,context,tag):
    invitation = re.fullmatch(r"(test|main)_join_([1-9][0-9]{0,8})",tag)
    if invitation:
        tag = invitation[1]
    chat = TEST_CHAT_ID if tag=="test" else CHAT_ID if tag=="main" else None
    if not chat or chat not in ALLOWED:
        return await update.effective_message.reply_text("Эта карта недоступна.")
    try:
        await _scope(update,context,chat)
        touch(update.effective_user)
        if invitation:
            return await _entry(update,context,chat,invitation[2],True)
        await _open(update,context,chat)
    except WorldError as exc:
        await update.effective_message.reply_text(str(exc),parse_mode=None)


async def world_command(update,context):
    await handle_world(update,context,"карта мира")


def _parse(text,reply_uid):
    low = text.casefold()
    if low.startswith("создать страну "):
        parts = [v.strip() for v in text[len("создать страну "):].split("|")]
        if len(parts)!=4 or parts[2] not in ("1","2","3","4","5"):
            raise WorldError("Пример · создать страну Велария | Люмен | 1 | мир")
        mode = {"мир":"peace","песочница":"peace","пвп":"pvp","pvp":"pvp"}.get(parts[3].casefold())
        if not mode:
            raise WorldError("В конце напиши мир или пвп.")
        return "create",dict(name=parts[0],capital=parts[1],flag=int(parts[2])-1,mode=mode)
    if not reply_uid:
        raise WorldError("Ответь этой командой на сообщение нужного гражданина.")
    if low in ROLES_CMD:
        return "appoint",dict(uid=reply_uid,role=ROLES_CMD[low])
    if low=="передать страну":
        return "transfer",dict(uid=reply_uid)
    match = re.fullmatch(r"снять президента ([0-9]{1,9})",low)
    if not match:
        raise WorldError("Пример · снять президента 1")
    return "remove",dict(id=int(match[1]),uid=reply_uid)


async def _entry(update,context,chat,query,join):
    uid = update.effective_user.id
    s = snapshot(db,chat,uid)
    me = s["members"].get(str(uid))
    if not query:
        if not join and me:
            query = str(me["country"])
        else:
            return await _show(update,context,chat,"main",notice=(
                "Выбери страну или напиши «вступить в страну Велария». Вступление бесплатное."
                if join else "Выбери страну, затем нажми «Посмотреть в браузере»."),state=s)
    key = query.removeprefix("№").strip().casefold()
    c = next((v for v in s["countries"].values()
              if key in (str(v["id"]),v["name"].casefold())),None)
    if not c:
        raise WorldError("Страна не найдена в этом чате. Проверь название или номер в «карта мира».")
    cid = c["id"]
    if not join:
        url = preview_url(WORLD_URL,s,cid,_key(chat))
        return await update.effective_message.reply_text(
            f"{c['name']} · открытая карточка на момент запроса\n{url}",parse_mode=None,
            reply_markup=InlineKeyboardMarkup([[B("Посмотреть в браузере ↗",url=url)]]))
    if me:
        notice = ("Ты уже гражданин этой страны." if me["country"] == cid else
                  "У тебя уже есть гражданство. Для переезда выбери смену страны.")
        return await _show(update,context,chat,"country",cid,notice,s)
    return await _confirm(update,context,chat,s,"join",{"id":cid},("country",cid))


async def handle_world(update,context,text):
    text = text.strip()
    low = text.casefold()
    entry = re.fullmatch(r"(вступить в страну|вступить в государство|ссылка на страну|превью страны)(?: +(.+))?",text,re.I)
    if not entry and low not in VIEWS and low not in ROLES_CMD and low!="передать страну" and not low.startswith(
            ("создать страну ","снять президента ")):
        return False
    msg, user, here = update.effective_message,update.effective_user,update.effective_chat
    if here.type!="private" and here.id not in ALLOWED:
        return False
    try:
        chat = await _scope(update,context)
        if here.type=="private":
            touch(user)
        if entry:
            await _entry(update,context,chat,entry[2] or "",low.startswith("вступить"))
        elif low in VIEWS:
            await _show(update,context,chat,VIEWS[low])
        else:
            target = getattr(msg.reply_to_message,"from_user",None)
            target_id = target.id if target and not target.is_bot and here.id==chat else None
            op,args = _parse(text,target_id)
            if op=="remove" and not is_owner(user):
                raise WorldError("Только владелец бота может сменить президента.")
            state=snapshot(db,chat,user.id)
            await _confirm(update,context,chat,state,op,args,("main",0))
    except WorldError as exc:
        await msg.reply_text(str(exc),parse_mode=None)
    return True
