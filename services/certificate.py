# -*- coding: utf-8 -*-
"""Генерация картинки-свидетельства."""

import asyncio
import os
from datetime import datetime, timedelta, timezone

from telegram import ReplyParameters

from config import BASE, HTML, TZ_HOURS
from core.utils import link
from services.relations import uname


def _cert_font(kind, size):
    """Совместимость с подписями NFT и старыми карточками."""
    from PIL import ImageFont
    names = ["cert_bold.otf", "cert_bold.ttf"] if kind == "bold" else ["cert_text.otf", "cert_text.ttf"]
    cands = [os.path.join(BASE, n) for n in names]
    weight = "Bold" if kind == "bold" else "Regular"
    cands.append(os.path.join(BASE, "assets", "fonts", f"Inter-{weight}.otf"))
    cands += ["C:/Windows/Fonts/segoeuib.ttf" if kind == "bold" else "C:/Windows/Fonts/segoeui.ttf",
              "C:/Windows/Fonts/arialbd.ttf" if kind == "bold" else "C:/Windows/Fonts/arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if kind == "bold"
              else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for p in cands:
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def make_certificate(name_a, name_b, av_a, av_b, date_str, married):
    from services.community_art import certificate
    return certificate(name_a, name_b, av_a, av_b, date_str, married)


async def _avatar_bytes(bot, uid):
    try:
        ph = await bot.get_user_profile_photos(uid, limit=1)
        if ph.total_count:
            f = await bot.get_file(ph.photos[0][0].file_id)
            return bytes(await f.download_as_bytearray())
    except Exception as e:
        print("Аватарка недоступна:", repr(e)[:100])
    return None


async def send_certificate(bot, chat_id, row, married, reply_to=None, caption=None, *, markup=None):
    """Свидетельство одним сообщением вместе с текстом (caption). True, если отправилось."""
    try:
        a, b = row["a"], row["b"]
        ts = row["married_at"] if married and row["married_at"] else row["since"]
        date_str = datetime.fromtimestamp(ts, timezone(timedelta(hours=TZ_HOURS))).strftime("%d.%m.%Y %H:%M")
        av_a, av_b = await asyncio.gather(_avatar_bytes(bot, a), _avatar_bytes(bot, b))
        buf = await asyncio.to_thread(make_certificate, uname(a), uname(b), av_a, av_b, date_str, married)
        rp = ReplyParameters(message_id=reply_to, allow_sending_without_reply=True) if reply_to else None
        await bot.send_photo(chat_id, buf, reply_parameters=rp, parse_mode=HTML, reply_markup=markup,
                             caption=caption or f"📜 {link(a, uname(a))} и {link(b, uname(b))}")
        return True
    except Exception as e:
        print("Свидетельство не отправилось:", repr(e)[:200])
        return False
