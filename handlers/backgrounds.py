"""Общий фон личных карточек. Предпросмотр и подтверждение только в личке."""
import asyncio
import re
import secrets
import time

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K, InputMediaPhoto
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, MessageHandler, filters

from config import ALLOWED, OWNER_ID
from core.antispam import cooldown
from core.ranks import in_chat
from core.utils import find_by_username, touch, urow
from database.state import state_get
from services import profile_flow as flow, season_style as styles
from services.flow_art import PRESETS, prepare_photo

DRAFT = "flow_draft"
CONSENT = "flow_photo_until"
_drafts = {}
_uploads = asyncio.Semaphore(2)
TARGET = r"(?:@[a-zA-Z0-9_]{1,32}|[1-9][0-9]{0,15})"


def register(app):
    private = filters.ChatType.PRIVATE & filters.UpdateType.MESSAGE
    command = filters.Regex(
        r"(?i)^(?:/start\s+flow|/fon|фоны|фон(?:\s+#[0-9a-f]{6})?|установить фон|"
        r"(?:выдать|забрать) фон(?:\s+\S+)?)\s*$")
    upload = filters.CaptionRegex(r"(?i)^\s*фон\s*$")
    style_cmd = filters.Regex(r"(?i)^(?:/start\s+style|/style|оформление|рамки|сезонные фоны)\s*$")
    app.add_handler(MessageHandler(private & filters.TEXT & style_cmd, wardrobe))
    app.add_handler(CallbackQueryHandler(wardrobe, pattern=r"^look:"))
    app.add_handler(MessageHandler(private & filters.TEXT & command, show))
    app.add_handler(MessageHandler(private & filters.PHOTO & upload, photo, block=False))
    app.add_handler(CallbackQueryHandler(button, pattern=r"^flow:"))


def _owner(uid):
    return str(uid) == str(OWNER_ID or state_get("owner_id") or "")


def _keyboard(uid):
    colors = [B(label, callback_data="flow:" + key) for key, (label, _) in PRESETS.items()]
    rows = [colors[:2], colors[2:], [B("Сезонные фоны и рамки", callback_data="look:open")]]
    if _owner(uid):
        rows.extend([[B("Себе", callback_data="flow:photo"), B("Выдать фон", callback_data="flow:give")],
                     [B("Свой цвет", callback_data="flow:color"), B("Забрать фон", callback_data="flow:take")]])
    return K(rows + [[B("Вернуть Flow", callback_data="flow:reset")]])


async def _member(bot, uid):
    for cid in ALLOWED:
        if await in_chat(bot, cid, uid):
            return True
    return False


async def _me(update, context):
    msg, user = update.effective_message, update.effective_user
    if not msg or not user or user.is_bot or msg.chat.type != "private" or msg.chat.id != user.id:
        return None
    if getattr(msg, "business_connection_id", None):
        return None
    if not await _member(context.bot, user.id):
        await msg.reply_text("Не удалось подтвердить участие в чате. Попробуй позже.")
        return None
    touch(user)
    return user.id


def _forget(uid, token=None):
    if token is None or _drafts.get(uid, (None,))[0] == token:
        _drafts.pop(uid, None)


def _clear(uid, context):
    context.user_data.pop(DRAFT, None)
    context.user_data.pop(CONSENT, None)
    _forget(uid)


def _target(value):
    if not re.fullmatch(TARGET, value):
        return None
    row = find_by_username(value) if value.startswith("@") else urow(int(value))
    return row["user_id"] if row else None


def _label(uid):
    row = urow(uid)
    return (("@" + row["username"] if row["username"] else row["name"]) + f" · ID {uid}"
            if row else f"ID {uid}")


async def _preview(msg, context, uid, target, value, restricted=False, remove=False):
    if (restricted or target != uid or value[1] is not None) and not _owner(uid):
        return
    _forget(uid)
    token = secrets.token_hex(6)
    if len(_drafts) >= 24:
        _forget(next(iter(_drafts)))
    _drafts[uid] = (token, value, time.monotonic() + 300, target, restricted, remove)
    asyncio.get_running_loop().call_later(300, _forget, uid, token)
    kb = K([[B("Снять фон" if remove else "Сохранить", callback_data="flow:save:" + token),
             B("Отмена", callback_data="flow:cancel:" + token)]])
    try:
        card = await flow.card(context.bot, target, value)
        if _drafts.get(uid, (None,))[0] != token:
            return
        title = "Снять фото и вернуть обычный фон?" if remove else "Сохранить фон для всех карточек?"
        await msg.reply_photo(card, caption=f"{title}\n\n{_label(target)}\nНа подтверждение есть 5 минут.",
                              reply_markup=kb, protect_content=True)
    except Exception:
        _forget(uid, token)
        await msg.reply_text("Предпросмотр недоступен. Фон не изменён.")


async def _request(msg, context, uid, target):
    if not _owner(uid):
        return await msg.reply_text("Загружать фото может только владелец. Выбери готовый фон через /fon.")
    if not flow.uploads_enabled():
        return await msg.reply_text("Проверка фото не подключена. Пока доступны готовые фоны.",
                                    reply_markup=_keyboard(uid))
    context.user_data[CONSENT] = (time.monotonic() + 300, target)
    await msg.reply_text(
        f"Фото для карточек · {_label(target)}\n\n"
        "В течение 5 минут пришли одно горизонтальное фото с подписью «фон». "
        "Оптимальный размер 1000 × 460. Края обрежутся, текст будет слева.\n\n"
        "Без контента 18+. Отправляя фото, ты соглашаешься передать обрезанную картинку "
        "в OpenAI для проверки. Перед сохранением ты увидишь результат.\n\nДля отмены напиши /fon.")


async def show(update, context):
    uid = await _me(update, context)
    if uid is None:
        return
    _clear(uid, context)
    msg = update.message
    cmd = msg.text.strip().lower()
    value = cmd.split()[-1]
    if cmd.startswith(("выдать фон", "забрать фон", "установить фон", "фон #")) or value.startswith("#"):
        if not _owner(uid):
            return await msg.reply_text("Эта команда доступна владельцу. Выбери готовый фон через /fon.")
        if cmd == "установить фон":
            return await _request(msg, context, uid, uid)
        if re.fullmatch(r"фон\s+#[0-9a-f]{6}", cmd):
            return await _preview(msg, context, uid, uid, (value[1:].upper(), None), restricted=True)
        if value == "фон":
            return await msg.reply_text(f"Укажи @ник или ID. Например, «{cmd} @username».")
        target = _target(value)
        if not target or not await _member(context.bot, target):
            return await msg.reply_text("Не нашёл участника в чате. Проверь @ник или укажи числовой ID.")
        if cmd.startswith("забрать"):
            if not flow.base_background(target)[1]:
                return await msg.reply_text("У этого участника уже обычный фон.")
            return await _preview(msg, context, uid, target, flow.DEFAULT, restricted=True, remove=True)
        return await _request(msg, context, uid, target)
    await msg.reply_text("Фоны Flow\n\nВыбери фон для профиля, анкеты и работы. Сначала увидишь превью.\n\n"
                         "Если сейчас установлено фото, сохранение обычного фона заменит его.",
                         reply_markup=_keyboard(uid))


async def button(update, context):
    q = update.callback_query
    await q.answer()
    uid = await _me(update, context)
    if uid is None:
        return
    msg = q.message
    action, _, token = q.data[5:].partition(":")
    if action in ("save", "cancel"):
        pending = _drafts.get(uid)
        if not pending or pending[0] != token or pending[2] <= time.monotonic():
            return await msg.reply_text("Это превью устарело. Открой /fon ещё раз.")
        _, value, _, target, restricted, remove = pending
        _forget(uid, token)
        if action == "save":
            if (restricted or target != uid or value[1] is not None) and not _owner(uid):
                return await msg.reply_text("Недостаточно прав. Фон не изменён.")
            if target != uid and not await _member(context.bot, target):
                return await msg.reply_text("Участие в чате не подтверждено. Фон не изменён.")
            if remove and not flow.base_background(target)[1]:
                return await msg.reply_text("У участника уже обычный фон.")
            flow.save_background(target, value)
            _forget(target)
        try:
            await q.edit_message_reply_markup(reply_markup=None)
        except TelegramError:
            pass
        if action == "cancel":
            return await msg.reply_text("Отменено. Фон не изменён.")
        result = "Фото снято" if remove else "Фон сохранён"
        return await msg.reply_text(f"✅ {result} · {_label(target)}\n\n"
                                    "Изменения появятся при следующем открытии профиля, анкеты или работы.")
    _clear(uid, context)
    if action in ("color", "photo", "give", "take"):
        if not _owner(uid):
            return await msg.reply_text("Выбери один из готовых фонов через /fon.")
        if action == "photo":
            return await _request(msg, context, uid, uid)
        hint = {"color": "фон #8654E0", "give": "выдать фон @username", "take": "забрать фон @username"}
        return await msg.reply_text(f"Напиши «{hint[action]}»." + ("" if action == "color" else " Вместо @ника можно указать ID."))
    if action in PRESETS or action == "reset":
        if not cooldown(("flow_preview", uid), 2):
            return await msg.reply_text("Подожди пару секунд.")
        choice = flow.DEFAULT if action == "reset" else (PRESETS[action][1], None)
        await _preview(msg, context, uid, uid, choice)


async def photo(update, context):
    msg = update.message
    if getattr(msg, "business_connection_id", None):
        return
    user = update.effective_user
    if not user or not _owner(user.id):
        return await msg.reply_text("Загружать фото может только владелец. Готовые фоны доступны через /fon.")
    consent = context.user_data.pop(CONSENT, None)
    if not isinstance(consent, tuple) or consent[0] <= time.monotonic():
        return await msg.reply_text("Сначала открой /fon и выбери «Себе» или «Выдать фон».")
    target = consent[1]
    ticket = secrets.token_hex(6)
    context.user_data[DRAFT] = ticket
    uid = await _me(update, context)
    if uid is None or context.user_data.get(DRAFT) != ticket:
        return
    options = [p for p in msg.photo if 160 <= min(p.width, p.height) and max(p.width,p.height) <= 1600
               and (p.file_size or 0) <= 4_000_000]
    if msg.media_group_id or not options:
        return await msg.reply_text("Нужно одно обычное фото, без альбома. Попробуй ещё раз через /fon.")
    if _uploads.locked() or not cooldown(("flow_photo", uid), 30):
        return await msg.reply_text("Подожди 30 секунд и повтори через /fon.")
    await msg.reply_text("Проверяю фото…")
    try:
        async with _uploads:
            file = await max(options, key=lambda p: p.width*p.height).get_file()
            if (file.file_size or 0) > 4_000_000:
                raise ValueError("file size")
            raw = await file.download_as_bytearray()
            img = await asyncio.to_thread(prepare_photo, raw)
            ok = await asyncio.wait_for(flow.allowed_photo(img), timeout=18)
    except Exception:
        ok = None
    if context.user_data.get(DRAFT) != ticket:
        return
    context.user_data.pop(DRAFT, None)
    if ok is None:
        return await msg.reply_text("Не удалось проверить фото. Фон не изменён. Попробуй позже через /fon.")
    if ok is not True:
        return await msg.reply_text("Фото не прошло проверку. Выбери другую картинку через /fon.")
    await _preview(msg, context, uid, target, (flow.DEFAULT[0], img), restricted=True)



async def wardrobe(update, context):
    """Примерка не меняет профиль. Сохранение проверяет владельца и полученные уровни."""
    q = update.callback_query
    uid = await _me(update, context)
    if uid is None:
        if q:
            await q.answer()
        return
    msg = update.effective_message
    pages = styles.seasons(uid)
    action, season, level = "view", pages[0], 0
    if q and q.data != "look:open":
        parts = q.data.split(":")
        if (len(parts)!=5 or parts[1]!=str(uid) or parts[2] not in ("view","try","wear","off")
                or not parts[3].isdigit() or not parts[4].isdigit()):
            return await q.answer("Открой свою коллекцию через /style.")
        action, season, level = parts[2], int(parts[3]), int(parts[4])
        if season not in pages or (action!="view" and level not in styles.ITEMS):
            return await q.answer("Обнови коллекцию через /style.")
    owned = styles.owned(uid, season)
    if action=="try" and season!=pages[0] and level not in owned:
        return await q.answer("Этот предмет был доступен в прошлом сезоне.")
    if q and action=="try" and not cooldown(("style_preview",uid),2):
        return await q.answer("Подожди пару секунд перед следующей примеркой.")
    if action=="wear":
        if not styles.wear(uid,season,level):
            return await q.answer("Сначала забери эту награду в пассе.",show_alert=True)
    if action=="off":
        from database.db import db
        with db:
            styles.clear(uid,styles.ITEMS[level][0])
    if q:
        await q.answer("Сохранено" if action in ("wear","off") else None)
    if not q or q.data=="look:open":
        _clear(uid,context)
    active = styles.selected(uid)
    def btn(text, command, n=0, page=season):
        return B(text,callback_data=f"look:{uid}:{command}:{page}:{n}")
    title = f"Сезон {season}  ·  В коллекции {len(owned)} из 4"
    if action=="try":
        slot, label = styles.ITEMS[level]
        active[slot] = styles.token(season,level)
        text = f"{title}\n\n{styles.bonus(level)} · уровень {level}\n"
        rows = []
        if level in owned:
            text += "Примерка. Остальное оформление останется прежним."
            rows.append([btn("Применить","wear",level)])
        else:
            text += "Примерка. Чтобы открыть, забери награду за этот уровень в пассе."
        rows.append([btn("‹ Коллекция","view")])
    else:
        text = (title + "\n\nВыбери предмет для примерки. Фон меняется на карточках, "
                "рамка появится вокруг аватарки в профиле.\n\n"
                "✓ установлено  ·  🔒 ещё не получено")
        rows = []
        for pair in ((5,20),(10,30)):
            line = []
            for n in pair:
                if n not in owned and season!=pages[0]:
                    continue
                slot, label = styles.ITEMS[n]
                mark = "✓ " if active[slot]==styles.token(season,n) else ("🔒 " if n not in owned else "")
                line.append(btn(mark+label,"try",n))
            if line:
                rows.append(line)
        off = [btn(title,"off",n) for title,n in (("Вернуть свой фон",5),("Снять рамку",10))
               if active[styles.ITEMS[n][0]]]
        if off:
            rows.append(off)
        index = pages.index(season)
        nav = [btn(f"Сезон {pages[i]}","view",0,pages[i]) for i in (index-1,index+1) if 0<=i<len(pages)]
        if nav:
            rows.append(nav)
    kb = K(rows)
    draft = (active["cover"],None) if active["cover"] else flow.base_background(uid)
    try:
        card = await flow.card(context.bot,uid,draft,frame=active["frame"])
    except Exception:
        if action=="try":
            return await msg.reply_text("Не удалось показать примерку. Попробуй ещё раз через /style.")
        return await msg.reply_text(text,reply_markup=kb)
    if q and msg.photo and q.data!="look:open":
        try:
            return await q.edit_message_media(InputMediaPhoto(card,caption=text),reply_markup=kb)
        except TelegramError as exc:
            if "not modified" in str(exc):
                return
            card.seek(0)
    await msg.reply_photo(card,caption=text,reply_markup=kb,protect_content=True)
