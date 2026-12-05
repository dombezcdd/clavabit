# -*- coding: utf-8 -*-
"""Карточка профиля «Bento · лёд»: большие стеклянные плитки (Pillow, шрифт Inter из assets/fonts)."""

import math
import os
from io import BytesIO

from config import BASE

W, H, SS = 1000, 680, 2
ICE, ICE2, BLUE, NAVY = (127, 216, 255), (214, 244, 255), (59, 130, 246), (30, 58, 138)
GOLD1, GOLD2 = (255, 226, 154), (255, 179, 71)
_f = {}


def _font(size, weight="Regular"):
    from PIL import ImageFont
    key = (size, weight)
    if key not in _f:
        for p in (os.path.join(BASE, "assets", "fonts", f"Inter-{weight}.otf"),):
            try:
                _f[key] = ImageFont.truetype(p, int(size * SS))
                break
            except Exception:
                continue
        else:
            from services.monopoly_board import _font as dj
            _f[key] = dj(int(size * SS), weight != "Regular")
    return _f[key]


def _clean(text):
    import unicodedata
    out = []
    for ch in unicodedata.normalize("NFKC", text or ""):
        o = ord(ch)
        if ch.isalnum() and (o < 0x0250 or 0x0400 <= o <= 0x04FF) or ch in " .,-_'!?@#&()+·:":
            out.append(ch)
    return " ".join("".join(out).split())


def _n(v):
    try:
        return f"{int(v):,}".replace(",", " ")
    except (TypeError, ValueError):
        return str(v)


def _fit(text, weight, size, maxw, minsize=14):
    from PIL import Image, ImageDraw
    d = ImageDraw.Draw(Image.new("L", (4, 4)))
    while size > minsize and d.textlength(text, font=_font(size, weight)) > maxw * SS:
        size -= 1
    return _font(size, weight)


def _grad(w, h, stops):
    """диагональный градиент 145° из 3 цветов -> RGB"""
    from PIL import Image, ImageChops, ImageOps
    g = Image.linear_gradient("L")
    hz = g.rotate(90, expand=True).resize((w, h))
    vt = g.resize((w, h))
    t = ImageChops.add(hz, vt, scale=2)
    return ImageOps.colorize(t, black=stops[0], mid=stops[1], white=stops[2])


def _rmask(w, h, r):
    from PIL import Image, ImageDraw
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m


# ---------- значки (рисуем фигурами, чтобы не зависеть от шрифта с эмодзи) ----------
def _poly(d, cx, cy, s, pts, fill):
    d.polygon([((cx + x * s) * SS, (cy + y * s) * SS) for x, y in pts], fill=fill)


def _ic_job(d, cx, cy, s, c):
    d.rounded_rectangle(((cx - s) * SS, (cy - .45 * s) * SS, (cx + s) * SS, (cy + .75 * s) * SS), .22 * s * SS, fill=c)
    d.rounded_rectangle(((cx - .4 * s) * SS, (cy - .95 * s) * SS, (cx + .4 * s) * SS, (cy - .3 * s) * SS), .15 * s * SS, outline=c, width=int(.2 * s * SS))
    d.rectangle(((cx - s) * SS, (cy + .1 * s) * SS, (cx + s) * SS, (cy + .18 * s) * SS), fill=(14, 20, 40))


def _ic_clan(d, cx, cy, s, c):
    _poly(d, cx, cy, s, [(0, -1), (.9, -.7), (.9, .15), (0, 1), (-.9, .15), (-.9, -.7)], c)
    _poly(d, cx, cy, s, [(0, -.62), (.52, -.42), (.52, .1), (0, .62), (-.52, .1), (-.52, -.42)], (14, 20, 40))
    _poly(d, cx, cy, s, [(0, -.35), (.28, -.22), (.28, .06), (0, .34), (-.28, .06), (-.28, -.22)], c)


def _ic_love(d, cx, cy, s, c):
    d.ellipse(((cx - .8 * s) * SS, (cy - .55 * s) * SS, (cx + .8 * s) * SS, (cy + 1.05 * s) * SS), outline=c, width=int(.3 * s * SS))
    _poly(d, cx, cy - .95 * s, s * .62, [(-.7, 0), (-.35, -.6), (.35, -.6), (.7, 0), (0, .8)], c)


def _ic_paw(d, cx, cy, s, c):
    d.ellipse(((cx - .6 * s) * SS, (cy + .0 * s) * SS, (cx + .6 * s) * SS, (cy + .95 * s) * SS), fill=c)
    for dx, dy, r in ((-.85, -.25, .27), (-.3, -.75, .3), (.3, -.75, .3), (.85, -.25, .27)):
        d.ellipse(((cx + (dx - r) * s) * SS, (cy + (dy - r) * s) * SS, (cx + (dx + r) * s) * SS, (cy + (dy + r) * s) * SS), fill=c)


def _flame(d, cx, cy, s):
    _poly(d, cx, cy, s, [(0, -1), (.5, -.3), (.75, .3), (.45, .85), (0, 1), (-.45, .85), (-.75, .3), (-.5, -.05), (-.28, .12), (-.3, -.35)], (255, 150, 60))
    _poly(d, cx, cy + .25 * s, s * .55, [(0, -.5), (.5, .2), (.35, .8), (0, 1), (-.35, .8), (-.5, .2)], (255, 220, 120))


def _spark(canvas, x, y, w, h, vals, color):
    from PIL import Image, ImageDraw
    if not vals or max(vals) <= 0:
        return
    top = max(vals)
    n = len(vals)
    pts = [(x + w * i / (n - 1), y + h - (h - 6) * (v / top) - 3) for i, v in enumerate(vals)]
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    poly = [(px * SS, py * SS) for px, py in pts] + [((x + w) * SS, (y + h) * SS), (x * SS, (y + h) * SS)]
    fill = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(fill).polygon(poly, fill=color + (255,))
    fade = Image.linear_gradient("L").resize((canvas.size[0], int(h * SS)))
    amask = Image.new("L", canvas.size, 0)
    amask.paste(fade.point(lambda v: int(95 * (1 - v / 255))), (0, int(y * SS)))
    from PIL import ImageChops
    fill.putalpha(ImageChops.multiply(fill.getchannel("A"), amask))
    canvas.alpha_composite(fill)
    d.line([(px * SS, py * SS) for px, py in pts], fill=color + (255,), width=int(3 * SS), joint="curve")
    canvas.alpha_composite(lay)


def _gtext(canvas, xy, text, font, c1, c2):
    """текст с горизонтальным градиентом"""
    from PIL import Image, ImageDraw
    m = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(m).text((xy[0] * SS, xy[1] * SS), text, font=font, fill=255, anchor="ls")
    bb = m.getbbox()
    if not bb:
        return
    gw = Image.linear_gradient("L").rotate(90, expand=True).resize((bb[2] - bb[0], bb[3] - bb[1]))
    from PIL import ImageOps
    col = ImageOps.colorize(gw, c1, c2).convert("RGBA")
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    lay.paste(col, (bb[0], bb[1]))
    lay.putalpha(m)
    canvas.alpha_composite(lay)


def profile_card_bento(info, avatar=None):
    """info: uid,name,sub,level,title,xp_pct,xp_next(str),coins,chips,chips_best,streak,week[7 bool],activity[14],
    job(tuple|None: название, звание, смен), clan(tuple|None: название, участников), love(tuple|None: тип, имя, дней),
    cats, rep, days, vip"""
    from PIL import Image, ImageDraw, ImageFilter, ImageOps
    sw, sh = W * SS, H * SS
    # фон: тёмная основа + цветные пятна
    base = Image.new("RGB", (W // 4, H // 4), (5, 8, 16))
    bd = ImageDraw.Draw(base)
    for cx, cy, r, col, a in ((.45, -.05, .34, BLUE, .5), (1.0, .95, .3, (34, 211, 238), .36), (.0, 1.0, .2, (40, 70, 200), .3)):
        lay = Image.new("RGB", base.size, (0, 0, 0))
        ImageDraw.Draw(lay).ellipse(((cx - r) * base.width, (cy - r * 1.4) * base.height, (cx + r) * base.width, (cy + r * 1.4) * base.height),
                                    fill=tuple(int(c * a) for c in col))
        from PIL import ImageChops
        base = ImageChops.add(base, lay.filter(ImageFilter.GaussianBlur(14)))
    canvas = base.resize((sw, sh), Image.BICUBIC).convert("RGBA")

    M, G = 24, 14
    cw = (W - 2 * M - 3 * G) / 4
    rows = [(H - 2 * M - 2 * G) * k / 2.8 for k in (1, 1, .8)]
    ry = [M, M + rows[0] + G, M + rows[0] + rows[1] + 2 * G]

    def rect(c, r, cs=1, rs=1):
        x = M + c * (cw + G)
        y = ry[r]
        h = sum(rows[r:r + rs]) + G * (rs - 1)
        return x, y, cw * cs + G * (cs - 1), h

    # стеклянные плитки
    glass = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glass)
    tiles = [rect(2, 0), rect(3, 0), rect(2, 1), rect(3, 1), rect(0, 2), rect(1, 2), rect(2, 2), rect(3, 2)]
    for x, y, w, h in tiles:
        gd.rounded_rectangle((x * SS, y * SS, (x + w) * SS, (y + h) * SS), 26 * SS, fill=(255, 255, 255, 20), outline=(255, 255, 255, 38), width=2)
    canvas.alpha_composite(glass)

    # hero
    hx, hy, hw, hh = rect(0, 0, 2, 2)
    hero = _grad(int(hw * SS), int(hh * SS), (ICE, BLUE, NAVY)).convert("RGBA")
    hero.putalpha(_rmask(int(hw * SS), int(hh * SS), 26 * SS))
    canvas.alpha_composite(hero, (int(hx * SS), int(hy * SS)))
    d = ImageDraw.Draw(canvas)
    if info.get("vip"):
        d.rounded_rectangle((hx * SS, hy * SS, (hx + hw) * SS, (hy + hh) * SS), 26 * SS, outline=GOLD2, width=6)
    # аватар
    R, ax, ay = 62, hx + 28 + 62, hy + 28 + 62
    ring = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse(((ax - R - 3) * SS, (ay - R - 3) * SS, (ax + R + 3) * SS, (ay + R + 3) * SS), outline=(255, 255, 255, 215), width=int(4 * SS))
    done = False
    if avatar:
        try:
            a = ImageOps.fit(Image.open(BytesIO(avatar)).convert("RGB"), (R * 2 * SS, R * 2 * SS))
            m = Image.new("L", a.size, 0)
            ImageDraw.Draw(m).ellipse((0, 0, a.size[0] - 1, a.size[1] - 1), fill=255)
            canvas.paste(a, (int((ax - R) * SS), int((ay - R) * SS)), m)
            done = True
        except Exception:
            done = False
    d = ImageDraw.Draw(canvas)
    if not done:
        fl = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(fl).ellipse(((ax - R) * SS, (ay - R) * SS, (ax + R) * SS, (ay + R) * SS), fill=(255, 255, 255, 62))
        canvas.alpha_composite(fl)
        d = ImageDraw.Draw(canvas)
        ch = (info["name"] or "?")[:1].upper()
        d.text((ax * SS, ay * SS), ch, font=_font(60, "ExtraBold"), fill=(255, 255, 255), anchor="mm")
    canvas.alpha_composite(ring)
    d = ImageDraw.Draw(canvas)
    # VIP-бейдж
    if info.get("vip"):
        bw = 96
        d.rounded_rectangle(((hx + hw - 24 - bw) * SS, (hy + 26) * SS, (hx + hw - 24) * SS, (hy + 66) * SS), 20 * SS, fill=GOLD2)
        d.text(((hx + hw - 24 - bw / 2) * SS, (hy + 46) * SS), "VIP", font=_font(20, "ExtraBold"), fill=(58, 37, 0), anchor="mm")
    # имя и подпись
    name, sub = info["name"], info["sub"]
    d.text(((hx + 28) * SS, (hy + hh - 62) * SS), name, font=_fit(name, "ExtraBold", 46, hw - 56, 24), fill=(255, 255, 255), anchor="ls")
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).text(((hx + 28) * SS, (hy + hh - 28) * SS), sub, font=_fit(sub, "Regular", 18, hw - 56, 12), fill=(255, 255, 255, 205), anchor="ls")
    canvas.alpha_composite(lay)
    d = ImageDraw.Draw(canvas)
    dim = (255, 255, 255, 140)

    def label(x, y, t, size=14):
        l = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(l).text((x * SS, y * SS), t, font=_font(size), fill=dim, anchor="ls")
        canvas.alpha_composite(l)

    # уровень: кольцо
    x, y, w, h = rect(2, 0)
    label(x + 20, y + 34, "Уровень")
    rc, rr_ = (x + 20 + 46, y + 100 + 18), 46
    tr = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(tr).arc(((rc[0] - rr_) * SS, (rc[1] - rr_) * SS, (rc[0] + rr_) * SS, (rc[1] + rr_) * SS), 0, 360, fill=(255, 255, 255, 40), width=int(11 * SS))
    canvas.alpha_composite(tr)
    d = ImageDraw.Draw(canvas)
    pct = max(0.0, min(1.0, info["xp_pct"]))
    if pct > 0.005:
        d.arc(((rc[0] - rr_) * SS, (rc[1] - rr_) * SS, (rc[0] + rr_) * SS, (rc[1] + rr_) * SS), -90, -90 + 360 * pct, fill=ICE, width=int(11 * SS))
    d.ellipse(((rc[0] - 35) * SS, (rc[1] - 35) * SS, (rc[0] + 35) * SS, (rc[1] + 35) * SS), fill=(13, 18, 40))
    d.text((rc[0] * SS, (rc[1] + 1) * SS), str(info["level"]), font=_font(30, "ExtraBold"), fill=(255, 255, 255), anchor="mm")
    d.text(((rc[0] + 58) * SS, (rc[1] - 4) * SS), f"{int(pct * 100)}%", font=_font(22, "Bold"), fill=ICE2, anchor="ls")
    label(rc[0] + 58, rc[1] + 18, info["xp_next"], 13)

    # коины + активность
    x, y, w, h = rect(3, 0)
    label(x + 20, y + 34, "славКоин")
    _gtext(canvas, (x + 20, y + 84), _n(info["coins"]), _fit(_n(info["coins"]), "ExtraBold", 40, w - 36, 22), ICE2, ICE)
    label(x + 20, y + 108, "активность за 14 дней", 12)
    _spark(canvas, x + 14, y + h - 84, w - 28, 70, info.get("activity") or [], ICE)

    # серия
    x, y, w, h = rect(2, 1)
    label(x + 20, y + 34, "Серия")
    d = ImageDraw.Draw(canvas)
    _flame(d, x + 38, y + 84, 20)
    d.text(((x + 68) * SS, (y + 100) * SS), str(info["streak"]), font=_font(40, "ExtraBold"), fill=(255, 255, 255), anchor="ls")
    wk = (info.get("week") or [])[-7:]
    sq, gap = 22, 8
    for i in range(7):
        on = i < len(wk) and wk[i]
        sx = x + 20 + i * (sq + gap)
        sy = y + 128
        if on:
            sq_img = _grad(sq * SS, sq * SS, (ICE, (90, 170, 250), BLUE)).convert("RGBA")
            sq_img.putalpha(_rmask(sq * SS, sq * SS, 7 * SS))
            canvas.alpha_composite(sq_img, (int(sx * SS), int(sy * SS)))
        else:
            l = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
            ImageDraw.Draw(l).rounded_rectangle((sx * SS, sy * SS, (sx + sq) * SS, (sy + sq) * SS), 7 * SS, fill=(255, 255, 255, 34))
            canvas.alpha_composite(l)
    label(x + 20, y + h - 22, "последние 7 дней", 12)

    # славБакс
    x, y, w, h = rect(3, 1)
    label(x + 20, y + 34, "славБакс")
    d = ImageDraw.Draw(canvas)
    d.text(((x + 20) * SS, (y + 84) * SS), _n(info["chips"]), font=_fit(_n(info["chips"]), "ExtraBold", 40, w - 36, 22), fill=(255, 255, 255), anchor="ls")
    label(x + 20, y + 112, f"рекорд {_n(info.get('chips_best') or info['chips'])}", 13)
    label(x + 20, y + h - 22, "казино", 12)

    # нижний ряд
    job, clan, love = info.get("job"), info.get("clan"), info.get("love")
    items = [
        (_ic_job, "Работа", job[0] if job else "Без работы", (f"{job[1]} · {job[2]} смен" if job else "«найти работу»")),
        (_ic_clan, "Клан", clan[0] if clan else "Без клана", (f"{clan[1]} участн." if clan else "«клан создать Имя»")),
        (_ic_love, "Семья", love[1] if love else "Не в паре", (f"{love[0]} · {love[2]} дн." if love else "«предложить встречаться»")),
        (_ic_paw, "Котята · репутация", f"{info['cats']} · {info['rep']}", f"в чате {info['days']} дн."),
    ]
    for i, (ic, lab, val, sb) in enumerate(items):
        x, y, w, h = rect(i, 2)
        badge = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        ImageDraw.Draw(badge).rounded_rectangle(((x + 20) * SS, (y + 20) * SS, (x + 64) * SS, (y + 64) * SS), 14 * SS, fill=(127, 216, 255, 36))
        canvas.alpha_composite(badge)
        ic(ImageDraw.Draw(canvas), x + 42, y + 42, 12, ICE)
        label(x + 20, y + 90, lab, 13)
        d = ImageDraw.Draw(canvas)
        val = _clean(val) or val
        d.text(((x + 20) * SS, (y + 118) * SS), val, font=_fit(val, "Bold", 23, w - 36, 14), fill=(255, 255, 255), anchor="ls")
        sb = sb if sb.startswith("«") else _clean(sb) or sb
        label(x + 20, y + 142, sb, 13)

    out = BytesIO()
    canvas.convert("RGB").resize((W, H), Image.LANCZOS).save(out, "JPEG", quality=90, optimize=True)
    out.seek(0)
    return out
