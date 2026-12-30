"""Text commands and inline controls for the shared room."""
import asyncio
import re
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as KB
from database.db import db
from services import clan_cards as cc, clan_hq as hq
from services.clan_room import ITEMS,render

COMMANDS=("штаб","штаб клана","клан штаб","клан задания","клан вклад мой","мой вклад","клан роли",
          "клан рейтинг","клан неделя","клан союзы","клан передать","передать клан","клан снять","клан убрать","клан помощь")
_slots=asyncio.Semaphore(2)


def btn(cid,uid,label,action,*args):
    return B(label,callback_data=":".join(map(str,("chq",cid,uid,action,*args))))


def links(c,uid):
    return [btn(c[0],uid,label,op) for label,op in (("Штаб","room"),("Задания","goals"),("Неделя","week"))]


async def room(msg,c,uid,selected=None,q=None):
    cid=c[0]
    stock,layout=hq.room(db,cid)
    rows=[]
    caption="Штаб клана · выбери предмет и свободное место. Перенос и хранение бесплатны."
    if hq.allowed(db,cid,uid,"штаб"):
        if selected is None:
            for i,(name,price) in enumerate(ITEMS):
                if i%2==0:
                    rows.append([])
                status=str(price) if i not in layout else (f"№{layout[i]}" if layout[i] else "склад")
                rows[-1].append(btn(cid,uid,name+" · "+status,"pick",i))
        else:
            name,price=ITEMS[selected]
            old=layout.get(selected,-1)
            caption=name+" · "+(f"покупка за {price} материалов" if old==-1 else "бесплатный перенос")
            caption+="\nНажми номер места для подтверждения."
            free=[n for n in range(1,7) if n not in layout.values()]
            if free and (old!=-1 or price<=stock):
                rows.append([btn(cid,uid,str(n),"put",selected,n,old) for n in free])
            elif not free:
                caption+="\nСначала убери один предмет на склад."
            else:
                caption+="\nНе хватает материалов. Загляни в задания."
            if old>0:
                rows.append([btn(cid,uid,"На склад","put",selected,0,old)])
            rows.append([btn(cid,uid,"Назад","back")])
    else:
        caption="Мебель расставляет глава или участник с правом «штаб»."
    rows.append([btn(cid,uid,"Задания","goals"),btn(cid,uid,"Рейтинг недели","week")])
    kb=KB(rows)
    if q and selected is not None:
        return await q.edit_message_caption(caption=caption,reply_markup=kb,parse_mode=None)
    async with _slots:
        image=await asyncio.to_thread(render,c[1],stock,layout)
    if q:
        from telegram import InputMediaPhoto
        return await q.edit_message_media(media=InputMediaPhoto(image,caption=caption,parse_mode=None),reply_markup=kb)
    return await msg.reply_photo(image,caption=caption,reply_markup=kb,parse_mode=None)


def stats(c,uid,op):
    cid=c[0]
    week=hq.dates()[1]
    if op=="week":
        rows=db.execute("""SELECT c.name,count(*)+sum(t.reply) AS score FROM clan_talk t JOIN clans c ON c.id=t.cid
             WHERE week=? GROUP BY c.id ORDER BY score DESC,c.id LIMIT 10""",(week,)).fetchall()
        return "🏆 Рейтинг кланов · с "+week+"\n\n"+("\n".join(f"{i}. {name} · {score}" for i,(name,score) in enumerate(rows,1)) or "Пока нет очков.")+"\n\nОбновление в понедельник в 00:00 МСК."
    totals=hq.totals(db,cid,week)
    lines=["Задания · "+c[1],""]
    for (name,need,reward),n in zip(hq.GOALS,totals):
        lines.append(("✓ " if n>=need else "")+f"{name} · {min(n,need)}/{need} · +{reward}")
    count,replies=db.execute("SELECT count(*),coalesce(sum(reply),0) FROM clan_talk WHERE week=? AND cid=? AND uid=?",(week,cid,uid)).fetchone()
    lines+=["",f"Твой вклад · {count+replies} очк.",f"Сообщения · {count}   Ответы · {replies}",
            "","В сутки засчитываем до 30 сообщений и до 10 дополнительных очков за ответы. Материалы за каждую цель поступают один раз в неделю."]
    return "\n".join(lines)


async def callback(update,context):
    from config import ALLOWED
    q=update.callback_query
    _,num,actor,op,*args=q.data.split(":")
    uid=q.from_user.id
    c=cc.get(db,uid)
    if update.effective_chat.id not in ALLOWED or not c or uid!=int(actor) or c[0]!=int(num):
        return await q.answer("Открой свой клан командой «клан».",show_alert=True)
    hq.ready(db)
    try:
        if op=="put":
            hq.place(db,uid,c[0],*map(int,args))
        if op=="remove":
            hq.manage(db,uid,int(args[0]))
    except ValueError as exc:
        return await q.answer(str(exc),show_alert=True)
    await q.answer()
    if op in ("remove","cancel"):
        return await q.edit_message_text({"remove":"Участник исключён.","cancel":"Отменено."}[op])
    if op in ("week","goals"):
        return await q.message.reply_text(stats(c,uid,op),parse_mode=None)
    await room(q.message,c,uid,int(args[0]) if op=="pick" else None,q if op!="room" else None)


async def handle(update,low,text):
    if low=="клан выйти":
        uid=update.effective_user.id
        c=cc.get(db,uid)
        if c and uid==c[2]:
            await update.effective_message.reply_text(
                "Сначала передай права главы. Ответь на сообщение соклановца командой «клан передать» и дождись его согласия.",
                parse_mode=None)
            return True
        return False
    if low not in COMMANDS and not low.startswith(("клан роль ","клан союз ","клан разрыв ")):
        return False
    msg=update.effective_message
    uid=update.effective_user.id
    c=cc.get(db,uid)
    hq.ready(db)
    async def say(t,**kw):
        await msg.reply_text(t,parse_mode=None,**kw)
    try:
        cc.require(c,"Сначала вступи в клан.")
        cid=c[0]
        if low in ("штаб","штаб клана","клан штаб"):
            await room(msg,c,uid)
        elif low in ("клан задания","мой вклад","клан вклад мой","клан рейтинг","клан неделя"):
            await say(stats(c,uid,"week" if low in ("клан рейтинг","клан неделя") else "goals"))
        elif low=="клан помощь":
            await say("Штаб · клан штаб\nЦели · клан задания\nАктивность · мой вклад\nТоп · клан неделя\n"
                      "Приём · клан заявки\nОформление · клан дизайн\nПрава · клан роли\nСоюзы · клан союзы\nПередача · клан передать в ответ на сообщение участника")
        elif low=="клан роли":
            roles=db.execute("SELECT u.name,r.title,r.rights FROM clan_office r JOIN users u ON u.user_id=r.uid AND u.clan_id=r.cid WHERE r.cid=? LIMIT 50",(cid,))
            await say("Должности\n"+"\n".join(f"{str(n)[:12]} · {t} · {r}" for n,t,r in roles)+
                      "\n\nОтветь игроку «клан роль Архитектор | штаб дизайн». Права · "+", ".join(hq.RIGHTS)+
                      ".\nСнять должность · клан снять")
        elif low=="клан союзы":
            rows=db.execute("""SELECT name,EXISTS(SELECT 1 FROM clan_links WHERE src=? AND dest=c.id),
                  EXISTS(SELECT 1 FROM clan_links WHERE dest=? AND src=c.id)
                  FROM clans c WHERE id IN (SELECT dest FROM clan_links WHERE src=? UNION SELECT src FROM clan_links WHERE dest=?) LIMIT 50""",(cid,)*4)
            await say("Союзы\n"+"\n".join(n+" · "+("союз" if a and b else "отправлено" if a else "предложение") for n,a,b in rows)+
                      "\n\nПредложить или принять · клан союз Название\nОтменить · клан разрыв Название")
        elif low.startswith(("клан союз ","клан разрыв ")):
            name=low.split(None,2)[2].casefold()
            target=next((r[0] for r in db.execute("SELECT id,name FROM clans") if r[1].casefold()==name),None)
            await say(hq.alliance(db,uid,target,low.startswith("клан разрыв ")))
        else:
            user=getattr(msg.reply_to_message,"from_user",None)
            cc.require(user and not user.is_bot,"Ответь на сообщение нужного игрока.")
            if low in ("клан передать","передать клан"):
                from handlers.clan_transfer import prompt
                await prompt(update,user.id,c[1])
            elif low=="клан убрать":
                cc.require(hq.allowed(db,cid,uid,"состав"),"Нет прав.")
                await say(f"Исключить из клана · {user.full_name} ({user.id})?",reply_markup=KB([[
                    btn(cid,uid,"Подтвердить","remove",user.id),btn(cid,uid,"Отмена","cancel")]]))
            else:
                title,_,rights=text.strip().split(None,2)[2].partition("|") if low!="клан снять" else ("","","")
                cc.require(low=="клан снять" or title.strip(),"Укажи название должности.")
                hq.role(db,uid,user.id,title.strip(),rights.lower().replace(","," ").replace("прием","приём").split())
                await say("Должность обновлена.")
    except ValueError as exc:
        await say(str(exc))
    return True
