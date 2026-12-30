"""Flow. Отрисовка без доступа к Telegram, базе и сети."""
import math
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

SIZE = (1000, 680)
COVER = (1000, 460)
DARK = "#0d1017"
WHITE = "#f9fbff"
GRAY = "#abb7c9"
FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
PRESETS = {"blue": ("Синий", "386EF3"), "iris": ("Ирис", "8654E0"),
           "mint": ("Мята", "159880"), "ember": ("Закат", "E86030")}


def _mix(a, b, t):
    return tuple(round(i + (j-i) * t) for i, j in zip(a, b))


@lru_cache(maxsize=1)
def _ribbon():
    # Только одноканальный шаблон формы. Строится один раз на весь процесс.
    w, h = COVER
    rows = bytearray()
    for x in range(w):
        y0 = 237 - 230 * math.tanh((x - 756)/162) + 50 * math.sin((x - 686)/102)
        span = 495 * (.82 + .26 * math.cos((x - 650)/112))
        ramp = bytes(max(0, min(255, round(128 + (y-y0)*148/span))) for y in range(h))
        rows.extend(ramp)
    strip = Image.frombytes("L", (h, w), bytes(rows))
    return strip.transpose(Image.Transpose.TRANSPOSE)


@lru_cache(maxsize=2)
def _mask(photo):
    w, h = COVER
    def fade(v):
        return max(0, min(255, round(255*v)))
    across = Image.frombytes("L", (w, 1), bytes(
        fade(.16 + .76*(x-300)/425) if photo and x > 300 else
        (40 if photo else fade((x-310)/310)) for x in range(w)))
    down = Image.frombytes("L", (1, h), bytes(
        fade((460-y)/(185 if photo else 152)) for y in range(h)))
    return ImageChops.multiply(across.resize(COVER), down.resize(COVER))


@lru_cache(maxsize=4)
def _wave(hex_color):
    base = tuple(bytes.fromhex(hex_color))
    night = (13, 16, 23)
    stops = [(0, night), (52, _mix(night, base, .06)), (84, _mix(night, base, .38)),
             (113, _mix(base, (87, 162, 255), .16)), (126, _mix(base, (234, 255, 255), .65)),
             (130, base), (155, _mix(base, (3, 5, 28), .26)),
             (188, _mix(base, night, .82)), (240, night), (255, night)]
    palette = []
    for (a, c1), (b, c2) in zip(stops, stops[1:]):
        palette.extend(_mix(c1, c2, (i-a)/(b-a)) for i in range(a, b))
    palette.append(night)
    rgb = Image.merge("RGB", [_ribbon().point([c[i] for c in palette]) for i in range(3)])
    return Image.composite(rgb, Image.new("RGB", COVER, DARK), _mask(False))


def prepare_photo(data, dimensions=COVER):
    """Только статичное Telegram-фото. Фильтруем и храним одну и ту же область без EXIF."""
    with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as source:
        if source.width * source.height > 4_000_000 or getattr(source, "is_animated", False):
            raise ValueError("invalid photo")
        if min(source.size) < 160:
            raise ValueError("small photo")
        rgb = ImageOps.exif_transpose(source).convert("RGB")
        art = ImageOps.fit(rgb, dimensions, method=Image.Resampling.LANCZOS)
    buf = BytesIO()
    art.save(buf, "JPEG", quality=83)
    if buf.tell() > 512_000:
        raise ValueError("large photo")
    return buf.getvalue()


@lru_cache(maxsize=48)
def _font(size, weight):
    try:
        return ImageFont.truetype(str(FONT_DIR / f"Inter-{weight}.otf"), size)
    except OSError:
        fallback = "DejaVuSans.ttf" if weight == "Regular" else "DejaVuSans-Bold.ttf"
        return ImageFont.truetype(str(FONT_DIR / fallback), size)


def _fit(text, size, width, weight, minimum):
    while size > minimum and _font(size, weight).getlength(text) > width:
        size -= 2
    font = _font(size, weight)
    if font.getlength(text) > width:
        while text and font.getlength(text + "…") > width:
            text = text[:-1]
        text += "…"
    return text, font


def _avatar(canvas, data, initial):
    mask = Image.new("L", (504, 504))
    ImageDraw.Draw(mask).ellipse((0, 0, 503, 503), fill=255)
    mask = mask.resize((126, 126), Image.Resampling.LANCZOS)
    if data:
        try:
            with Image.open(BytesIO(data)) as img:
                pic = ImageOps.fit(img.convert("RGB"), mask.size)
            canvas.paste(pic, (48, 48), mask)
            return
        except (OSError, ValueError):
            pass
    canvas.paste("#aacbff", (48, 48, 174, 174), mask)
    ImageDraw.Draw(canvas).text((111, 109), initial, fill=DARK, anchor="mm", font=_font(60, "ExtraBold"))


def _shape(canvas, kind, x, y):
    icon = Image.new("RGBA", (144, 144))
    pen = ImageDraw.Draw(icon)
    if kind == "check":
        pts = [(72 + (71 if i % 2 == 0 else 63)*math.cos(i*math.pi/12),
                72 + (71 if i % 2 == 0 else 63)*math.sin(i*math.pi/12)) for i in range(24)]
        pen.polygon(pts, fill="#5389ff")
        pen.line([(43, 72), (65, 92), (104, 51)], fill=WHITE, width=13, joint="curve")
        r = 18
    else:
        pen.polygon([(72+68*math.sin(t)**3, 72-4*(13*math.cos(t)-5*math.cos(2*t)
                     -2*math.cos(3*t)-math.cos(4*t)+2)) for t in (i*math.pi/40 for i in range(81))],
                    fill="#83afff")
        r = 14
    icon = icon.resize((2*r, 2*r), Image.Resampling.LANCZOS)
    canvas.paste(icon, (x-r, y-r), icon)


def flow_canvas(theme, photo):
    seasonal = re.fullmatch(r"pass-([0-9]{1,6})-(5|20)", theme)
    if not seasonal and not re.fullmatch(r"[a-fA-F0-9]{6}", theme):
        theme = "386EF3"
    im = Image.new("RGB", SIZE, DARK)
    if photo:
        try:
            with Image.open(BytesIO(photo), formats=["JPEG"]) as pic:
                if pic.size != COVER:
                    raise ValueError("background size")
                im.paste(pic.convert("RGB"), (0, 0), _mask(True))
        except (ValueError, OSError):
            photo = None
    if not photo and seasonal:
        from services.season_art import cover
        im.paste(cover(*map(int, seasonal.groups())), (0, 0))
    elif not photo:
        im.paste(_wave(theme), (0, 0))
    draw = ImageDraw.Draw(im)
    bx = 706
    if photo:
        draw.rounded_rectangle((688, 42, 866, 91), 24, fill=DARK)
    for i in range(3):
        x = bx + i * 10
        draw.polygon([(x, 76), (x+7, 58), (x+14, 58), (x+7, 76)], fill=WHITE)
    draw.text((bx+43, 75), "clavabit", font=_font(24, "ExtraBold"), fill=WHITE, anchor="ls")
    return im


def progress_bar(draw, pct):
    draw.rounded_rectangle((58, 434, 941, 443), 5, fill="#293146")
    if pct:
        draw.rounded_rectangle((58, 434, 58+max(2, round(883*pct)), 443), 5, fill="#85b1ff")


def jpeg(im):
    buf = BytesIO()
    im.save(buf, "JPEG", quality=88, subsampling=0)
    buf.seek(0)
    return buf


@lru_cache(maxsize=13)
def _company_logo(sym):
    colors = dict(zip("SVD SPL SLM SLC SLB SOZ STS SYX SBX SBN SDG SPP SGM".split(),
                      "86e7bd bba1ff 77c3ff ffd285 ff93cb 77ddf3 ff979a ffac80 a8e8a0 80e5ce ffd491 a5e689 c7abff".split()))
    ink = "#" + colors.get(sym, "ffffff")
    icon = Image.new("RGBA", (256,256))
    d = ImageDraw.Draw(icon)
    d.rounded_rectangle((2,2,253,253), 78, fill="#131829", outline=ink, width=5)

    def line(*coords):
        d.line([v*8 for v in coords], fill=ink, width=15, joint="curve")

    def ring(x,y,r):
        d.ellipse(((x-r)*8,(y-r)*8,(x+r)*8,(y+r)*8), outline=ink, width=14)

    if sym == "SVD":
        line(6,13,16,7,26,13,16,19,6,13)
        line(6,18,16,24,26,18)
    elif sym == "SPL":
        line(16,12,11,10,7,13,7,18,11,25,16,24,21,25,25,16,24,12,21,10,16,12)
        line(16,9,20,5)
    elif sym == "SLM":
        for x in (6,12,18):
            line(x,23,x+7,9)
    elif sym == "SLC":
        d.arc((48,48,208,208),45,315,fill=ink,width=15)
        line(20,12,13,12,12,16,19,16,18,20,12,20)
    elif sym == "SLB":
        ring(12,18,6)
        ring(20,18,6)
        line(15,10,18,6,23,6,20,9,15,10)
    elif sym == "SOZ":
        line(7,12,16,7,25,12,25,21,16,26,7,21,7,12,16,17,25,12)
        line(16,17,16,26)
    elif sym == "STS":
        line(18,5,8,18,15,18,14,27,24,14,17,14,18,5)
    elif sym == "SYX":
        line(8,8,16,17,24,8)
        line(16,17,16,25)
    elif sym == "SBX":
        ring(22,17,4)
        line(7,13,21,13,21,20,17,25,11,25,7,20,7,13)
        for x in (11,16):
            line(x,7,x,10)
    elif sym == "SBN":
        line(6,13,16,6,26,13,6,13)
        for x in (10,16,22):
            line(x,15,x,22)
        line(6,25,26,25)
    elif sym == "SDG":
        line(7,15,8,6,14,11,18,11,24,6,25,17,22,23,16,25,10,23,7,15)
        for x in (12,20):
            line(x,15,x,17)
        line(14,20,18,20)
    elif sym == "SPP":
        for x in (11,21):
            ring(x,12,4)
        line(7,14,5,18,9,23,23,23,27,18,25,14)
        line(11,19,21,19)
    elif sym == "SGM":
        line(23,8,9,8,17,16,9,24,23,24)
    return icon.resize((62,62), Image.Resampling.LANCZOS)


@lru_cache(maxsize=4)
def _medal(tier):
    base, rim, shine = {
        "обычная": ("#536477", "#acbfd2", "#e4effa"),
        "редкая": ("#2557b9", "#63b4ff", "#d0eeff"),
        "эпическая": ("#6c35bb", "#b586ff", "#f3ddff"),
        "легендарная": ("#bd611d", "#ffba43", "#fff3b6"),
    }[tier]
    badge = Image.new("RGBA", (240, 256))
    d = ImageDraw.Draw(badge)
    for x, sign in ((76, -1), (164, 1)):
        d.polygon([(x-26,130),(x+26,130),(x+sign*25+36,249),
                   (x+sign*25,225),(x+sign*25-36,249)], fill=base)
    d.ellipse((25, 4, 215, 194), fill=rim, outline=shine, width=5)
    d.ellipse((41, 20, 199, 178), fill=base, outline=shine, width=3)
    star = []
    for i in range(10):
        a = i * math.pi / 5
        r = 62 if i % 2 == 0 else 31
        star.append((120 + r*math.sin(a), 99 - r*math.cos(a)))
    d.polygon(star, fill=shine)
    return badge.resize((60, 64), Image.Resampling.LANCZOS)


def render(info, avatar=None, theme="386EF3", photo=None):
    im = ImageOps.expand(flow_canvas(theme, photo), border=(0, 0, 0, 100), fill=DARK)
    draw = ImageDraw.Draw(im)

    def label(x, y, text, size, color=WHITE, weight="Regular", anchor="ls"):
        draw.text((x, y), text, fill=color, font=_font(size, weight), anchor=anchor)

    name = info["name"] or "Игрок"
    _avatar(im, avatar, name[0].upper()[:1])
    frame = re.fullmatch(r"pass-([0-9]{1,6})-(10|30)", info.get("frame") or "")
    if frame:
        from services.season_art import border
        ring = border(*map(int, frame.groups()))
        im.paste(ring, (11, 11), ring)
    for index, sym in enumerate(info.get("logos", ())[:3]):
        badge = _company_logo(sym)
        im.paste(badge, (221 + index*73, 82), badge)
    tag = info.get("clan_tag")
    reserved = round(_font(32,"Bold").getlength(f"[{tag}]"))+20 if tag else 0
    name, f = _fit(name, 88, (585 if info["owner"] else 640)-reserved, "ExtraBold", 42)
    draw.text((52, 274), name, font=f, anchor="ls", fill=WHITE, stroke_width=int(bool(photo)), stroke_fill=DARK)
    if info["owner"]:
        _shape(im, "check", 77 + round(f.getlength(name)), 274-round(f.size*.34))
    if tag:
        x = 52 + round(f.getlength(name)) + (64 if info["owner"] else 18)
        draw.text((x,274), f"[{tag}]", font=_font(32,"Bold"), anchor="ls", fill="#c6b6ff",
                  stroke_width=int(bool(photo)), stroke_fill=DARK)
    sub, f = _fit(info["sub"], 26, 760, "Regular", 20)
    draw.text((57, 324), sub, fill=WHITE if photo else GRAY, font=f, anchor="ls",
              stroke_width=int(bool(photo)), stroke_fill=DARK)
    pct = max(0, min(1, info["progress"]))
    label(58, 410, f"Уровень {info['level']}", 23, WHITE, "Bold")
    label(940, 410, f"{int(pct*100)}%", 23, WHITE, "Bold", "rs")
    progress_bar(draw, pct)
    draw.rounded_rectangle((50, 479, 950, 565), 22, fill="#191f2c")
    tag = info.get("personal") or ""
    label(76, 531, "#" if tag else "Тег", 27, "#91bcff", "Bold")
    tag_text, font = _fit(tag or "не выбран", 28, 380, "Bold", 20)
    draw.text((104 if tag else 136, 531), tag_text, font=font, anchor="ls", fill=WHITE if tag else GRAY)
    draw.line((513, 500, 513, 544), fill="#384154", width=2)
    label(546, 530, "Награды", 23, GRAY, "Bold")
    amount, font = _fit(str(info.get("award_count", 0)), 28, 78, "Bold", 16)
    draw.text((663, 532), amount, font=font, anchor="ls", fill=WHITE)
    for i, tier in enumerate(info.get("medals", [])[:3]):
        badge = _medal(tier)
        im.paste(badge, (868 - 62*i, 490), badge)
    rep = info["rep"]
    count = info["voters"]
    stats = [(57, 237, "Репутация", f"{rep:+d}" if rep else "0", f"Оценили: {count}"),
             (320, 220, "Баланс", f"{info['coins']:,}".replace(",", " "), "славКоин"),
             (568, 184, "Серия", str(info["streak"]), "дней подряд"),
             (782, 165, "В чате", str(info["days"]), "дней")]
    for x, width, title, value, desc in stats:
        label(x, 624, title, 21, GRAY, "Bold")
        value, f = _fit(value, 47, width, "Bold", 20)
        draw.text((x-2, 685), value, font=f, fill=WHITE, anchor="ls")
        label(x, 725, desc, 18, GRAY)
    _shape(im, "heart", 204, 616)
    return jpeg(im)
