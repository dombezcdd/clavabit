"""Витрина номерных подарков в группе."""
import re
import secrets
import time
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest, TelegramError
from config import ALLOWED, OWNER_ID
from core.utils import disp, is_owner, touch
from database.state import state_get
from services.economy import coins_of
from services.finance import GIFT_PAUSE_H, GIFT_VAT
from services import nft_shop as store
from handlers.game_cover import VIDEO, show
from handlers.shop_view import amount


def btn(uid, name, action, arg):
    return B(name,callback_data=f"nshop:{uid}:{action}:{arg}")


def panel(uid, page=0):
    items = store.items(page)
    if not items and page:
        return panel(uid)
    lines = ["💰 Баланс · "+amount(coins_of(uid))]
    rows = []
    for it in items[:4]:
        title = store.label(it)
        lines.append(f"№{it['id']} · {title}\n{amount(it['price'])}")
        rows.append([btn(uid,title,"open",it["id"])])
    if not rows:
        lines.append("Сейчас в продаже нет NFT. Загляни позже.")
    else:
        lines.append("Каждый подарок в одном экземпляре. Выбери NFT, чтобы посмотреть его перед заказом.")
    nav = []
    if page:
        nav.append(btn(uid,"‹ Назад","page",page-1))
    if len(items)>4:
        nav.append(btn(uid,"Дальше ›","page",page+1))
    if nav:
        rows.append(nav)
    return "\n\n".join(lines), K(rows) if rows else None


async def cmd_nftshop(update,context):
    if update.effective_chat.id not in ALLOWED or update.effective_chat.type=="private":
        return await update.effective_message.reply_text("Открой «магазин нфт» в группе.")
    msg=update.effective_message
    touch(update.effective_user)
    text,kb=panel(update.effective_user.id)
    return await show(msg,kb,lambda:msg.reply_text(text,reply_markup=kb),
                      video=VIDEO.with_name("nftshop.mp4"),caption=text)


async def manage(update):
    msg=update.effective_message
    parts=msg.text.split()
    cmd=" ".join(parts[:2]).casefold()
    if cmd not in ("добавить нфт","убрать нфт") or not is_owner(update.effective_user):
        return False
    try:
        if cmd=="добавить нфт":
            if len(parts)!=4:
                raise ValueError("Укажи ссылку на подарок и цену в славКоинах.")
            num=store.add(parts[2],parts[3])
            result=f"NFT №{num} выставлен · {amount(int(parts[3]))}"
        else:
            if len(parts)!=3 or not re.fullmatch("[0-9]{1,18}",parts[2]):
                raise ValueError("Укажи номер позиции. Например, «убрать нфт 5».")
            result="Снято с продажи." if store.remove(int(parts[2])) else "Позиции нет в продаже."
    except ValueError as exc:
        result=str(exc)
    await msg.reply_text(result)
    return True


async def button(update,context):
    q=update.callback_query
    m,me=q.message,q.from_user
    uid=me.id
    parts=q.data.split(":")
    if not m or m.chat_id not in ALLOWED or len(parts)!=4 or parts[1]!=str(uid):
        return await q.answer("Открой свой магазин командой «магазин нфт».",show_alert=True)
    act,key=parts[2:]
    slot=(m.chat_id,m.message_id)
    now=time.monotonic()
    pending=context.user_data.setdefault("nft_confirm",{})
    for k in list(pending):
        if pending[k][0]<=now:
            pending.pop(k)

    async def edit(text,kb=None):
        try:
            if m.animation:
                return await q.edit_message_caption(caption=text,reply_markup=kb)
            await q.edit_message_text(text,reply_markup=kb)
        except BadRequest as exc:
            if "message is not modified" not in str(exc).casefold():
                raise

    if act=="page" and re.fullmatch("[0-9]{1,10}",key):
        pending.pop(slot,None)
        await q.answer()
        return await edit(*panel(uid,int(key)))
    if act=="open" and re.fullmatch("[0-9]{1,18}",key):
        it=store.find(int(key))
        if not it:
            await q.answer("Уже нет в продаже.",show_alert=True)
            return await edit(*panel(uid))
        price=it["price"]
        left=coins_of(uid)-price
        rows=[[B("Посмотреть NFT ↗",url="https://t.me/nft/"+it["slug"])]]
        text=store.label(it)+"\n\nЦена · "+amount(price)
        if left>=0:
            token=secrets.token_hex(7)
            pending[slot]=(now+180,token,it["id"],price)
            text+=f"\nОстанется · {amount(left)}\n\nВладелец отправит NFT вручную. Следующая покупка подарка через {GIFT_PAUSE_H} ч. На этот срок налог на зарплату вырастет на {int(GIFT_VAT*100)} п. п."
            rows.append([btn(uid,"Подтвердить покупку","buy",token)])
        else:
            text+="\nНе хватает "+amount(-left)
        rows.append([btn(uid,"К витрине","page",0)])
        await q.answer()
        return await edit(text,K(rows))
    ticket=pending.get(slot)
    if act!="buy" or not ticket or ticket[1]!=key:
        return await q.answer("Подтверждение устарело. Открой «магазин нфт».",show_alert=True)
    del pending[slot]
    try:
        oid,it=store.reserve(uid,disp(me),ticket[2],ticket[3])
    except ValueError as exc:
        await q.answer(str(exc),show_alert=True)
        return await edit(*panel(uid))
    try:
        await q.answer("Заказ оформлен")
    except TelegramError:
        pass
    owner=OWNER_ID or state_get("owner_id")
    sent=False
    if owner:
        try:
            await context.bot.send_message(int(owner),f"Заказ №{oid} · {amount(it['price'])}\nhttps://t.me/nft/{it['slug']}\nПокупатель · ID {uid}\nПосле отправки напиши в группе «выдан {oid}».",
                reply_markup=K([[B("Покупатель",url=f"tg://user?id={uid}")]]))
            sent=True
        except (ValueError,TelegramError):
            pass
    text=f"✅ Заказ №{oid} · {store.label(it)}\nСписано · {amount(it['price'])}\nОсталось · {amount(coins_of(uid))}\n\nNFT отправит владелец."
    if not sent:
        text+="\nУведомление в личку не доставлено. Заказ сохранён в «заказы»."
    await edit(text)
