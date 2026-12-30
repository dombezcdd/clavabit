"""Игры для чата. Один таймер на приложение, одна активная мини-игра в чате."""
import asyncio
import time

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest, TelegramError
from config import ALLOWED
from core.logger import log
from core.ranks import rank_of
from core.utils import disp
from database.db import db
from handlers.minigames import GAMES, GAME_LIST_WORDS, GAME_STOP_WORDS, games_kb, game_launch
from handlers.phrase import TITLE, board, invite
from services.phrase import Phrase, next_opening
from services.party import LABELS, MAX_PLAYERS, Party, normal

COMMANDS = {"крокодил":"croc","бункер":"bunker",
            "продолжи фразу":"phrase","продолжи слово":"phrase","продолжи предложение":"phrase"}
TITLES = {"phrase":TITLE,"croc":"🐊 Крокодил","bunker":"🚪 Бункер"}
_locks = {}


def lock(chat):
    return _locks.setdefault(chat,asyncio.Lock())


def current(chat):
    return GAMES.get(chat,{}).get("party")


def name(user):
    return " ".join(disp(user).split())[:22] or "Игрок"


def thread_of(msg):
    return msg.message_thread_id if getattr(msg,"is_topic_message",False) else None


def screen(g,username):
    if g.kind=="phrase":
        return board(g,username)
    def btn(title,key):
        return B(title,callback_data=f"party:{g.token}:{g.step}:{key}")
    def secret(label):
        return [btn(label,"secret"), B("В личке ↗",url=f"https://t.me/{username}?start=party_{g.token}")]
    lines = [TITLES[g.kind],""]
    rows = []
    if g.phase=="done":
        return "\n".join(lines+[g.result]), None
    if g.kind=="croc":
        lines.append("Объясняет · "+g.names[g.host])
        if g.phase=="ready":
            lines += ["","Ведущий, открой слово в течение минуты. Его увидишь только ты.",
                      "Как только откроешь, начнутся 2 минуты на отгадку."]
        else:
            lines += ["","Объясняй слово без однокоренных слов. Остальные пишут ответ одним сообщением.",
                      "На раунд 2 минуты. Ведущий может дать одну подсказку."]
            if g.hint:
                lines += ["",f"Подсказка · {g.category}, букв {len(g.word)}, первая «{g.word[0].upper()}»"]
        rows = [secret("Моё слово")]
        if g.phase=="guess" and not g.hint:
            rows.append([btn("Дать подсказку","hint")])
    elif g.phase=="lobby":
        lines += [g.story,"",f"Игроки · {len(g.names)}/{MAX_PLAYERS}",
                  "  ·  ".join(g.names.values()),"",
                  "Нужно от 3 до 8 человек. На набор 3 минуты.",
                  "Профессии откроются сразу. Остальные черты выбираешь сам. "
                  "После обсуждения тайным голосованием исключаем одного игрока за раунд."]
        rows = [[btn("Участвовать","join"),btn("Выйти","leave")],[btn("Начать партию","begin")]]
    else:
        lines[0] += f"  ·  Раунд {g.turn}  ·  Мест {g.seats}"
        if g.notice:
            lines += [g.notice,""]
        lines += [g.story,"",g.events[g.turn-1],""]
        for i,(uid,nick) in enumerate(g.names.items(),1):
            opened = " · ".join(g.cards[uid][n] for n in g.shown[uid])
            lines.append(f"{i}. {nick}  /  {opened}")
        lines.append("")
        rows = [secret("Моя карточка")]
        if g.phase=="talk":
            lines.append("Открой одну черту и расскажи, чем полезен. Через 45 секунд бот откроет "
                         "следующую черту за тех, кто не успел.")
            keys = [btn("Открыть · "+LABELS[i].lower(),f"show{i}") for i in range(1,len(LABELS))]
            rows += [keys[:2],keys[2:]]
        elif g.phase=="debate":
            lines.append("Все открыли черту. У вас 30 секунд на обсуждение, затем начнётся голосование.")
        else:
            lines.append("Кто покинет бункер? Один тайный голос с каждого. За себя голосовать нельзя.")
            if g.phase=="tie":
                lines.append("Ничья. Ещё 30 секунд на переголосование. При новой ничьей решит жребий.")
            else:
                lines.append("На выбор 45 секунд. Нужно хотя бы два голоса.")
            lines.append(f"Проголосовали · {len(g.votes)}/{len(g.names)}")
            keys = [btn(f"{i}. {g.names[uid][:14]}",f"vote{uid}")
                    for i,uid in enumerate(g.names,1) if uid in g.candidates]
            rows += [keys[i:i+2] for i in range(0,len(keys),2)]
    rows.append([btn("Завершить игру","stop")])
    return "\n".join(lines), K(rows)


async def render(bot,chat,g,announce=False):
    text,kb = screen(g,bot.username)
    if g.mid and not announce:
        try:
            await bot.edit_message_text(text=text,chat_id=chat,message_id=g.mid,reply_markup=kb)
            return
        except BadRequest as exc:
            if "not modified" in str(exc).lower():
                return
    old = g.mid
    msg = await bot.send_message(chat,text,reply_markup=kb,message_thread_id=g.thread)
    g.mid = msg.message_id
    if g.kind == 'phrase':
        g.room_link = getattr(msg, 'link', None)
    if old:
        try:
            await bot.edit_message_reply_markup(chat_id=chat,message_id=old,reply_markup=None)
        except TelegramError:
            pass


async def refresh(bot,chat,g,new=False):
    if current(chat) is not g:
        return
    g.dirty = False
    if g.phase=="done":
        GAMES.pop(chat,None)
        if g.winners:
            with db:
                db.executemany("INSERT INTO game_wins(user_id,wins) VALUES(?,1) "
                               "ON CONFLICT(user_id) DO UPDATE SET wins=wins+1",[(u,) for u in g.winners])
        new = True
    try:
        await render(bot,chat,g,new)
    except TelegramError:
        if current(chat) is g:
            GAMES.pop(chat,None)
        log.warning("Не удалось обновить игру в чате %s",chat)
        try:
            await bot.send_message(chat,g.result if g.phase=="done" else
                                   "Не удалось обновить игровое поле. Партия остановлена.",
                                   message_thread_id=g.thread)
        except TelegramError:
            pass


async def launch(update,context,kind):
    chat = update.effective_chat.id
    me = update.effective_user
    q = update.callback_query
    ok,reason = game_launch(chat,me.id,kind)
    if not ok:
        if q:
            return await q.answer(reason,show_alert=True)
        return await update.effective_message.reply_text(reason)
    if kind=="phrase":
        # Keep the shared launch limit and cooldown. The party clock owns both phases.
        try:
            g = Phrase(kind,me.id,{},thread_of(update.effective_message))
            g.story = next_opening(chat)
        except Exception:
            GAMES.pop(chat,None)
            raise
        GAMES[chat] = {"kind":kind,"starter":me.id,"until":float("inf"),"party":g}
    else:
        g = Party(kind,me.id,{me.id:name(me)},thread_of(update.effective_message))
        GAMES[chat]["party"] = g
    if q:
        await respond(q)
    await refresh(context.bot,chat,g)


async def respond(q,text="",alert=False):
    try:
        await q.answer(text or None,show_alert=alert)
        return True
    except TelegramError:
        return False


async def expired(bot,chat,g):
    if time.monotonic()<g.deadline:
        return False
    g.expire()
    await refresh(bot,chat,g,True)
    return True


async def watch(app):
    while True:
        await asyncio.sleep(2)
        if not app.running:
            continue
        for chat in tuple(ALLOWED):
            g = current(chat)
            if not g or (not g.dirty and g.deadline>time.monotonic()):
                continue
            async with lock(chat):
                if current(chat) is g:
                    try:
                        if not await expired(app.bot,chat,g) and g.dirty:
                            await refresh(app.bot,chat,g)
                    except Exception:
                        if current(chat) is g:
                            GAMES.pop(chat,None)
                        log.exception("Ошибка таймера игры")


async def handle_party(update,context,low):
    chat,me,msg = update.effective_chat.id,update.effective_user,update.effective_message
    if (chat not in ALLOWED or me.is_bot or msg.sender_chat or msg.forward_origin or msg.via_bot):
        return False
    word = normal(low)
    if word in GAME_LIST_WORDS:
        keys = [[B(TITLE,callback_data="party:start:phrase")], *games_kb().inline_keyboard]
        from handlers.game_cover import show
        keyboard = K(keys)

        async def fallback():
            await msg.reply_text("🎮 Мини-игры\n\n"
                                 "Выбери игру кнопкой. В «Продолжи фразу» вы сами придумываете "
                                 "варианты, а чат голосует за лучший.\n\n"
                                 "🏆 топ игр  ·  🛑 стоп игра", reply_markup=keyboard)

        await show(msg, keyboard, fallback)
        return True
    if word not in COMMANDS and not current(chat):
        return False
    async with lock(chat):
        g = current(chat)
        if word in COMMANDS:
            await launch(update,context,COMMANDS[word])
            return True
        if not g or thread_of(msg)!=g.thread:
            return bool(g and g.kind=="phrase" and word in GAME_STOP_WORDS)
        if word in GAME_STOP_WORDS:
            if me.id==g.host or rank_of(me)>=1:
                g.finish("Игра остановлена.")
                await refresh(context.bot,chat,g)
            else:
                await msg.reply_text("Завершить игру может автор или администратор.")
            return True
        if g.phase!="guess" or word!=normal(g.word):
            return False
        if await expired(context.bot,chat,g):
            return True
        if me.id==g.host:
            g.finish("Ведущий назвал слово. Этот раунд без победителя.")
        else:
            g.finish(f"{name(me)} угадывает слово «{g.word}»!\nОбъяснял(а) · {g.names[g.host]}",[me.id])
        await refresh(context.bot,chat,g)
        return True


async def private_card(update,context,token):
    msg,me = update.effective_message,update.effective_user
    if msg.chat.type!="private" or me.id!=msg.chat.id or getattr(msg,"business_connection_id",None):
        return
    for chat in tuple(ALLOWED):
        g = current(chat)
        if not g or g.token!=token:
            continue
        if g.kind=="phrase":
            return await invite(update,context,chat,g)
        async with lock(chat):
            if current(chat) is not g or await expired(context.bot,chat,g):
                break
            secret = g.secret(me.id)
            if not secret:
                break
            await msg.reply_text(secret,protect_content=True)
            if g.phase=="ready":
                g.stage("guess",120)
                await refresh(context.bot,chat,g)
            return
    await msg.reply_text("Карточка недоступна. Открой свою текущую игру в чате.")


async def button(update,context):
    q = update.callback_query
    user = q.from_user
    if not q.message or q.message.chat_id not in ALLOWED or user.is_bot:
        return await respond(q,"Доступно только в чате игры.")
    chat = q.message.chat_id
    uid = user.id
    parts = (q.data or "").split(":")
    async with lock(chat):
        if len(parts)==3 and parts[1]=="start" and parts[2] in TITLES:
            return await launch(update,context,parts[2])
        g = current(chat)
        if (len(parts)!=4 or not g or parts[1:3]!=[g.token,str(g.step)] or q.message.message_id!=g.mid):
            return await respond(q,"Это старое игровое поле.")
        if await expired(context.bot,chat,g):
            return await respond(q,"Время вышло.")
        act = parts[3]
        host = uid==g.host
        old_step = g.step
        if act=="secret":
            secret = g.secret(uid)
            if not secret:
                return await respond(q,"У тебя нет карточки в этой игре.")
            if not await respond(q,secret,True) or g.phase!="ready":
                return
            g.stage("guess",120)
            return await refresh(context.bot,chat,g)
        if act=="stop":
            if not host and rank_of(user)<1:
                return await respond(q,"Завершить игру может автор или администратор.")
            g.finish("Игра остановлена.")
        elif g.kind=="phrase":
            if act=="poll":
                if not host and rank_of(user)<1:
                    return await respond(q,"Досрочно открыть голосование может автор игры или администратор.")
                if not g.open_vote():
                    return await respond(q,"Нужны варианты хотя бы двух авторов.")
                await respond(q)
                return await refresh(context.bot,chat,g,True)
            if act.startswith("pick") and act[4:] in {str(n) for n in range(1,len(g.candidates)+1)}:
                return await respond(q,g.pick(uid,int(act[4:])))
            return await respond(q,"Эта кнопка уже недоступна.")
        elif g.phase=="guess" and act=="hint":
            if not host or g.hint:
                return await respond(q,"Одну подсказку может дать ведущий.")
            g.hint = True
        elif g.phase=="lobby" and act=="join":
            if uid in g.names or len(g.names)>=MAX_PLAYERS:
                return await respond(q,"Ты уже в игре или свободных мест нет.")
            g.names[uid] = name(user)
        elif g.phase=="lobby" and act=="leave":
            if uid not in g.names or host:
                return await respond(q,"Автор может завершить игру." if host else "Ты не в списке.")
            del g.names[uid]
        elif g.phase=="lobby" and act=="begin":
            if not host:
                return await respond(q,"Начать может автор набора.")
            if not g.begin():
                return await respond(q,"Нужно минимум три игрока.")
        elif g.phase=="talk" and act in ("show1","show2","show3","show4"):
            if not g.reveal(uid,int(act[-1])):
                return await respond(q,"Открой одну новую черту за раунд. Проверь свою карточку.")
        elif act.startswith("vote") and act[4:].isdigit():
            if not g.cast(uid,int(act[4:])):
                return await respond(q,"Голос не принят. Голосовать можно один раз и только за другого игрока.")
        else:
            return await respond(q,"Эта кнопка уже недоступна.")
        feedback = {"join":"Ты в игре!", "leave":"Ты покинул набор.", "hint":"Подсказка открыта."}
        message = "Голос принят." if act.startswith("vote") else (
            "Черта открыта." if act.startswith("show") else feedback.get(act,""))
        await respond(q,message)
        if g.step==old_step:
            # При одновременных ответах обновляем поле один раз за две секунды.
            g.dirty = True
        else:
            await refresh(context.bot,chat,g,g.phase!="debate")
