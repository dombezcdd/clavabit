"""Clan display, per-clan preferences and admission controls."""
import asyncio
import re
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as KB
from telegram.error import TelegramError
from config import ALLOWED
from database.db import db
from services import clan_cards as cc
from services.clan_art import render
from services import clan_hq as hq
from handlers import clan_hq as panels

_slots = asyncio.Semaphore(2)
_JOIN = re.compile(r"(?:вступить\s+в\s+клан|клан\s+вступить)(?:\s+(.+))?",re.I)
_CONFIG = re.compile(r"клан\s+(дизайн|тег|при[её]м|лого|фон|заявки)(?:\s+(.+))?",re.I)


async def _show(msg,c,uid,preview=None):
    info=cc.model(db,c)
    cid=c[0]
    if preview:
        info["style"]=preview
    names=db.execute("SELECT name FROM users WHERE clan_id=? ORDER BY total DESC LIMIT 15",(cid,)).fetchall()
    caption="Состав · "+", ".join(" ".join((r[0] or "?").split())[:20] for r in names)
    if info["size"]>15:
        caption+=f" и ещё {info['size']-15}"
    keys=[]
    if hq.allowed(db,cid,uid,"дизайн"):
        if preview:
            caption="Пример · "+cc.STYLES[preview]+"\nСохранить для всего клана?"
            keys.append([B("Применить",callback_data=f"ccard:{cid}:save:{preview}")])
        else:
            caption+="\n\nНастройки · клан дизайн"
        keys.append([B(str(k)+" · "+v,callback_data=f"ccard:{cid}:try:{k}") for k,v in cc.STYLES.items()])
    keys.append(panels.links(c,uid))
    async with _slots:
        photo=await asyncio.to_thread(render,info)
    await msg.reply_photo(photo,caption=caption,parse_mode=None,reply_markup=KB(keys) if keys else None)


def _requests(cid,target):
    return KB([[B("Принять",callback_data=f"ccard:{cid}:yes:{target}"),
                B("Отклонить",callback_data=f"ccard:{cid}:no:{target}")]])


async def callback(update,context):
    q=update.callback_query
    uid=q.from_user.id
    _,num,action,arg=q.data.split(":")
    cid,target=int(num),int(arg)
    c=cc.get(db,uid)
    right="дизайн" if action in ("try","save") else "приём"
    if not c or c[0]!=cid or not hq.allowed(db,cid,uid,right):
        return await q.answer("Нет прав на это действие.",show_alert=True)
    if action in ("try","save"):
        if target not in cc.STYLES or update.effective_chat.id not in ALLOWED:
            return await q.answer("Открой карточку заново.")
        if action=="save":
            cc.configure(db,uid,cid,"style",target)
        await q.answer("Дизайн сохранён" if action=="save" else "Предпросмотр")
        return await _show(q.message,c,uid,target if action=="try" else None)
    try:
        result=cc.admit(db,target,cid,uid,action=="yes")
    except ValueError as exc:
        return await q.answer(str(exc),show_alert=True)
    await q.answer()
    await q.edit_message_text(result,parse_mode=None)


async def _image(msg,uid,cid,key,arg):
    if arg=="сброс":
        cc.configure(db,uid,cid,key,None)
        return
    from services.profile_flow import uploads_enabled, allowed_photo
    from services.flow_art import prepare_photo
    source=msg.reply_to_message
    cc.require(source and source.photo,"Ответь командой на фотографию.")
    cc.require(uploads_enabled(),"Загрузка недоступна без проверки изображений.")
    size=source.photo[-1]
    cc.require(size.file_size and size.file_size<=4000000,"Фото должно быть до 4 МБ.")
    try:
        file=await size.get_file()
        raw=await file.download_as_bytearray()
        photo=await asyncio.to_thread(prepare_photo,raw,(360,360) if key=="logo" else (1000,460))
    except (OSError,ValueError,TelegramError):
        raise ValueError("Не удалось загрузить фото. Попробуй другое.") from None
    cc.require(await allowed_photo(photo) is True,"Проверка фото не пройдена. Изображение не изменено.")
    cc.configure(db,uid,cid,key,photo)


async def handle(update,context,low,text):
    if update.effective_chat.id not in ALLOWED:
        return False
    if await panels.handle(update,low,text):
        return True
    join=_JOIN.fullmatch(low)
    cfg=_CONFIG.fullmatch(low)
    if not join and not cfg and low not in ("клан","мой клан"):
        return False
    msg=update.effective_message
    uid=update.effective_user.id
    c=cc.get(db,uid)
    async def say(t,**kw):
        await msg.reply_text(t,parse_mode=None,**kw)
    try:
        if join:
            name=(join[1] or "").strip().casefold()
            cc.require(name,"Напиши «вступить в клан PHANTOM». Список · кланы")
            dest=next((r for r in db.execute("SELECT id,name,owner FROM clans") if r[1].casefold()==name),None)
            cc.require(dest,"Такого клана нет. Список · кланы")
            result=cc.admit(db,uid,dest[0])
            if result=="Заявка отправлена.":
                try:
                    await context.bot.send_message(dest[2],f"Заявка в {dest[1]} · {update.effective_user.full_name} ({uid})",
                        reply_markup=_requests(dest[0],uid),parse_mode=None)
                except TelegramError:
                    result+=" Глава увидит её в «клан заявки»."
                reviewers=db.execute("""SELECT r.uid FROM clan_office r JOIN users u ON u.user_id=r.uid AND u.clan_id=r.cid
                    WHERE r.cid=? AND r.uid<>? AND instr(r.rights,'приём')>0 LIMIT 5""",(dest[0],dest[2])).fetchall()
                async def notify(reviewer):
                    try:
                        await context.bot.send_message(reviewer,f"Заявка в {dest[1]} · {update.effective_user.full_name} ({uid})",
                            reply_markup=_requests(dest[0],uid),parse_mode=None)
                    except TelegramError:
                        pass
                await asyncio.gather(*(notify(row[0]) for row in reviewers))
            await say(result)
        elif not c:
            await say("Список · кланы\nВступить · вступить в клан PHANTOM\nСоздать · клан создать Название")
        elif not cfg:
            await _show(msg,c,uid)
        else:
            cmd,arg=cfg[1].replace("ё","е"),(cfg[2] or "").strip()
            right="приём" if cmd=="заявки" else "дизайн"
            cc.require(c[2]==uid or (cmd!="прием" and hq.allowed(db,c[0],uid,right)),"Нет прав на это действие.")
            if cmd=="заявки":
                cc.setup(db)
                pending=db.execute("""SELECT r.uid,u.name FROM clan_requests r JOIN users u ON u.user_id=r.uid
                    WHERE r.cid=? AND COALESCE(u.clan_id,0)=0 ORDER BY r.rowid LIMIT 5""",(c[0],)).fetchall()
                if not pending:
                    await say("Новых заявок нет.")
                for target,name in pending:
                    await say(f"{name} · {target}",reply_markup=_requests(c[0],target))
                return True
            if cmd=="дизайн" and not arg:
                await say("Выбери вариант под карточкой, затем нажми «Применить».\n\n"
                          "клан тег PHM\nклан приём заявки / открытый / закрытый\nклан заявки\n"
                          "клан лого или клан фон в ответ на фото. Фон виден в вариантах 3 и 5.")
            elif cmd=="дизайн":
                cc.require(arg in ("1","3","4","5"),"Выбери 1, 3, 4 или 5.")
                await _show(msg,c,uid,int(arg))
                return True
            elif cmd in ("лого","фон"):
                await _image(msg,uid,c[0],"logo" if cmd=="лого" else "cover",arg)
            else:
                cc.configure(db,uid,c[0],"tag" if cmd=="тег" else "admission",arg)
            await _show(msg,c,uid)
    except ValueError as exc:
        await say(str(exc))
    return True
