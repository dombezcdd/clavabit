"""Закладки на публичные подарки Telegram и кэш их анимаций."""
import html
import json
import re
import time
from io import BytesIO

from database.db import db

PAGE_SIZE = 5


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS nft230_gifts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT COLLATE NOCASE UNIQUE NOT NULL,
            info TEXT NOT NULL, updated INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS nft230_stars(
            uid INTEGER NOT NULL, gift INTEGER NOT NULL, UNIQUE(uid,gift))""")
        db.execute("CREATE INDEX IF NOT EXISTS nft230_by_gift ON nft230_stars(gift)")
        db.execute("""CREATE TABLE IF NOT EXISTS nft230_media(
            cache_key TEXT PRIMARY KEY, media TEXT NOT NULL, updated INTEGER NOT NULL, used INTEGER NOT NULL)""")


def track(gift, info):
    slug = "-".join(gift)
    with db:
        db.execute("""INSERT INTO nft230_gifts(slug, info, updated) VALUES(?,?,?)
            ON CONFLICT(slug) DO UPDATE SET info=excluded.info, updated=excluded.updated
            WHERE excluded.info <> '{}'""", (slug, json.dumps(info, ensure_ascii=False), int(time.time())))
    return lookup(slug)


def lookup(value):
    field = "id" if isinstance(value, int) else "slug"
    row = db.execute(f"SELECT id,slug,info FROM nft230_gifts WHERE {field}=?", (value,)).fetchone()
    if row:
        return row[0], tuple(row[1].rsplit("-", 1)), json.loads(row[2])


def favorite(uid, gid, remove=False):
    with db:
        if remove:
            return db.execute("DELETE FROM nft230_stars WHERE uid=? AND gift=?", (uid, gid)).rowcount
        return db.execute("INSERT OR IGNORE INTO nft230_stars(uid,gift) "
                          "SELECT ?,id FROM nft230_gifts WHERE id=?", (uid, gid)).rowcount


def collection(uid, page):
    total = db.execute("SELECT COUNT(*) FROM nft230_stars WHERE uid=?", (uid,)).fetchone()[0]
    page = max(0, min(page, (total - 1) // PAGE_SIZE))
    rows = db.execute("""SELECT g.id,g.slug FROM nft230_stars s JOIN nft230_gifts g ON s.gift=g.id
                         WHERE s.uid=? ORDER BY s.rowid DESC LIMIT ? OFFSET ?""",
                      (uid, PAGE_SIZE, page * PAGE_SIZE)).fetchall()
    return total, page, [(gid, tuple(slug.rsplit("-", 1))) for gid, slug in rows]


def cache_key(gifts):
    return ",".join("-".join(g).lower() for g in gifts)


def cached(gifts):
    now = int(time.time())
    key = cache_key(gifts)
    row = db.execute("SELECT media FROM nft230_media WHERE cache_key=? AND updated>?",
                     (key, now-86400)).fetchone()
    if row:
        with db:
            db.execute("UPDATE nft230_media SET used=? WHERE cache_key=?", (now, key))
        return row[0]


def cache(gifts, media, complete=True):
    key = cache_key(gifts)
    now = int(time.time())
    with db:
        db.execute("DELETE FROM nft230_media WHERE cache_key=?", (key,))
        if media:
            # При неполном фоне или описании повторим загрузку через пять минут.
            db.execute("INSERT INTO nft230_media VALUES(?,?,?,?)",
                       (key, media, now if complete else now-86400+300, now))
            db.execute("DELETE FROM nft230_media WHERE rowid IN (SELECT rowid FROM nft230_media "
                       "ORDER BY used DESC, rowid DESC LIMIT -1 OFFSET 256)")
            db.execute("""DELETE FROM nft230_gifts WHERE updated<? AND NOT EXISTS
                          (SELECT 1 FROM nft230_stars WHERE gift=nft230_gifts.id)""", (now-90*86400,))


def parse_page(page):
    """Только публичные характеристики, цвета и координаты Telegram. Без данных владельца."""
    info = {}
    for key, cell in re.findall(r"<th[^>]*>\s*(Model|Backdrop|Symbol|Quantity)\s*</th>\s*<td[^>]*>(.*?)</td>", page, re.S):
        head, _, tail = cell.partition("<mark")
        value = " ".join(html.unescape(re.sub("<[^>]+>", "", head)).split())[:48]
        if key == "Quantity":
            value = value.split(" issued")[0]
        percent = re.search(r"\d+(?:[.,]\d+)?%", tail)
        if value:
            info[key] = value + (" · " + percent[0].replace(".", ",") if percent else "")
    svg = page.partition('id="giftGradient"')[2].partition("</svg>")[0]
    colors = re.findall(r'stop-color="(#[a-fA-F0-9]{6})"', svg)[:2]
    flood = re.search(r'flood-color="(#[a-fA-F0-9]{6})"', svg)
    pattern = re.search(r'<image id="giftPattern"[^>]+?href="([^"]+)"', svg)
    marks = re.findall(r'<g opacity="([\d.]+)" transform="translate\(([-\d.]+),\s*([-\d.]+)\)">\s*'
                       r'<use xlink:href="#giftPattern" transform="scale\(([\d.]+)\)"', svg)
    art = dict(colors=colors, ink=flood[1] if flood else "#000000", marks=marks[:100],
               url=html.unescape(pattern[1]) if pattern else "", symbol=None)
    return info, art


def background(art, size):
    """Вырезаем центральный квадрат из фона Telegram 420×280 без модели и номера."""
    from PIL import Image
    colors = art["colors"]
    if len(colors) != 2:
        colors = ["#8062B6", "#43365E"]
    rad = Image.radial_gradient("L").resize((size, size))
    tile = Image.composite(Image.new("RGB", (size, size), colors[1]),
                           Image.new("RGB", (size, size), colors[0]), rad)
    if not art["symbol"]:
        return tile
    with Image.open(BytesIO(art["symbol"])) as src:
        if src.width * src.height > 1_000_000:
            return tile
        alpha = src.convert("RGBA").getchannel("A")
    ratio = size / 280
    for mark in art["marks"]:
        opacity, x, y, scale = map(float, mark)
        if not (0 < opacity <= 1 and -100 <= x <= 420 and -100 <= y <= 280 and 0 < scale <= 1):
            continue
        side = max(1, round(100 * scale * ratio))
        mask = alpha.resize((side, side), Image.Resampling.LANCZOS).point(lambda v: round(v * opacity))
        left, top = round((x-70)*ratio), round(y*ratio)
        tile.paste(art["ink"], (left, top, left+side, top+side), mask)
    return tile
