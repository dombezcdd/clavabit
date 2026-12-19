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
from collections import OrderedDict
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import re

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import BadRequest, TelegramError

from config import CHAT_TAG, HTML
from core.antispam import cooldown
from core.utils import disp, esc, link


NFT_RE = re.compile(r"(?<![\w./@])(?:https?://)?t\.me/nft/([a-z0-9]{1,60})-([1-9][0-9]{0,11})(?![\w-])", re.I | re.ASCII)
LOG = logging.getLogger("nft")
CACHE = OrderedDict()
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


def _pattern_tile(card_bytes, S):
    """Берёт готовую карточку подарка (фон + узор + статичная модель), вырезает центр
    с моделью и заливает его цветом фона. Остаётся фон с узором."""
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFilter, ImageStat
    im = Image.open(BytesIO(card_bytes))
    if im.width * im.height > 4_000_000:
        raise ValueError("card size")
    im = im.convert("RGB")
    w, h = im.size
    m = int(min(w, h) * 0.03)                      # срезаем рамку
    im = im.crop((m, m, w - m, h - m)).resize((S, S), Image.LANCZOS)
    cx = cy = S / 2
    rx, ry = S * 0.37, S * 0.35                    # зона модели
    band = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(band)
    d.ellipse((cx - rx * 1.22, cy - ry * 1.22, cx + rx * 1.22, cy + ry * 1.22), fill=255)
    d.ellipse((cx - rx * 1.02, cy - ry * 1.02, cx + rx * 1.02, cy + ry * 1.02), fill=0)
    med = tuple(int(v) for v in ImageStat.Stat(im, band).median)
    light = tuple(min(255, int(v * 1.06 + 4)) for v in med)
    fill = Image.new("RGB", (S, S), med)
    glow = Image.radial_gradient("L").resize((S, S)).point(lambda v: 255 - min(255, v * 2))
    fill = Image.composite(Image.new("RGB", (S, S), light), fill, glow.point(lambda v: v // 3))
    hole = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hole).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    hole = hole.filter(ImageFilter.GaussianBlur(S * 0.03))
    return Image.composite(fill, im, hole)


NFT_LOCK = asyncio.Lock()


def _cards_to_gif(items, out):
    """items — список (lottie_json_str, bg). Рисует карточки как в подборках NFT:
    скруглённые плитки с мягким свечением на тёмном фоне. Одна — по центру, несколько — сеткой."""
    from PIL import Image, ImageDraw
    from rlottie_python import LottieAnimation
    k = len(items)
    anims = [LottieAnimation.from_data(it[0]) for it in items]
    totals = [max(1, a.lottie_animation_get_totalframe()) for a in anims]
    rates = [min(120, max(1, a.lottie_animation_get_framerate() or 30)) for a in anims]
    FOOT = 56
    if k == 1:
        S, W, H, cols, gap = 414, 480, 456, 1, 0
        H += FOOT
    else:
        S, gap, cols = 250, 16, min(3, k)
        rows = (k + cols - 1) // cols
        W, H = cols * S + (cols + 1) * gap, rows * S + (rows + 1) * gap + FOOT
    base = Image.new("RGB", (W, H), (22, 19, 21))
    try:
        bd = ImageDraw.Draw(base)
        # Шрифт нужен только при отрисовке подписи, после запуска бота.
        from services.flow_art import _font
        ft = _font(30, "Bold")
        tw = bd.textlength(CHAT_TAG, font=ft)
        bd.text(((W - tw) / 2, H - FOOT + 10), CHAT_TAG, font=ft, fill=(235, 232, 236))
    except Exception as e:
        print("NFT: подпись не нарисована:", repr(e)[:100])
    # фон каждой плитки: радиальное свечение + скругление
    tiles = []
    rad = Image.radial_gradient("L").resize((S, S))              # 0 центр -> 255 край
    rmask = Image.new("L", (S * 3, S * 3), 0)
    ImageDraw.Draw(rmask).rounded_rectangle((0, 0, S * 3 - 1, S * 3 - 1), radius=int(S * 3 * 0.24), fill=255)
    rmask = rmask.resize((S, S), Image.LANCZOS)
    for _, bg, card in items:
        light = tuple(min(255, int(v * 1.18 + 12)) for v in bg)
        edge = tuple(int(v * 0.82) for v in bg)
        tile = Image.composite(Image.new("RGB", (S, S), edge), Image.new("RGB", (S, S), light),
                               rad.point(lambda v: int(max(0, v - 40) * 255 / 215)))
        if card:
            try:
                tile = _pattern_tile(card, S) or tile
            except Exception as e:
                print("NFT: узор не получился:", repr(e)[:150])
        tiles.append(tile)
    pos = []
    for i in range(k):
        r, c = divmod(i, cols)
        if k == 1:
            pos.append(((W - S) // 2, (H - FOOT - S) // 2))
        else:
            pos.append((gap + c * (S + gap), gap + r * (S + gap)))
    seconds = min(6, max(total / rate for total,rate in zip(totals,rates)))
    n = max(2, min(48, math.ceil(seconds*20)))
    delay = max(30, round(seconds*100/n)*10)
    gs = int(S * 0.8)
    frames = []
    for i in range(n):
        canvas = base.copy()
        for j, a in enumerate(anims):
            fr = a.render_pillow_frame(frame_num=int(i * seconds * rates[j] / n) % totals[j], width=gs, height=gs).convert("RGBA")
            t = tiles[j].convert("RGBA")
            t.alpha_composite(fr, ((S - gs) // 2, (S - gs) // 2))
            canvas.paste(t.convert("RGB"), pos[j], rmask)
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


async def _model(client, root, slug):
    for suffix in (".lottie.json", ".tgs"):
        result = _parse(await _read(client, root+suffix))
        if result:
            return result
    page = await _read(client, f"https://t.me/nft/{slug}", 512000)
    if not page:
        return
    urls = re.findall(r'https://[^\s"\'<>\\)]+\.(?:tgs|json|mp4|webm|gif)(?:\?[^\s"\'<>\\)]*)?',
                      html.unescape(page.decode("utf-8","ignore")), re.I)
    for url in list(dict.fromkeys(urls))[:4]:
        result = _parse(await _read(client, url))
        if result:
            return result


async def fetch_nft_source(client, gift):
    slug = "-".join(gift)
    root = "https://nft.fragment.com/gift/" + slug.lower()
    try:
        model = await asyncio.wait_for(_model(client,root,slug), 16)
        if not model or model[0]!="lottie":
            return model
        try:
            card = await asyncio.wait_for(_read(client, root+".medium.jpg", 2000000), 3)
        except asyncio.TimeoutError:
            card = None
        return "lottie", (model[1], (52,54,76), card)
    except Exception as exc:
        LOG.warning("NFT source %s: %s", slug, type(exc).__name__)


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

def _labels(found, user):
    lines, buttons = [], []
    for name,num in found:
        title = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
        lines.append(f"🎁 <b>{title}</b> #{num}")
        buttons.append([B(f"Открыть {title[:36]} #{num}",url=f"https://t.me/nft/{name}-{num}")])
    lines.append("\nЗапросил " + link(user.id, disp(user)[:48]))
    return "\n".join(lines), K(buttons)


def _key(found):
    return tuple((name.lower(),num) for name,num in found)


async def _fallback(update, found):
    cap, kb = _labels(found,update.effective_user)
    await update.effective_message.reply_text(
        cap + "\n\nНе получилось загрузить анимацию. Открой подарок по кнопке ниже.",
        parse_mode=HTML,reply_markup=kb)


async def _cached(update, found):
    key = _key(found)
    if key not in CACHE:
        return False
    cap, kb = _labels(found,update.effective_user)
    try:
        await update.effective_message.reply_animation(CACHE[key],caption=cap,parse_mode=HTML,reply_markup=kb)
        if key in CACHE:
            CACHE.move_to_end(key)
        return True
    except BadRequest:
        CACHE.pop(key,None)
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
            CACHE[_key(found)] = sent.animation.file_id
            if len(CACHE)>128:
                CACHE.popitem(last=False)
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
            sources = await asyncio.gather(*(fetch_nft_source(client,g) for g in found))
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
