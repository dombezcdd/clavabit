# -*- coding: utf-8 -*-
"""Реалистичные анимации казино: готовые картинки из assets/casino + сборка кадров в Pillow.
Видео (mp4) делаем, если на сервере есть ffmpeg, иначе GIF."""

import io
import json
import math
import os
import random
import shutil
import subprocess
import tempfile

from config import BASE

ASSETS = os.path.join(BASE, "assets", "casino")
_c = {}


def _img(name):
    from PIL import Image
    if name not in _c:
        _c[name] = Image.open(os.path.join(ASSETS, name)).convert("RGBA")
    return _c[name]


def _font(size, weight="ExtraBold"):
    from PIL import ImageFont
    key = ("f", size, weight)
    if key not in _c:
        try:
            _c[key] = ImageFont.truetype(os.path.join(BASE, "assets", "fonts", f"Inter-{weight}.otf"), size)
        except Exception:
            from services.monopoly_board import _font as dj
            _c[key] = dj(size, True)
    return _c[key]


# ---------------------------------------------------------------- кодирование
def encode(frames, fps, hold_last=1.6, gif_scale=0.62, gif_step=3):
    """frames: список PIL RGB -> (bytes, расширение). mp4 при наличии ffmpeg, иначе GIF."""
    frames = list(frames) + [frames[-1]] * int(hold_last * fps)
    ff = shutil.which("ffmpeg")
    if ff:
        try:
            w, h = frames[0].size
            w2, h2 = w - w % 2, h - h % 2
            with tempfile.TemporaryDirectory() as td:
                out = os.path.join(td, "c.mp4")
                p = subprocess.Popen([ff, "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
                                      "-r", str(fps), "-i", "-", "-vf", f"crop={w2}:{h2}", "-c:v", "libx264", "-preset", "veryfast",
                                      "-crf", "22", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", out],
                                     stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                for fr in frames:
                    p.stdin.write(fr.convert("RGB").tobytes())
                p.stdin.close()
                p.wait(timeout=60)
                if p.returncode == 0 and os.path.getsize(out) > 1000:
                    return open(out, "rb").read(), "mp4"
        except Exception:
            pass
    from PIL import Image
    small = []
    for fr in frames[::gif_step]:
        if gif_scale != 1:
            fr = fr.resize((int(fr.width * gif_scale), int(fr.height * gif_scale)), Image.LANCZOS)
        small.append(fr.convert("RGB").quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG))
    buf = io.BytesIO()
    small[0].save(buf, format="GIF", save_all=True, append_images=small[1:], duration=int(1000 / fps * gif_step), loop=0, optimize=False)
    return buf.getvalue(), "gif"


# ---------------------------------------------------------------- слоты
SYM_FILE = {"🍒": "cherry", "🍋": "lemon", "🔔": "bell", "💎": "diamond", "7️⃣": "seven", "7": "seven"}
SYM_ALL = ["cherry", "lemon", "bell", "diamond", "seven"]
CELL = 61                                  # высота ячейки барабана (px в кадре 640x480)


def _reel_base(w):
    """белая «стеклянная» полоса барабана с тёмными краями"""
    from PIL import Image
    row = Image.new("RGB", (w, 1))
    px = row.load()
    for x in range(w):
        t = x / (w - 1)
        e = min(t, 1 - t) / .14
        v = 201 + 54 * min(1.0, e)
        px[x, 0] = (int(v - 4 * (1 - min(1.0, e))), int(v - 5 * (1 - min(1.0, e))), int(min(255, v + 13 * (1 - min(1.0, e)) * 0 - 0)))
    return row


def _strip(seq, w):
    """склеенная лента барабана: seq — имена символов; лента повторена дважды для зацикливания"""
    from PIL import Image, ImageDraw
    n = len(seq)
    base = _reel_base(w).resize((w, CELL * n * 2))
    d = ImageDraw.Draw(base)
    for k in range(n * 2):
        sym = _img(f"sym_{seq[k % n]}.png")
        s = sym.resize((56, 56), Image.LANCZOS)
        base.paste(s, ((w - 56) // 2, k * CELL + (CELL - 56) // 2), s)
        d.line((6, k * CELL + CELL - 1, w - 7, k * CELL + CELL - 1), fill=(214, 209, 227))
    return base


def _window(strip, n, pos, w, h, blur_px=0):
    """вид барабана: pos — номер символа на центральной линии (дробный); возврат RGB-картинка w x h"""
    from PIL import Image

    def grab(p):
        top = (p * CELL + CELL / 2 - h / 2) % (n * CELL)
        top = int(round(top))
        return strip.crop((0, top, w, top + h))
    if blur_px < 4:
        return grab(pos)
    k = min(7, 2 + int(blur_px // 7))
    acc = None
    for i in range(k):
        off = (i / (k - 1) - .5) * blur_px / CELL
        fr = grab(pos + off)
        acc = fr if acc is None else Image.blend(acc, fr, 1 / (i + 1))
    return acc


def _led(canvas, rect, text, color, size=30):
    """цифры табло со свечением; считаем только небольшую область и кэшируем готовый слой"""
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    x, y, w, h = rect
    pad = 14
    box = (int(x) - pad, int(y) - pad, int(x + w) + pad, int(y + h) + pad)
    key = ("led", box, text, color, size)
    layer = _c.get(key)
    if layer is None:
        lay = Image.new("RGB", (box[2] - box[0], box[3] - box[1]), (0, 0, 0))
        ImageDraw.Draw(lay).text((lay.width / 2, lay.height / 2 + 1), text, font=_font(size), fill=color, anchor="mm")
        glow = Image.eval(lay.filter(ImageFilter.GaussianBlur(5)), lambda v: min(255, int(v * 1.4)))
        layer = ImageChops.screen(glow, lay)
        if len(_c) > 400:
            for k in [k for k in _c if isinstance(k, tuple) and k[0] == "led"][:100]:
                _c.pop(k, None)
        _c[key] = layer
    canvas = canvas.convert("RGB")
    region = canvas.crop(box)
    canvas.paste(ImageChops.screen(region, layer), box[:2])
    return canvas


def _n(v):
    try:
        return f"{int(v):,}".replace(",", " ")
    except (TypeError, ValueError):
        return str(v)


def slots_video(reels, mult, bet, chips=None, fps=25):
    """-> (bytes, 'mp4'|'gif')"""
    from PIL import Image, ImageChops
    lay = json.load(open(os.path.join(ASSETS, "slots_layout.json")))
    k = lay["k"]
    rr = [tuple(int(round(v * k)) for v in r) for r in lay["reels"]]
    leds = [[v * k for v in r] for r in lay["leds"]]
    glass = _img("slots_glass.png")
    bgs = {"a": _img("slots_bg_a.png"), "b": _img("slots_bg_b.png"), "off": _img("slots_bg_off.png")}
    rng = random.Random(sum(map(ord, "".join(reels))) * 31 + bet)
    final = [SYM_FILE.get(r, "seven") for r in reels]
    L = 18
    seqs, strips = [], []
    for i in range(3):
        seq = [rng.choice(SYM_ALL) for _ in range(L)]
        for j in range(1, L):               # без двух одинаковых подряд, чтобы ленты не «слипались»
            while seq[j] == seq[j - 1]:
                seq[j] = rng.choice(SYM_ALL)
        seq[0] = final[i]
        while seq[1] == seq[0] or seq[L - 1] == seq[0]:
            seq[1] = rng.choice(SYM_ALL)
            seq[L - 1] = rng.choice(SYM_ALL)
        seqs.append(seq)
        strips.append(_strip(seq, rr[i][2]))
    V, D = 15.0, 0.55                       # скорость (символов/с) и длительность торможения
    T = [1.15, 1.6, 2.05]
    Pf = []
    for i in range(3):
        dist = V * D / 2 + V * (T[i] - D)
        Pf.append(L * math.ceil(dist / L))

    def pos(i, t):
        t_s = T[i] - D
        if t >= T[i]:
            u2 = min(1.0, (t - T[i]) / .22)
            return Pf[i] + 0.07 * math.sin(math.pi * u2) * (1 - u2)
        if t >= t_s:
            u = (t - t_s) / D
            return Pf[i] - (V * D / 2) * (1 - u) ** 2
        return Pf[i] - V * D / 2 - V * (t_s - t)

    def speed(i, t):
        t_s = T[i] - D
        if t >= T[i]:
            return 0
        if t >= t_s:
            return V * (1 - (t - t_s) / D)
        return V

    net = bet * mult - bet if mult else 0
    win = mult and mult > 1
    jackpot = mult and mult >= 50
    t_spin = T[-1] + .3
    t_end = t_spin + (2.6 if win else 1.4)
    nfr = int(t_end * fps)
    coins = []
    if win:
        for j in range(44 if jackpot else 22):
            coins.append((rng.uniform(.18, .82), rng.uniform(t_spin - .1, t_spin + 1.2), rng.uniform(.6, 1.0), rng.uniform(-3, 3), rng.uniform(0, 360)))
    coin = _img("coin.png")
    frames = []
    for f in range(nfr):
        t = f / fps
        if win and t > t_spin:
            bg = bgs["a" if int((t - t_spin) * 6) % 2 == 0 else "b"]
        elif not win and t > t_spin:
            bg = bgs["off"]
        else:
            bg = bgs["a" if int(t * 4) % 2 == 0 else "b"]
        fr = bg.convert("RGB")
        for i in range(3):
            x, y, w, h = rr[i]
            v = speed(i, t)
            win_img = _window(strips[i], L, pos(i, t), w, h, blur_px=v * CELL / fps * 1.0 if v > 0 else 0)
            fr.paste(win_img.convert("RGB"), (x, y))
        fr = fr.convert("RGBA")
        fr.alpha_composite(glass)
        fr = fr.convert("RGB")
        if win and t > t_spin:                               # золотое сияние над линией выигрыша
            a = (0.55 + 0.45 * math.sin((t - t_spin) * 14)) * min(1.0, (t - t_spin) * 4)
            if "flare" not in _c:
                from PIL import ImageDraw, ImageFilter
                m0 = Image.new("L", fr.size, 0)
                cyl = rr[0][1] + rr[0][3] // 2
                ImageDraw.Draw(m0).ellipse((rr[0][0] - 10, cyl - 34, rr[2][0] + rr[2][2] + 10, cyl + 34), fill=150)
                _c["flare"] = (m0.filter(ImageFilter.GaussianBlur(26)), cyl)
            m0, cyl = _c["flare"]
            band = (0, cyl - 90, fr.width, cyl + 90)
            mm = m0.crop(band).point(lambda v, a=a: int(v * a))
            reg = fr.crop(band)
            glow = Image.composite(Image.new("RGB", reg.size, (255, 200, 90)), Image.new("RGB", reg.size, (0, 0, 0)), mm)
            fr.paste(ImageChops.screen(reg, glow), band[:2])
        # табло
        shown_win = 0
        if win and t > t_spin:
            shown_win = int(net * min(1.0, (t - t_spin) / 1.2))
        elif win:
            shown_win = 0
        fr = _led(fr, leds[0], _n(bet), (255, 80, 80))
        wtxt = ("+" + _n(shown_win)) if (win and t > t_spin) else "0"
        fr = _led(fr, leds[1], wtxt, (125, 255, 176) if win else (255, 110, 110))
        fr = _led(fr, leds[2], _n(chips) if chips is not None else "—", (255, 217, 107))
        # монеты
        if coins:
            fr = fr.convert("RGBA")
            for cx, t0, sz, vx, rot in coins:
                dt = t - t0
                if dt < 0:
                    continue
                px = cx * fr.width + vx * dt * 20
                py = -20 + 300 * dt * dt * 1.4 + 120 * dt * (1 - sz)
                if py > fr.height + 20:
                    continue
                cs = coin.resize((int(coin.width * sz * 0.7) + 2, int(coin.height * sz * 0.7) + 2)).rotate(rot + dt * 380, expand=True)
                fr.alpha_composite(cs, (int(px - cs.width / 2), int(py - cs.height / 2))) if 0 <= px < fr.width and 0 <= py < fr.height else None
            fr = fr.convert("RGB")
        frames.append(fr)
    return encode(frames, fps, hold_last=1.8 if win else 1.2)


# ---------------------------------------------------------------- рулетка
def _ball_sprite():
    from PIL import Image, ImageDraw
    if "ball" in _c:
        return _c["ball"]
    S = 96
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(S // 2, 0, -1):
        t = 1 - i / (S / 2)
        c = int(150 + 105 * t)
        d.ellipse((S / 2 - i + 14 * t, S / 2 - i + 14 * t * 0.9 - 4, S / 2 + i - 6 * (1 - t), S / 2 + i - 6 * (1 - t)), fill=(c, c, min(255, c + 6), 255)) if False else None
    for i in range(S // 2 - 2, 0, -2):
        t = 1 - i / (S / 2 - 2)
        c = int(140 + 115 * t)
        ox, oy = -10 * t, -12 * t
        d.ellipse((S / 2 - i + ox * -0.2 - 4 * t, S / 2 - i + oy * -0.2 - 5 * t, S / 2 + i + ox * -0.2 - 4 * t, S / 2 + i + oy * -0.2 - 5 * t), fill=(c, c, min(255, c + 8), 255))
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).ellipse((2, 2, S - 3, S - 3), fill=255)
    im.putalpha(m)
    d.ellipse((S * .3, S * .2, S * .45, S * .32), fill=(255, 255, 255, 255))
    out = im.resize((15, 15), Image.LANCZOS)
    _c["ball"] = out
    return out


def _shadow_sprite(alpha):
    from PIL import Image, ImageDraw, ImageFilter
    key = ("sh", alpha)
    if key not in _c:
        im = Image.new("RGBA", (28, 24), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((8, 8, 20, 16), fill=(0, 0, 0, alpha))
        _c[key] = im.filter(ImageFilter.GaussianBlur(2))
    return _c[key]


def _plaque(size, num, color, title, bet, mult, alpha):
    """табло справа: выпавшее число и результат; alpha 0..1"""
    from PIL import Image, ImageDraw
    w, h = size
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle((0, 0, w - 1, h - 1), 20, fill=(4, 28, 18, 205), outline=(217, 180, 90, 255), width=2)
    d.text((w / 2, 24), "ВЫПАЛО", font=_font(12, "Bold"), fill=(240, 207, 123, 255), anchor="mm")
    cx, cy, r = w / 2, 82, 40
    col = (15, 138, 60) if color == "зелёное" else ((196, 21, 42) if color == "красное" else (20, 20, 22))
    d.ellipse((cx - r - 4, cy - r - 4, cx + r + 4, cy + r + 4), fill=(217, 180, 90, 255))
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (255,))
    d.ellipse((cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6), outline=(255, 255, 255, 60), width=2)
    d.text((cx, cy + 1), str(num), font=_font(40 if len(str(num)) < 2 else 36), fill=(255, 255, 255, 255), anchor="mm")
    d.text((w / 2, 146), color.upper(), font=_font(13, "Bold"), fill=(255, 255, 255, 235), anchor="mm")
    t = (title or "").strip()
    d.text((w / 2, 178), t[:18], font=_font(12, "Regular"), fill=(255, 255, 255, 160), anchor="mm")
    d.text((w / 2, 196), f"ставка {bet}", font=_font(12, "Regular"), fill=(255, 255, 255, 160), anchor="mm")
    if mult == 0:
        res, rc = f"−{bet}", (255, 120, 120, 255)
    elif mult == 1:
        res, rc = "возврат", (255, 255, 255, 255)
    else:
        res, rc = f"+{bet * mult - bet}", (125, 255, 176, 255)
    d.text((w / 2, 224), res, font=_font(28), fill=rc, anchor="mm")
    if alpha < 1:
        lay.putalpha(lay.getchannel("A").point(lambda v: int(v * alpha)))
    return lay


def roulette_video(num, color, title, mult, bet, fps=25):
    from PIL import Image, ImageDraw, ImageFilter
    order = json.load(open(os.path.join(ASSETS, "rou_order.json")))
    N = len(order)
    step = 360 / N
    target = order.index(str(num))
    pa = target * step
    bg, bowl, rotor, gloss = _img("rou_bg.png"), _img("rou_bowl.png"), _img("rou_rotor.png"), _img("rou_gloss.png")
    ox, oy = 24, 20
    cx, cy = ox + 220, oy + 220
    ball = _ball_sprite()
    r_track, r_pocket = 172, 133
    T_drop, t_end = 3.4, 6.2
    S = 8 * 360
    rng = random.Random(int(bet) * 7 + target)
    ph0 = rng.uniform(0, 360)

    def theta(t):
        return ph0 + 70 * 3.2 * (1 - math.exp(-t / 3.2)) + 6 * t

    def ball_state(t):
        u = min(1.0, t / T_drop)
        d_ang = S * (1 - u) ** 2
        r = r_track
        if u > .6:
            x = (u - .6) / .4
            r = r_track - (r_track - r_pocket) * min(1.0, x ** 1.7)
        if u > .86:
            w = (u - .86) / .14
            d_ang += 6 * math.sin(w * 3 * math.pi) * (1 - w)
            r += 5 * abs(math.sin(w * 3 * math.pi)) * (1 - w)
        return theta(t) + pa + d_ang, r

    def xy(phi, r):
        a = math.radians(phi)
        return cx + r * math.sin(a), cy - r * math.cos(a)

    frames = []
    n_fr = int(t_end * fps)
    for f in range(n_fr):
        t = f / fps
        fr = bg.copy()
        fr.alpha_composite(bowl, (ox, oy))
        fr.alpha_composite(rotor.rotate(-theta(t), resample=Image.BILINEAR), (ox, oy))
        fr.alpha_composite(gloss, (ox, oy))
        phi, r = ball_state(t)
        tt = t if t < T_drop else T_drop
        phi_prev, r_prev = ball_state(max(0.0, t - 1 / fps))
        if t >= T_drop:
            phi_prev = phi
        dphi = abs(((phi - phi_prev + 180) % 360) - 180) if t < T_drop else 0
        # дорожка размытия: несколько положений шарика за кадр
        dphi_true = abs(phi - phi_prev) if t < T_drop else 0
        k = max(1, min(40, int(dphi_true / 2.5)))
        for j in range(k):
            fpos = j / k
            ph = phi_prev + (phi - phi_prev) * (fpos + 1 / k)
            rr = r_prev + (r - r_prev) * (fpos + 1 / k)
            bx, by = xy(ph, rr)
            shs = _shadow_sprite(110 if k == 1 else 55)
            fr.alpha_composite(shs, (int(bx - shs.width / 2 + 3), int(by - shs.height / 2 + 6)))
            sp = ball if k == 1 else Image.eval(ball, lambda v: v)
            if k > 1:
                sp = ball.copy()
                sp.putalpha(ball.getchannel("A").point(lambda v: int(v * (0.35 + 0.65 * (j + 1) / k))))
            fr.alpha_composite(sp, (int(bx - sp.width / 2), int(by - sp.height / 2)))
        fr = fr.convert("RGB")
        if t > T_drop + .25:
            a = min(1.0, (t - T_drop - .25) / .35)
            pl = _plaque((152, 240), num, color, title, bet, mult, a)
            rgba = fr.convert("RGBA")
            rgba.alpha_composite(pl, (476, 52))
            if mult and mult > 1:                              # золотое кольцо вокруг выигравшего кармана
                bx, by = xy(theta(t) + pa, r_pocket)
                ring = Image.new("RGBA", fr.size, (0, 0, 0, 0))
                pulse = 0.5 + 0.5 * math.sin((t - T_drop) * 10)
                ImageDraw.Draw(ring).ellipse((bx - 17, by - 17, bx + 17, by + 17), outline=(255, 214, 90, int(120 + 135 * pulse)), width=3)
                rgba.alpha_composite(ring)
            fr = rgba.convert("RGB")
        frames.append(fr)
    return encode(frames, fps, hold_last=1.5)


# ---------------------------------------------------------------- блэкджек
def _hand_value(cards):
    tot, aces = 0, 0
    for r, _ in cards:
        if r == "A":
            aces, tot = aces + 1, tot + 11
        elif r in ("K", "Q", "J", "10"):
            tot += 10
        else:
            tot += int(r)
    while tot > 21 and aces:
        tot, aces = tot - 10, aces - 1
    return tot


def _clean_name(s, n=14):
    return "".join(ch for ch in (s or "") if ord(ch) < 0x2E80 and ch.isprintable())[:n].strip() or "Игрок"


def _chip_stacks(bet):
    out, left = [], int(bet)
    for v in (1000, 500, 100, 50, 25, 10):
        c, left = divmod(left, v)
        if c:
            out.append((v, min(c, 7)))
    if not out:
        out = [(10, 1)]
    return out


def bj_table(player, dealer, hide, bet, status=None, col=(255, 255, 255), name=""):
    """Стол блэкджека: сукно, карты с тенями, стопки фишек. -> BytesIO (jpeg)"""
    from PIL import Image, ImageDraw, ImageFilter
    fr = _img("bj_bg.png").convert("RGBA")
    W, H = fr.size

    def pill(x, y, text, color=(255, 255, 255)):
        d = ImageDraw.Draw(fr)
        f = _font(15, "Bold")
        tw = d.textlength(text, font=f)
        lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).rounded_rectangle((x, y, x + tw + 24, y + 28), 14, fill=(0, 0, 0, 120), outline=(217, 180, 90, 200), width=1)
        fr.alpha_composite(lay)
        ImageDraw.Draw(fr).text((x + 12, y + 14), text, font=f, fill=color + (255,), anchor="lm")

    def hand(cards, y, hidden_second=False):
        n = len(cards)
        cw, ch = 90, 128
        step = min(46, (370 - cw) / max(1, n - 1)) if n > 1 else 0
        total = cw + step * (n - 1)
        x0 = 130 + (370 - total) / 2
        for i, c in enumerate(cards):
            sprite = _img("card_back.png" if (hidden_second and i == 1) else f"card_{c[0]}{c[1]}.png")
            ang = ((i * 37 + y) % 7 - 3) * 0.7
            sh = Image.new("RGBA", fr.size, (0, 0, 0, 0))
            x = int(x0 + i * step)
            ImageDraw.Draw(sh).rounded_rectangle((x + 3, y + 7, x + cw + 3, y + ch + 7), 10, fill=(0, 0, 0, 150))
            fr.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
            sp = sprite.rotate(ang, resample=Image.BICUBIC, expand=True)
            fr.alpha_composite(sp, (x - (sp.width - cw) // 2, y - (sp.height - ch) // 2))

    dv = _hand_value(dealer)
    pv = _hand_value(player)
    pill(22, 16, "КРУПЬЕ" + ("" if hide else f" · {dv}"), (255, 120, 120) if (not hide and dv > 21) else (255, 255, 255))
    hand(dealer, 38, hidden_second=hide)
    pill(22, 238, f"{_clean_name(name)} · {pv}", (255, 120, 120) if pv > 21 else ((125, 255, 176) if pv == 21 else (255, 255, 255)))
    hand(player, 262)
    # фишки
    d = ImageDraw.Draw(fr)
    d.text((612, 262), "СТАВКА", font=_font(12, "Bold"), fill=(240, 207, 123, 255), anchor="rs")
    d.text((612, 290), str(bet), font=_font(26), fill=(255, 255, 255, 255), anchor="rs")
    for si, (v, cnt) in enumerate(_chip_stacks(bet)[:3]):
        chip = _img(f"chip_{v}.png")
        sx = 612 - 51 - si * 52
        for k in range(cnt):
            fr.alpha_composite(chip, (sx, 318 - k * 5))
    if status:
        band = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        ImageDraw.Draw(band).rectangle((0, 190, W, 238), fill=(0, 0, 0, 120))
        fr.alpha_composite(band.filter(ImageFilter.GaussianBlur(6)))
        glow = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).text((W / 2, 214), status, font=_font(27), fill=tuple(col) + (255,), anchor="mm")
        fr.alpha_composite(glow.filter(ImageFilter.GaussianBlur(7)))
        ImageDraw.Draw(fr).text((W / 2, 214), status, font=_font(27), fill=tuple(col) + (255,), anchor="mm")
    out = io.BytesIO()
    fr.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    out.seek(0)
    out.name = "bj.jpg"
    return out
