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


def prepare_photo(data):
    """Только статичное Telegram-фото. Фильтруем и храним одну и ту же область без EXIF."""
    with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as source:
        if source.width * source.height > 4_000_000 or getattr(source, "is_animated", False):
            raise ValueError("invalid photo")
        if min(source.size) < 160:
            raise ValueError("small photo")
        rgb = ImageOps.exif_transpose(source).convert("RGB")
        art = ImageOps.fit(rgb, COVER, method=Image.Resampling.LANCZOS)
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


def render(info, avatar=None, theme="386EF3", photo=None):
    im = flow_canvas(theme, photo)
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
    name, f = _fit(name, 88, 585 if info["owner"] else 640, "ExtraBold", 42)
    draw.text((52, 274), name, font=f, anchor="ls", fill=WHITE, stroke_width=int(bool(photo)), stroke_fill=DARK)
    if info["owner"]:
        _shape(im, "check", 77 + round(f.getlength(name)), 274-round(f.size*.34))
    sub, f = _fit(info["sub"], 26, 760, "Regular", 20)
    draw.text((57, 324), sub, fill=WHITE if photo else GRAY, font=f, anchor="ls",
              stroke_width=int(bool(photo)), stroke_fill=DARK)
    pct = max(0, min(1, info["progress"]))
    label(58, 410, f"Уровень {info['level']}", 23, WHITE, "Bold")
    label(940, 410, f"{int(pct*100)}%", 23, WHITE, "Bold", "rs")
    progress_bar(draw, pct)
    rep = info["rep"]
    count = info["voters"]
    stats = [(57, 237, "Репутация", f"{rep:+d}" if rep else "0", f"Оценили: {count}"),
             (320, 220, "Баланс", f"{info['coins']:,}".replace(",", " "), "славКоин"),
             (568, 184, "Серия", str(info["streak"]), "дней подряд"),
             (782, 165, "В чате", str(info["days"]), "дней")]
    for x, width, title, value, desc in stats:
        label(x, 524, title, 21, GRAY, "Bold")
        value, f = _fit(value, 47, width, "Bold", 20)
        draw.text((x-2, 585), value, font=f, fill=WHITE, anchor="ls")
        label(x, 625, desc, 18, GRAY)
    _shape(im, "heart", 204, 516)
    return jpeg(im)
