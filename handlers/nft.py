# -*- coding: utf-8 -*-
"""Просмотр NFT-подарков по ссылке: сборка гифки."""

import asyncio
import html
import gzip
import json
import logging
import math
import subprocess
import tempfile
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import re

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest, TelegramError

from config import ALLOWED, HTML
from core.emoji_scope import themed
from services import nft_library as library
from core.antispam import cooldown
from core.utils import disp, esc, link


NFT_RE = re.compile(r"(?<![\w./@])(?:https?://)?t\.me/nft/([a-z0-9]{1,60})-([1-9][0-9]{0,11})(?![\w-])", re.I | re.ASCII)
LOG = logging.getLogger("nft")
ACTIVE = set()
LIMIT = 6 * 1024 * 1024


def gifts(text):
    result = {}
    for match in NFT_RE.finditer(text or ""):
        name, num = match.groups()
        result.setdefault((name.lower(), num), (name, num))
        if len(result) == 3:
            break
    return list(result.values())


def request_text(message):
    text = (message.text or "").strip()
    if not re.match(r"^(?:!|(?:гиф|gif|нфт|nft)(?:\s|$))", text, re.I):
        return None
    if NFT_RE.search(text):
        return text
    if text.lower() in ("гиф", "gif", "нфт", "nft", "!") and message.reply_to_message:
        ref = message.reply_to_message
        other = ref.text or ref.caption or ""
        if NFT_RE.search(other):
            return other
    return None


NFT_LOCK = asyncio.Lock()


def _cards_to_gif(items, out):
    """Квадраты без рамки, промежутков и рекламной подписи."""
    from PIL import Image
    from rlottie_python import LottieAnimation
    k = len(items)
    anims = [LottieAnimation.from_data(it[0]) for it in items]
    totals = [max(1, a.lottie_animation_get_totalframe()) for a in anims]
    rates = [min(120, max(1, a.lottie_animation_get_framerate() or 30)) for a in anims]
    S = 480 if k == 1 else 280
    base = Image.new("RGB", (S*k, S))
    for j, (_, art) in enumerate(items):
        try:
            tile = library.background(art, S)
        except Exception as exc:
            LOG.warning("NFT фон: %s", type(exc).__name__)
            tile = library.background(dict(art, symbol=None), S)
        base.paste(tile, (j*S, 0))
    seconds = min(6, max(total / rate for total,rate in zip(totals,rates)))
    n = max(2, min(48, math.ceil(seconds*20)))
    delay = max(30, round(seconds*100/n)*10)
    gs = int(S * 0.8)
    frames = []
    for i in range(n):
        canvas = base.copy()
        for j, a in enumerate(anims):
            fr = a.render_pillow_frame(frame_num=int(i * seconds * rates[j] / n) % totals[j], width=gs, height=gs).convert("RGBA")
            canvas.paste(fr, (j*S + (S-gs)//2, (S-gs)//2), fr)
        frames.append(canvas.convert("P", palette=Image.ADAPTIVE, colors=256, dither=Image.NONE))
    frames[0].save(out, format="GIF", save_all=True, append_images=frames[1:], loop=0,
                   duration=delay, disposal=2, optimize=False)



async def _read(client, url, limit=LIMIT):
    try:
        for _ in range(3):
            parsed = urlsplit(str(url))
            host = parsed.hostname or ""
            if parsed.scheme != "https" or parsed.port not in (443,None) or not (
                    host in ("t.me","nft.fragment.com","telegram.org") or
                    host.endswith((".telegram.org",".telesco.pe",".cdn-telegram.org"))):
                return
            async with client.stream("GET", url) as response:
                if response.is_redirect and response.next_request:
                    url = response.next_request.url
                    continue
                if response.status_code != 200:
                    return
                buf = bytearray()
                async for chunk in response.aiter_bytes(65536):
                    if len(buf)+len(chunk)>limit:
                        return
                    buf.extend(chunk)
                return bytes(buf)
    except (httpx.HTTPError, ValueError):
        return


def _parse(raw):
    if not raw:
        return
    if raw.startswith((b"GIF87a", b"GIF89a")):
        return "gif", raw
    if raw[4:8] == b"ftyp":
        return "mp4", raw
    if raw[:4] == b"\x1a\x45\xdf\xa3":
        return "webm", raw
    try:
        if raw[:2] == b"\x1f\x8b":
            with gzip.GzipFile(fileobj=BytesIO(raw)) as z:
                raw = z.read(LIMIT+1)
        if len(raw)>LIMIT:
            return
        text = raw.decode("utf-8-sig")
        data = json.loads(text)
        if (isinstance(data,dict) and data.get("layers") and isinstance(data["layers"],list)
                and 0 < float(data["fr"]) <= 240 and float(data["op"]) > float(data.get("ip",0))):
            return "lottie", text
    except (ValueError, KeyError, TypeError, OSError, EOFError, RecursionError):
        return


async def _model(client, root, page):
    # Сначала берём исходный стикер из того же подарка, что и фон.
    model = page.partition("js-gift_model")[2].partition("</picture>")[0]
    urls = re.findall(r'https://[^\s"\'<>\\)]+\.(?:tgs|json|mp4|webm|gif)(?:\?[^\s"\'<>\\)]*)?',
                      html.unescape(model or page), re.I)
    for url in [*list(dict.fromkeys(urls))[:2], root+".lottie.json", root+".tgs"]:
        result = _parse(await _read(client, url))
        if result:
            return result


async def _symbol(client, url):
    if url:
        try:
            return await asyncio.wait_for(_read(client, url, 512000), 4)
        except asyncio.TimeoutError:
            pass


async def fetch_nft_source(client, gift):
    slug = "-".join(gift)
    root = "https://nft.fragment.com/gift/" + slug.lower()
    info = {}
    try:
        raw = await _read(client, f"https://t.me/nft/{slug}", 512000)
        page = (raw or b"").decode("utf-8", "ignore")
        info, art = library.parse_page(page)
        model, art["symbol"] = await asyncio.wait_for(asyncio.gather(
            _model(client, root, page), _symbol(client, art["url"])), 16)
        if model and model[0] == "lottie":
            return ("lottie", (model[1], art)), info
        return model, info
    except Exception as exc:
        LOG.warning("NFT source %s: %s", slug, type(exc).__name__)
        return None, info


def _convert_webm(raw):
    import imageio_ffmpeg
    with tempfile.TemporaryDirectory(prefix="clava-nft-") as folder:
        src, dst = Path(folder)/"in.webm", Path(folder)/"out.mp4"
        src.write_bytes(raw)
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin","-loglevel","error",
                        "-threads","1","-protocol_whitelist","file","-f","matroska","-i",str(src),
                        "-t","6","-an","-vf","scale=480:480:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=20",
                        "-c:v","libx264","-pix_fmt","yuv420p","-threads","1","-movflags","+faststart",str(dst)],
                       check=True, timeout=15, capture_output=True)
        return dst.read_bytes()


def _render(models):
    buf = BytesIO()
    _cards_to_gif(models,buf)
    return buf.getvalue()

FIELDS = (("Model", "🎨 Модель"), ("Backdrop", "🌌 Фон"), ("Symbol", "💎 Символ"))
PROFILES = {"нфт профиль", "nft профиль", "нфт избранное", "nft избранное"}


def _title(gift):
    name, num = gift
    title = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return f"{title[:42]} #{num}"


def _url(gift):
    return "https://t.me/nft/" + "-".join(gift)


def _labels(found, user):
    blocks, buttons = [], []
    for i, gift in enumerate(found, 1):
        row = library.lookup("-".join(gift))
        prefix = f"{i}. " if len(found)>1 else ""
        lines = [f"🎁 <b>{prefix}{_title(gift)}</b>"]
        actions = [B(prefix+"Открыть", url=_url(gift))]
        if row:
            gid, _, info = row
            lines += [f"{label} · {esc(info[key][:48])}" for key, label in FIELDS if info.get(key)]
            if info:
                actions.append(B("Подробнее", callback_data=f"nft:info:{gid}"))
            actions.append(B("⭐ В избранное", callback_data=f"nft:add:{gid}"))
        buttons.append(actions)
        blocks.append("\n".join(lines))
    blocks.append("👤 Запросил " + link(user.id, disp(user)[:48]))
    return "\n\n".join(blocks), K(buttons)


def _profile(user, page=0):
    uid = user.id
    total, page, entries = library.collection(uid, page)
    lines = ["⭐ <b>Избранные NFT</b>", link(uid, disp(user)[:48]) + f" · {total}"]
    if not total:
        lines.append("\nПока пусто. Отправь ! и ссылку на подарок одним сообщением. "
                     "Под анимацией нажми «В избранное».")
    buttons = []
    for gid, gift in entries:
        buttons.append([B(_title(gift), url=_url(gift)),
                        B("▶ Гиф", callback_data=f"nft:play:{gid}"),
                        B("Убрать", callback_data=f"nft:del:{uid}:{page}:{gid}")])
    if total:
        lines.append("\nСохранённые ссылки. Название открывает подарок в Telegram.")
    nav = []
    if page:
        nav.append(B("Назад", callback_data=f"nft:page:{uid}:{page-1}"))
    if (page+1)*library.PAGE_SIZE < total:
        nav.append(B("Дальше", callback_data=f"nft:page:{uid}:{page+1}"))
    if nav:
        lines.append(f"Страница {page+1} из {math.ceil(total/library.PAGE_SIZE)}")
        buttons.append(nav)
    return "\n".join(lines), K(buttons) if buttons else None


@themed("nft")
async def show_profile(update):
    text, kb = _profile(update.effective_user)
    await update.effective_message.reply_text(text, parse_mode=HTML, reply_markup=kb)


@themed("nft")
async def nft_button(update, context):
    q, user, chat = update.callback_query, update.effective_user, update.effective_chat
    if not chat or (chat.type != "private" and chat.id not in ALLOWED):
        return await q.answer("Открой профиль в личке бота.")
    data = q.data or ""
    if re.fullmatch(r"nft:(?:add|info|play):[0-9]{1,18}", data):
        _, op, gid = data.split(":")
        row = library.lookup(int(gid))
        if not row:
            return await q.answer("Запроси подарок по ссылке ещё раз.")
        gid, gift, info = row
        if op == "add":
            added = library.favorite(user.id, gid)
            return await q.answer("Сохранено в «нфт профиль»" if added else "Уже в избранном")
        if op == "info":
            lines = [_title(gift)]
            lines.extend(label+" · "+info[k] for k, label in FIELDS if k in info)
            if info.get("Quantity"):
                lines.append("Выпущено · "+info["Quantity"])
            return await q.answer("\n".join(lines)[:195], show_alert=True)
        await q.answer()
        return await handle_nft(update, context, _url(gift))
    if not re.fullmatch(r"nft:(?:page:[0-9]{1,16}:[0-9]{1,9}|del:[0-9]{1,16}:[0-9]{1,9}:[0-9]{1,18})", data):
        return await q.answer("Открой «нфт профиль» заново.")
    _, op, uid, page, *args = data.split(":")
    if int(uid) != user.id:
        return await q.answer("Это чужая коллекция. Напиши «нфт профиль».")
    if op == "del":
        removed = library.favorite(user.id, int(args[0]), remove=True)
        await q.answer("Убрано из избранного" if removed else "Уже убрано")
    else:
        await q.answer()
    text, kb = _profile(user, int(page))
    try:
        await q.edit_message_text(text, parse_mode=HTML, reply_markup=kb)
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            raise


async def _fallback(update, found):
    cap, kb = _labels(found,update.effective_user)
    await update.effective_message.reply_text(
        cap + "\n\nНе получилось загрузить анимацию. Открой подарок по кнопке ниже.",
        parse_mode=HTML,reply_markup=kb)


async def _cached(update, found):
    media = library.cached(found)
    if not media:
        return False
    cap, kb = _labels(found,update.effective_user)
    try:
        await update.effective_message.reply_animation(media,caption=cap,parse_mode=HTML,reply_markup=kb)
        return True
    except BadRequest:
        library.cache(found, None)
        return False


async def _send(update, found, kind, data):
    cap, kb = _labels(found, update.effective_user)
    models = data if kind=="lottie" else None
    try:
        if kind in ("webm","lottie"):
            async with NFT_LOCK:
                data = await asyncio.to_thread(_render if kind=="lottie" else _convert_webm, data)
        file = BytesIO(data)
        file.name = "gift.gif" if kind in ("lottie","gif") else "gift.mp4"
        sent = await update.effective_message.reply_animation(file,caption=cap,parse_mode=HTML,reply_markup=kb)
        if sent.animation:
            complete = all(library.lookup("-".join(g))[2].get("Symbol") for g in found)
            if models:
                complete = complete and all(art["symbol"] and len(art["colors"]) == 2 for _, art in models)
            try:
                library.cache(found, sent.animation.file_id, complete)
            except Exception:
                LOG.exception("NFT: не удалось сохранить анимацию в кэш")
    except Exception as exc:
        LOG.warning("NFT %s: %s",kind,type(exc).__name__)
        if models and len(found)>1 and isinstance(data,list):
            for gift, model in zip(found,models):
                await _send(update,[gift],"lottie",[model])
            return
        await _fallback(update,found)


async def _deliver(update, context, found, uid):
    try:
        if await _cached(update,found):
            return
        try:
            await context.bot.send_chat_action(update.effective_chat.id,"upload_video")
        except TelegramError:
            pass
        async with httpx.AsyncClient(timeout=5,headers={"User-Agent":"Mozilla/5.0"}) as client:
            results = await asyncio.gather(*(fetch_nft_source(client,g) for g in found))
        sources = []
        for gift, (source, info) in zip(found, results):
            if source or info.get("Model"):
                library.track(gift, info)
            sources.append(source)
        lot = [(g,s[1]) for g,s in zip(found,sources) if s and s[0]=="lottie"]
        if lot:
            await _send(update,[g for g,_ in lot],"lottie",[m for _,m in lot])
        missing = []
        for gift,source in zip(found,sources):
            if not source:
                missing.append(gift)
            elif source[0]!="lottie":
                await _send(update,[gift],*source)
        if missing:
            await _fallback(update,missing)
    except TelegramError as exc:
        LOG.warning("NFT Telegram: %s",type(exc).__name__)
    finally:
        ACTIVE.discard(uid)


@themed("nft")
async def handle_nft(update, context, text):
    found = gifts(text)
    uid = update.effective_user.id
    if not found:
        return
    if uid in ACTIVE or not cooldown(("nft",uid),20):
        return await update.effective_message.reply_text("Между запросами NFT нужно подождать 20 секунд.")
    if len(ACTIVE)>=3:
        return await update.effective_message.reply_text("Сейчас готовлю несколько анимаций. Попробуй через 20 секунд.")
    ACTIVE.add(uid)
    context.application.create_task(_deliver(update,context,found,uid),update=update)
