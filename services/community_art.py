"""Персональные карточки Flow. Данные и права проверяются до отрисовки."""
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageDraw, ImageOps

from services.flow_art import DARK, GRAY, WHITE, _font, jpeg, progress_bar
from services.flow_details import _canvas, _stats

BLUE, MINT, HONEY, ROSE = "#A6C6FF", "#92E7C7", "#FFDC96", "#FFACB8"
EDGE, PANEL = "#303848", "#191F2B"


def number(value):
    return f"{value:,}".replace(",", " ")


@lru_cache(maxsize=24)
def _glyph(kind, size, color):
    art = Image.new("RGBA", (256, 256))
    p = ImageDraw.Draw(art)
    def line(*points):
        p.line(points, fill=color, width=14, joint="curve")
    def box(x, y, w, h):
        p.rounded_rectangle((x, y, x+w, y+h), 10, outline=color, width=13)
    if kind == "комната":
        box(39, 20, 173, 211)
        line(163, 128, 181, 128)
    elif kind == "квартира":
        box(42, 18, 166, 213)
        for x in (82, 147):
            for y in (67, 117):
                line(x, y, x+24, y)
        line(103, 230, 103, 172, 150, 172, 150, 230)
    elif kind == "особняк":
        line(14, 89, 128, 21, 242, 89, 14, 89)
        for x in (42, 98, 155, 211):
            line(x, 109, x, 197)
        line(16, 222, 240, 222)
    elif kind == "дом":
        line(11, 120, 128, 18, 245, 120)
        line(43, 102, 43, 222, 104, 222, 104, 150, 152, 150, 152, 222, 213, 222, 213, 102)
    elif kind == "heart":
        p.ellipse((18, 39, 145, 165), fill=color)
        p.ellipse((111, 39, 238, 165), fill=color)
        p.polygon([(34, 145), (222, 145), (128, 230)], fill=color)
    elif kind == "health":
        p.rounded_rectangle((24, 90, 232, 166), 20, fill=color)
        p.rounded_rectangle((90, 24, 166, 232), 20, fill=color)
    elif kind == "food":
        line(19, 122, 237, 122, 190, 211, 66, 211, 19, 122)
        for x,y in [(61,79),(122,48),(187,76)]:
            p.ellipse((x-19,y-19,x+19,y+19), fill=color)
    else:
        for x,y in [(39,112),(95,63),(161,63),(217,112)]:
            p.ellipse((x-23,y-31,x+23,y+31),fill=color)
        p.rounded_rectangle((62,142,194,225),40,fill=color)
        p.ellipse((84,115,172,198), fill=color)
    return art.resize((size, size), Image.Resampling.LANCZOS)


def stamp(im, kind, x, y, size, color):
    glyph = _glyph(kind, size, color)
    im.paste(glyph, (x, y), glyph)


def homes(houses, current, coins, background):
    im, draw, label = _canvas(background)
    label(56, 85, "Недвижимость", 36, 585)
    label(57, 153, "Твой баланс", 23, 515, GRAY)
    label(53, 225, number(coins) + " славКоин", 61, 720, WHITE, "ExtraBold")
    for i, (key, (name, price, pct, _)) in enumerate(houses.items()):
        x, y = 55 + i%2*456, 279 + i//2*171
        chosen = current == key
        accent = MINT if chosen else BLUE
        draw.rounded_rectangle((x, y, x+432, y+150), 21, fill=PANEL, outline=accent if chosen else EDGE, width=2)
        stamp(im, key, x+24, y+28, 62, accent)
        label(x+108, y+51, name, 29, 300)
        label(x+108, y+92, "Твоё жильё" if chosen else number(price)+" славКоин", 23, 300, accent)
        label(x+108, y+126, f"+{pct}% к зарплате", 21, 305, GRAY, "Regular")
    return jpeg(im)


def collection(title, subtitle, entries, background):
    im, draw, label = _canvas(background)
    stamp(im, "pet", 50, 37, 64, BLUE)
    label(128, 85, title, 36, 533)
    label(57, 152, subtitle, 26, 883, WHITE, "Regular")
    if len(entries) <= 3:
        for i, (name, value, note, good) in enumerate(entries):
            y = 201 + 145*i
            draw.rounded_rectangle((56,y,944,y+122),20,fill=PANEL,outline=EDGE,width=2)
            stamp(im, "pet", 82, y+34, 52, MINT if good else HONEY)
            label(165,y+52,name,30,451)
            label(165,y+91,note,22,510,GRAY,"Regular")
            label(911,y+73,value,24,269,MINT if good else HONEY,"Bold","rs")
        return jpeg(im)
    for i, (name, value, note, good) in enumerate(entries[:6]):
        x, y = 55+i%2*456, 188+i//2*153
        draw.rounded_rectangle((x, y, x+431, y+131), 20, fill=PANEL, outline=EDGE, width=2)
        label(x+23, y+43, name, 28, 382)
        label(x+23, y+82, value, 23, 382, MINT if good else HONEY)
        label(x+23, y+113, note, 19, 382, GRAY, "Regular")
    return jpeg(im)


def status(kind, eyebrow, title, sub, facts, background, accent=MINT):
    im, draw, label = _canvas(background)
    stamp(im, kind, 53, 42, 62, accent)
    label(133, 86, eyebrow, 30, 505)
    label(52, 237, title, 79, 842, WHITE, "ExtraBold")
    label(58, 305, sub, 29, 852, WHITE if background[1] else GRAY, "Regular")
    draw.line((58, 439, 941, 439), fill=EDGE, width=2)
    _stats(label, facts)
    return jpeg(im)


def _portrait(im, x, name, avatar, tone):
    size = 154
    mask = Image.new("L", (size*3, size*3))
    ImageDraw.Draw(mask).ellipse((0, 0, size*3-1, size*3-1), fill=255)
    mask = mask.resize((size, size), Image.Resampling.LANCZOS)
    if avatar:
        try:
            with Image.open(BytesIO(avatar)) as source:
                if source.width * source.height > 4000000:
                    raise ValueError("avatar")
                face = ImageOps.fit(source.convert("RGB"), mask.size)
                im.paste(face, (x-77, 161), mask)
                return
        except (OSError, ValueError):
            pass
    im.paste(tone, (x-77, 161, x+77, 315), mask)
    ImageDraw.Draw(im).text((x, 235), name[:1].upper() or "?", fill=DARK, anchor="mm", font=_font(69, "ExtraBold"))


def certificate(a, b, photo_a, photo_b, date, married, background=("8654E0", None)):
    im, draw, label = _canvas(background)
    label(56, 84, "Свидетельство о браке" if married else "Свидетельство пары", 36, 604)
    _portrait(im, 261, a, photo_a, BLUE)
    _portrait(im, 739, b, photo_b, "#D3BAFF")
    draw.ellipse((457, 195, 543, 281), fill=DARK)
    stamp(im, "heart", 471, 207, 58, ROSE)
    for x, name in ((261,a), (739,b)):
        label(x, 384, name, 38, 414, WHITE, "Bold", "ms")
    draw.line((58, 439, 941, 439), fill=EDGE, width=2)
    label(500, 517, "В браке с" if married else "Вместе с", 24, 800, GRAY, "Bold", "ms")
    label(500, 594, date.replace(" ", "   ·   ", 1), 44, 838, WHITE, "Bold", "ms")
    return jpeg(im)
