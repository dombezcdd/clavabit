"""Данные карточек и проверка пользовательских обложек."""
import asyncio
import base64
import os
from datetime import timedelta

import httpx

from config import FMT, OWNER_ID
from core.ranks import rank_of_id, rank_title
from core.utils import level_need, level_of, now, old_title, today, urow
from database.db import db
from database.state import state_get
from services.economy import coins_of
from services.flow_art import render
from services import season_style as styles
from services.profile_bento import _clean

DEFAULT = ("386EF3", None)
_render_slot = asyncio.Semaphore(1)


def background(uid):
    cover = styles.selected(uid)["cover"]
    return (cover, None) if cover else base_background(uid)


def base_background(uid):
    row = db.execute("SELECT color, photo FROM flow_backgrounds WHERE user_id=?", (uid,)).fetchone()
    return (row["color"], row["photo"]) if row else DEFAULT


def save_background(uid, value):
    with db:
        styles.clear(uid, "cover")
        if value == DEFAULT:
            db.execute("DELETE FROM flow_backgrounds WHERE user_id=?", (uid,))
        else:
            db.execute("INSERT OR REPLACE INTO flow_backgrounds(user_id,color,photo) VALUES(?,?,?)",
                       (uid, value[0], value[1]))


def data(uid):
    row = urow(uid)
    owner = str(uid) == str(OWNER_ID or state_get("owner_id") or "")
    rank = rank_of_id(uid)
    role = "Владелец" if owner else (rank_title(rank) or "Участник")
    username = row["username"]
    name = _clean(row["nick"] or row["name"]) or username or "Игрок"
    sub = "  ·  ".join(s for s in ("@" + username if username else "", _clean(row["ztitle"]), role) if s)
    xp = row["xp"] or 0
    level = level_of(xp)
    start = level_need(level)
    progress = 1 if level >= 100 else (xp-start)/max(1, level_need(level+1)-start)
    yesterday = (now()-timedelta(days=1)).strftime(FMT)
    streak = (row["streak"] or 0) if row["last_day"] in (today(), yesterday) else 0
    # В rep_log встречаются и положительные, и отрицательные оценки.
    voters = db.execute("SELECT COUNT(DISTINCT giver) FROM rep_log WHERE target=?", (uid,)).fetchone()[0]
    return dict(name=name, sub=sub, level=level, progress=progress, owner=owner, voters=voters,
                rep=row["rep"] or 0, coins=coins_of(uid), streak=streak, days=max(0, old_title(row["first_seen"])[1]))


async def _avatar(bot, uid):
    photos = await bot.get_user_profile_photos(uid, limit=1)
    if photos.total_count:
        file = await photos.photos[0][0].get_file()
        return bytes(await file.download_as_bytearray())


async def card(bot, uid, draft=None, *, frame=None, chat_id=None):
    try:
        avatar = await asyncio.wait_for(_avatar(bot, uid), timeout=5)
    except Exception:
        avatar = None
    info = data(uid)
    from services.clan_cards import tag_of
    member = db.execute("SELECT clan_id FROM users WHERE user_id=?", (uid,)).fetchone()
    info["clan_tag"] = tag_of(db,member[0]) if member else ""
    from services.profile_tags import current, TAGS
    from services.awards import overview
    from config import CHAT_ID, ALLOWED
    key = current(urow(uid))
    from services.member_tags import current as paid_tag
    info["personal"] = paid_tag(uid) or (TAGS[key].split(" ", 1)[1] if key else "")
    info["award_count"], info["medals"] = overview(chat_id if chat_id in ALLOWED else CHAT_ID, uid)
    from services.market_view import logos
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='exchange_explore'").fetchone():
        info["logos"] = logos(uid)
    info["frame"] = styles.selected(uid)["frame"] if frame is None else frame
    color, photo = draft if draft is not None else background(uid)
    async with _render_slot:
        return await asyncio.to_thread(render, info, avatar, color, photo)


def uploads_enabled():
    return bool(os.getenv("FLOW_MODERATION_KEY", "").strip())


async def allowed_photo(photo):
    """True — разрешено, False — отклонено, None — нет надёжного результата."""
    key = os.getenv("FLOW_MODERATION_KEY", "").strip()
    if not key:
        return None
    url = "data:image/jpeg;base64," + base64.b64encode(photo).decode("ascii")
    payload = {"model": "omni-moderation-latest",
               "input": [{"type": "image_url", "image_url": {"url": url}}]}
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
            response = await client.post("https://api.openai.com/v1/moderations",
                                         headers={"Authorization": "Bearer " + key}, json=payload)
            response.raise_for_status()
            results = response.json()["results"]
        if len(results) != 1:
            return None
        result = results[0]
        categories = result["categories"]
        if result["flagged"] is True or any(categories.values()):
            return False
        if result["flagged"] is not False or categories.get("sexual") is not False:
            return None
        if "image" not in result["category_applied_input_types"]["sexual"]:
            return None
        score = result["category_scores"]["sexual"]
        if isinstance(score, bool) or not isinstance(score, (int, float)):
            return None
        return 0 <= score < 0.1
    except (httpx.HTTPError, AttributeError, LookupError, TypeError, ValueError):
        return None
