# -*- coding: utf-8 -*-
"""Тематические эмодзи с обычным текстом на случай отказа Telegram."""

import asyncio
import logging
import inspect
from core.emoji_scope import section
import os
import re

from telegram import Bot
from telegram.error import BadRequest

log = logging.getLogger("premoji")
SETS = ["CuteBigPack", "whiteblackcore", "gay_nastyaa_emoji_4"]
PACKS = {
    "work": "mcmnft_by_fStikBot",
    "love": "pinknft_by_fStikBot",
    "news": "NewsEmoji",
    "mod": "RestrictedEmoji",
}
THEMES = {}
RELATED = {
    "love": {"❤️": ("🩷", "💗", "💖", "💕"), "💞": ("💕", "💓", "🩷"),
             "💌": ("💘", "💝"), "🎁": ("💝", "🎀")},
    "news": {"🎁": ("🎉", "🎊"), "💬": ("🗯", "📣"), "🎟": ("🎫", "🏆")},
    "mod": {"⚠️": ("❗", "🚨"), "🔇": ("🤐", "🚫"), "⛔": ("🚫", "🛑"),
            "🔐": ("🔒", "⛔"), "🔊": ("✅", "☑️")},
}
MAP = {}                       # эмодзи -> custom_emoji_id
MAX_REPL = 80
# игровые поля, где значки несут смысл (жизни, патроны): там оставляем обычные эмодзи
SKIP = ("Дуэль на выстрелах", "Камень-ножницы-бумага", "Дуэль ·")
_TAG = re.compile(r"(<[^>]*>)")
_orig = {}


# Предпочитаем точное совпадение. Замены нужны только для итогов работы.
WORK_ICONS = {
    "💼": ("JOB", ("💻", "🧑‍💻", "🛠", "📋")),
    "💰": ("PAY", ("🪙", "💵", "💸")),
    "⏳": ("TIME", ("⌛", "⏰", "🕒", "⏱")),
}


def _work_icons():
    preferred = THEMES.get("work", {})
    for icon, (key, alternatives) in WORK_ICONS.items():
        explicit = os.getenv(f"WORK_EMOJI_{key}", "").strip()
        match = next((m[c] for m in (preferred, MAP) for c in (icon, *alternatives) if c in m), None)
        if re.fullmatch(r"[1-9][0-9]{0,19}", explicit):
            yield icon, explicit
        elif match:
            yield icon, match


def _wrap(text):
    if not text or "<tg-emoji" in text or any(m in text for m in SKIP):
        return text
    topic = section.get()
    if topic == "reputation":
        first, sep, body = text.partition(" ")
        pack = THEMES.get("work", {})
        cid = pack.get(first) if first in ("💎", "⏳") else None
        return f'<tg-emoji emoji-id="{cid}">{first}</tg-emoji>{sep}{body}' if cid else text
    if not topic and text.startswith(("💼 ", "🔒 <b>Смены", "💬 <b>Допуск")):
        topic = "work"
    icons = {**MAP, **THEMES.get(topic, {})}
    if topic == "work":
        icons.update(_work_icons())
    n = [0]

    def sub(seg):
        out = []
        i = 0
        while i < len(seg):
            ch = seg[i]
            nxt = seg[i + 1] if i + 1 < len(seg) else ""
            key = ch + nxt if nxt == "️" else ch
            cid = icons.get(key) or icons.get(ch)
            # Keep composite emoji intact.
            left = seg[i-1] if i else ""
            right = seg[i+len(key):i+len(key)+1]
            if left == "\u200d" or right == "\u200d" or (right and "🏻" <= right <= "🏿"):
                cid = None
            if cid and n[0] < MAX_REPL:
                n[0] += 1
                out.append(f'<tg-emoji emoji-id="{cid}">{key}</tg-emoji>')
                i += len(key)
            else:
                out.append(ch)
                i += 1
        return "".join(out)

    result = []
    literal = False
    for part in _TAG.split(text):
        if part.startswith("<"):
            if re.match(r"<(?:pre|code)\b", part):
                literal = True
            if part in ("</code>", "</pre>"):
                literal = False
            result.append(part)
        else:
            result.append(part if literal else sub(part))
    return "".join(result)


def _patch(name, field):
    fn = getattr(Bot, name)
    _orig[name] = fn
    params = list(inspect.signature(fn).parameters)
    position = params.index(field) - 1 if field in params else -1

    async def wrapper(self, *a, **kw):
        mode = kw.get("parse_mode")
        value = kw.get(field, a[position] if 0 <= position < len(a) else None)
        if getattr(mode, "value", mode) == "HTML" and isinstance(value, str):
            wrapped = _wrap(value)
            if wrapped != value:
                args, options = list(a), dict(kw)
                if field in kw:
                    options[field] = wrapped
                else:
                    args[position] = wrapped
                try:
                    return await fn(self, *args, **options)
                except BadRequest as ex:
                    if not any(k in str(ex).lower() for k in ("emoji", "entit", "premium", "sticker", "parse", "custom", "too long")):
                        raise
                    if name in ("send_photo", "send_animation"):
                        photo = kw.get(name[5:], a[1] if len(a)>1 else None)
                        if getattr(photo, "seekable", lambda: False)():
                            photo.seek(0)
        return await fn(self, *a, **kw)

    wrapper.__name__ = name
    setattr(Bot, name, wrapper)


async def _load(bot, name):
    try:
        stickers = (await asyncio.wait_for(bot.get_sticker_set(name), timeout=6)).stickers
        result = {}
        for sticker in stickers:
            if sticker.emoji and sticker.custom_emoji_id:
                result.setdefault(sticker.emoji, sticker.custom_emoji_id)
                result.setdefault(sticker.emoji.rstrip("\ufe0f"), sticker.custom_emoji_id)
        return result
    except Exception as exc:
        log.warning("Набор %s недоступен (%s)", name, type(exc).__name__)
        return {}


async def setup(bot):
    names = [*SETS, *PACKS.values()]
    packs = dict(zip(names, await asyncio.gather(*(_load(bot, name) for name in names))))
    MAP.clear()
    for name in SETS:
        for glyph, cid in packs[name].items():
            MAP.setdefault(glyph, cid)
    for topic, name in PACKS.items():
        available = packs[name]
        THEMES[topic] = dict(available)
        for glyph, alternatives in RELATED.get(topic, {}).items():
            cid = next((available[x] for x in (glyph, glyph.rstrip("\ufe0f"), *alternatives) if x in available), None)
            if cid:
                THEMES[topic][glyph] = cid
                THEMES[topic][glyph.rstrip("\ufe0f")] = cid
        log.info("Эмодзи %s · %d", name, len(packs[name]))
    nft = {**THEMES["news"], **THEMES["love"], **THEMES["work"]}
    for glyph, alternatives in {"🎁": "🎀💝💎", "🎨": "🖌🖼✨", "🌌": "🌃🌠✨", "💎": "💠🔹✨", "⭐": "🌟✨"}.items():
        cid = next((nft[c] for c in glyph+alternatives if c in nft), None)
        if cid:
            nft[glyph] = cid
    THEMES["nft"] = nft
    if (MAP or any(THEMES.values()) or dict(_work_icons())) and not _orig:
        for name, field in (("send_message", "text"), ("edit_message_text", "text"), ("send_photo", "caption"),
                            ("send_animation", "caption"), ("edit_message_caption", "caption")):
            _patch(name, field)
