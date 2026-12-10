# -*- coding: utf-8 -*-
"""Реалистичные анимации казино: готовые картинки из assets/casino + сборка кадров в Pillow.
Видео (mp4) делаем, если на сервере есть ffmpeg, иначе GIF."""

import io
import json
import logging
import math
import os
import random
import shutil
import subprocess
import tempfile
import time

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


# ---------------------------------------------------------------- очередь рендера
class Busy(Exception):
    """очередь рендера переполнена: анимацию пропускаем, шлём текст"""


_POOL = None
_WAIT = 0
MAX_QUEUE = 3


def _low_prio():
    try:                                   # на Linux nice действует на один поток: бот и его ответы не страдают
        os.setpriority(os.PRIO_PROCESS, 0, 10)
    except Exception:
        pass


async def run(fn, *args, timeout=12):
    """Тяжёлый рендер: по одному за раз, с пониженным приоритетом.
    Busy: уже ждут MAX_QUEUE игр или рендер не уложился в timeout секунд (тогда шлём текст без анимации)."""
    global _POOL, _WAIT
    import asyncio
    import concurrent.futures
    if _POOL is None:
        _POOL = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="casino-render", initializer=_low_prio)
    if _WAIT >= MAX_QUEUE:
        raise Busy()
    _WAIT += 1
    t0 = time.time()
    name = getattr(fn, "__name__", "?")
    fut = asyncio.get_running_loop().run_in_executor(_POOL, lambda: fn(*args))

    def _done(f):
        global _WAIT
        _WAIT -= 1
        try:                                # в логах хоста видно, сколько реально занимает рендер
            res = f.result()
            logging.getLogger("bot").info("casino render %s: %.1f с, %s, %d КБ", name, time.time() - t0, res[1], len(res[0]) // 1024)
        except BaseException:
            pass

    fut.add_done_callback(_done)
    try:
        return await asyncio.wait_for(asyncio.shield(fut), timeout)
    except asyncio.TimeoutError:
        logging.getLogger("bot").warning("casino render %s: дольше %s с, шлём без анимации", name, timeout)
        raise Busy()


def _ffmpeg():
    """системный ffmpeg, а если нет, встроенный из imageio-ffmpeg (pip)"""
    if "ffmpeg" not in _c:
        path = shutil.which("ffmpeg")
        if not path:
            try:
                import imageio_ffmpeg
                path = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                path = None
        _c["ffmpeg"] = path
        logging.getLogger("bot").info("casino: ffmpeg = %s", path or "нет (будут GIF)")
    return _c["ffmpeg"]


# ---------------------------------------------------------------- кодирование
def encode(frames, fps, hold_last=1.6, gif_scale=0.7, gif_step=2):
    """frames: список PIL RGB -> (bytes, расширение). mp4 при наличии ffmpeg, иначе GIF."""
    frames = list(frames) + [frames[-1]] * int(hold_last * fps)
    ff = _ffmpeg()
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
            fr = fr.resize((int(fr.width * gif_scale), int(fr.height * gif_scale)), Image.BILINEAR)
        small.append(fr.convert("RGB"))
    # одна палитра на весь ролик, без дизеринга: в ~10 раз быстрее и без «шума» на картинке
    pick = small[::max(1, len(small) // 8)][:8]
    w, h = small[0].size
    mosaic = Image.new("RGB", (w * len(pick), h))
    for i, p in enumerate(pick):
        mosaic.paste(p, (i * w, 0))
    pal = mosaic.quantize(colors=250, method=Image.Quantize.MEDIANCUT)
    small = [p.quantize(palette=pal, dither=Image.Dither.NONE) for p in small]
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
    ok = lambda ch: ord(ch) < 0x2190 and ch.isprintable() and not (0x2000 <= ord(ch) <= 0x200F)
    return "".join(ch for ch in (s or "") if ok(ch))[:n].strip() or "Игрок"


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


# ---------------------------------------------------------------- общие мелочи
def _gtext(canvas, xy, text, font, c1, c2, anchor="ls"):
    """текст с вертикальным градиентом на RGBA-холсте"""
    from PIL import Image, ImageDraw, ImageOps
    m = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(m).text(xy, text, font=font, fill=255, anchor=anchor)
    bb = m.getbbox()
    if not bb:
        return
    g = Image.linear_gradient("L").resize((bb[2] - bb[0], bb[3] - bb[1]))
    col = ImageOps.colorize(g, c1, c2).convert("RGBA")
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    lay.paste(col, (bb[0], bb[1]))
    lay.putalpha(m)
    canvas.alpha_composite(lay)


def _glow_text(canvas, xy, text, font, color, anchor="mm", blur=7, boost=1.0):
    from PIL import Image, ImageDraw, ImageFilter
    lay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).text(xy, text, font=font, fill=tuple(color) + (255,), anchor=anchor)
    g = lay.filter(ImageFilter.GaussianBlur(blur))
    if boost != 1.0:
        g.putalpha(g.getchannel("A").point(lambda v: min(255, int(v * boost))))
    canvas.alpha_composite(g)
    canvas.alpha_composite(lay)


def _shadow(canvas, box, alpha=120, blur=8, offset=(0, 0)):
    from PIL import Image, ImageDraw, ImageFilter
    pad = blur * 3
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lay).ellipse((pad, pad, w - pad, h - pad), fill=(0, 0, 0, alpha))
    canvas.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur)), (x0 - pad + offset[0], y0 - pad + offset[1]))


# ---------------------------------------------------------------- монетка
def coin_video(side, bet_side, mult, bet, fps=25):
    """side — выпавшая сторона ('орёл'|'решка')"""
    from PIL import Image, ImageChops, ImageDraw
    bg = _img("coin_bg.png")
    heads, tails, edge = _img("coin_heads.png"), _img("coin_tails.png"), _img("coin_edge.png")
    D = 150
    sprites = {k: v.resize((D, D), Image.LANCZOS) for k, v in (("h", heads), ("t", tails), ("e", edge))}
    W, H = bg.size
    cx, ground, apex = W // 2, 300, 128
    n_turn = 6 * math.pi
    a_total = n_turn if side == "орёл" else n_turn + math.pi
    T_air, T_b, t_end = 1.6, .55, 4.6
    frames = []
    for f in range(int(t_end * fps)):
        t = f / fps
        fr = bg.copy()
        if t < T_air:
            u = t / T_air
            y = ground - (ground - apex) * 4 * u * (1 - u)
            ang = a_total * (1 - (1 - u) ** 2)
            hgt = 4 * u * (1 - u)
            squash = 1.0
        else:
            tb = t - T_air
            y = ground - (abs(math.sin(tb * 11)) * 26 * math.exp(-tb * 5.5) if tb < T_b else 0)
            ang = a_total
            hgt = max(0.0, (ground - y) / (ground - apex))
            squash = 1.0
        _shadow(fr, (cx - D * (0.5 - 0.12 * hgt), ground + 58, cx + D * (0.5 - 0.12 * hgt), ground + 58 + 26 * (1 - 0.4 * hgt)),
                alpha=int(140 * (1 - 0.55 * hgt)), blur=7)
        c = math.cos(ang)
        sn = abs(math.sin(ang))
        scale = 1 + 0.22 * hgt
        wD = max(8, int(D * scale * abs(c)))
        hD = int(D * scale)
        face = sprites["h" if c >= 0 else "t"]
        face = face.resize((wD, hD), Image.BILINEAR)
        shade = int(150 + 105 * abs(c))
        face = ImageChops.multiply(face.convert("RGBA"), Image.new("RGBA", face.size, (shade, shade, shade, 255)))
        th = int(14 * sn * scale)
        ed = sprites["e"].resize((wD + th, hD), Image.BILINEAR)
        fr.alpha_composite(ed, (int(cx - ed.width / 2), int(y - hD / 2)))
        fr.alpha_composite(face, (int(cx - wD / 2), int(y - hD / 2)))
        d = ImageDraw.Draw(fr)
        d.text((22, 20), f"МОНЕТКА · ставка на {bet_side}", font=_font(16, "Bold"), fill=(240, 207, 123, 255))
        if t > T_air + .25:
            a = min(1.0, (t - T_air - .25) / .35)
            lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
            ld = ImageDraw.Draw(lay)
            ld.rounded_rectangle((170, 392, 470, 452), 26, fill=(4, 28, 18, int(210 * a)), outline=(217, 180, 90, int(255 * a)), width=2)
            res = f"+{bet * mult - bet}" if mult else f"−{bet}"
            col = (125, 255, 176) if mult else (255, 120, 120)
            ld.text((cx, 414), f"ВЫПАЛ {side.upper()}", font=_font(15, "Bold"), fill=(255, 255, 255, int(235 * a)), anchor="mm")
            ld.text((cx, 438), res, font=_font(26), fill=col + (int(255 * a),), anchor="mm")
            fr.alpha_composite(lay)
        frames.append(fr.convert("RGB"))
    return encode(frames, fps, hold_last=1.5)


# ---------------------------------------------------------------- краш
def crash_video(crash, players, k=0.085, fps=25):
    """players: [(имя, множитель забора или None)]"""
    from PIL import Image, ImageDraw, ImageFilter
    bg = _img("crash_bg.png")
    W, H = bg.size
    left, right, top_y, bot = 56, W - 24, 72, 360
    Tc = max(0.3, math.log(max(crash, 1.0001)) / k)
    top = max(2.0, crash * 1.15)
    rocket = _img("rocket.png").resize((38, 53), Image.LANCZOS)
    T_fly = min(5.0, max(2.0, 1.4 + math.log(max(crash, 1.01)) * 1.5))
    T_boom, T_end = 1.0, T_fly + 1.0 + 1.8

    def pt(tau):
        m = math.exp(k * tau)
        return (left + (right - left) * 0.9 * min(1.0, tau / Tc), bot - (bot - top_y) * min(1.0, (m - 1) / (top - 1)))

    # подписи оси
    base = bg.copy()
    d0 = ImageDraw.Draw(base)
    for g in range(5):
        gv = 1 + (top - 1) * g / 4
        gy = bot - (bot - top_y) * g / 4
        d0.text((left - 8, gy), f"{gv:.1f}x", font=_font(11, "Bold"), fill=(255, 255, 255, 150), anchor="rm")
    rng = random.Random(int(crash * 100))
    frames = []
    for f in range(int(T_end * fps)):
        t = f / fps
        fr = base.copy()
        flying = t < T_fly
        p = min(1.0, t / T_fly) ** 1.0
        p = 1 - (1 - p) ** 1.25 if flying else 1.0
        tau = Tc * p
        pts = [pt(Tc * i / 40) for i in range(41) if Tc * i / 40 <= tau + 1e-6] or [pt(0)]
        px, py = pt(tau)
        pts.append((px, py))
        crashed = not flying
        lc = (255, 90, 90) if crashed else (90, 240, 150)
        lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        ld = ImageDraw.Draw(lay)
        if len(pts) >= 2:
            ld.polygon(pts + [(pts[-1][0], bot), (pts[0][0], bot)], fill=lc + (45,))
            ld.line(pts, fill=lc + (90,), width=11, joint="curve")
            ld.line(pts, fill=lc + (255,), width=4, joint="curve")
        fr.alpha_composite(lay)
        m = math.exp(k * tau)
        if flying:
            if len(pts) >= 3:
                dx, dy = pts[-1][0] - pts[-3][0], pts[-1][1] - pts[-3][1]
            else:
                dx, dy = 1, -1
            ang = math.degrees(math.atan2(dx, -dy))                # от вертикали, по часовой
            fl = Image.new("RGBA", (60, 80), (0, 0, 0, 0))
            fd = ImageDraw.Draw(fl)
            L = 26 + rng.randint(0, 12)
            fd.polygon([(24, 6), (36, 6), (30, 6 + L)], fill=(255, 140, 30, 230))
            fd.polygon([(27, 6), (33, 6), (30, 6 + L * .6)], fill=(255, 235, 140, 255))
            fl = fl.filter(ImageFilter.GaussianBlur(1.2))
            ship = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
            ship.alpha_composite(fl, (40, 70 + 18))
            ship.alpha_composite(rocket, (70 - 19, 70 - 26))
            ship = ship.rotate(-ang, resample=Image.BICUBIC)
            fr.alpha_composite(ship, (int(px - 70), int(py - 70)))
            _glow_text(fr, (W // 2, 58), f"x{m:.2f}", _font(60), (255, 255, 255), blur=8)
        else:
            tb = t - T_fly
            if tb < T_boom:
                u = tb / T_boom
                r = 10 + 62 * (1 - (1 - u) ** 2.2)
                al = int(255 * (1 - u) ** 0.9)
                ex = Image.new("RGBA", fr.size, (0, 0, 0, 0))
                ed = ImageDraw.Draw(ex)
                ed.ellipse((px - r, py - r, px + r, py + r), fill=(255, 100, 20, int(al * .6)))
                ed.ellipse((px - r * .7, py - r * .7, px + r * .7, py + r * .7), fill=(255, 175, 50, int(al * .9)))
                ed.ellipse((px - r * .4, py - r * .4, px + r * .4, py + r * .4), fill=(255, 245, 190, al))
                rr2 = r * 1.5
                ed.ellipse((px - rr2, py - rr2, px + rr2, py + rr2), outline=(255, 210, 120, int(al * .7)), width=3)
                prng = random.Random(7)
                for _ in range(34):
                    a = prng.uniform(0, 2 * math.pi)
                    sp = prng.uniform(.7, 1.9)
                    r1 = r * sp * (0.9 + 0.5 * u) + 4
                    r0 = r1 * 0.72
                    ed.line((px + r0 * math.cos(a), py + r0 * math.sin(a), px + r1 * math.cos(a), py + r1 * math.sin(a)),
                            fill=(255, 215, 110, al), width=3)
                x0, y0 = int(max(0, px - 150)), int(max(0, py - 150))
                x1, y1 = int(min(fr.width, px + 150)), int(min(fr.height, py + 150))
                crop = ex.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(1.6))
                fr.alpha_composite(crop, (x0, y0))
            _glow_text(fr, (W // 2, 58), f"КРАШ x{crash:.2f}", _font(52), (255, 90, 90), blur=8)
        d = ImageDraw.Draw(fr)
        if crashed and players:
            x = 36
            for n, c in players[:4]:
                label = f"{_clean_name(n, 8)} x{c:.2f}" if c else f"{_clean_name(n, 8)} взрыв"
                col = (125, 255, 176) if c else (255, 120, 120)
                tw = d.textlength(label, font=_font(13, "Bold"))
                lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
                ImageDraw.Draw(lay).rounded_rectangle((x, 372, x + tw + 22, 396), 12, fill=(0, 0, 0, 130), outline=col + (200,), width=1)
                fr.alpha_composite(lay)
                d.text((x + 11, 384), label, font=_font(13, "Bold"), fill=col + (255,), anchor="lm")
                x += tw + 32
        frames.append(fr.convert("RGB"))
    return encode(frames, fps, hold_last=1.2)


# ---------------------------------------------------------------- лобби и топ
_TITLES = ((0, "Новичок"), (1500, "Игрок"), (3000, "Азартный"), (7000, "Высокий роллер"), (15000, "Король казино"))


def lobby_image(name, chips, best):
    """баннер-меню казино. -> BytesIO (jpeg)"""
    from PIL import Image, ImageDraw
    fr = _img("lobby_bg.png").convert("RGBA")
    W, H = fr.size
    # веер карт и фишки слева
    for i, (cname, ang, dx, dy) in enumerate((("A" + "s", 16, 0, 12), ("K" + "h", 4, 34, 0), ("Q" + "d", -9, 68, 8))):
        sp = _img(f"card_{cname}.png").rotate(ang, resample=Image.BICUBIC, expand=True)
        _shadow(fr, (46 + dx, 188 + dy + 100, 46 + dx + 90, 188 + dy + 130), alpha=130, blur=6)
        fr.alpha_composite(sp, (34 + dx, 186 + dy))
    for si, (v, cnt) in enumerate(((100, 4), (500, 3), (25, 2))):
        chip = _img(f"chip_{v}.png")
        for kx in range(cnt):
            fr.alpha_composite(chip, (34 + si * 54, 312 - kx * 5))
    # панель игрока
    px0, py0, px1, py1 = 292, 196, W - 24, H - 20
    pl = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    ImageDraw.Draw(pl).rounded_rectangle((px0, py0, px1, py1), 22, fill=(18, 10, 34, 205), outline=(217, 180, 90, 230), width=2)
    fr.alpha_composite(pl)
    d = ImageDraw.Draw(fr)
    nm = _clean_name(name, 18)
    d.text((px0 + 22, py0 + 36), nm, font=_font(25, "Bold"), fill=(255, 255, 255, 255), anchor="ls")
    _gtext(fr, (px0 + 22, py0 + 92), f"{_n(chips)}", _font(44), (255, 240, 170), (240, 170, 40))
    wv = d.textlength(f"{_n(chips)}", font=_font(44))
    d.text((px0 + 30 + wv, py0 + 92), "славБакс", font=_font(16, "Bold"), fill=(240, 207, 123, 255), anchor="ls")
    cur = _TITLES[0][1]
    nxt = None
    for need, tname in _TITLES:
        if (best or 0) >= need:
            cur = tname
        elif nxt is None:
            nxt = (need, tname)
    d.text((px0 + 22, py0 + 124), f"Статус: {cur}", font=_font(15, "Bold"), fill=(200, 180, 250, 255), anchor="ls")
    bw = px1 - px0 - 44
    d.rounded_rectangle((px0 + 22, py0 + 136, px0 + 22 + bw, py0 + 148), 6, fill=(255, 255, 255, 40))
    if nxt:
        lo = max(n for n, t in _TITLES if t == cur)
        frac = max(0.02, min(1.0, ((best or 0) - lo) / (nxt[0] - lo)))
        d.rounded_rectangle((px0 + 22, py0 + 136, px0 + 22 + bw * frac, py0 + 148), 6, fill=(255, 190, 60, 255))
        d.text((px0 + 22, py0 + 168), f"до «{nxt[1]}»: рекорд {_n(best)} из {_n(nxt[0])}", font=_font(12), fill=(255, 255, 255, 150), anchor="ls")
    else:
        d.rounded_rectangle((px0 + 22, py0 + 136, px0 + 22 + bw, py0 + 148), 6, fill=(255, 190, 60, 255))
        d.text((px0 + 22, py0 + 168), "высший статус", font=_font(12), fill=(255, 255, 255, 150), anchor="ls")
    d.text((px1 - 22, py0 + 36), "ставка 10–1000", font=_font(13, "Bold"), fill=(200, 180, 250, 255), anchor="rm")
    out = io.BytesIO()
    fr.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    out.seek(0)
    out.name = "lobby.jpg"
    return out


def top_image(rows):
    """рейтинг казино. rows: name, chips, best. -> BytesIO (jpeg)"""
    from PIL import Image, ImageDraw, ImageFilter
    n = max(1, len(rows))
    W, H = 640, 150 + 52 * n
    fr = Image.new("RGB", (W, H), (14, 7, 26))
    d = ImageDraw.Draw(fr)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(46 - 30 * t), int(18 - 10 * t), int(70 - 40 * t)))
    fr = fr.convert("RGBA")
    rng = random.Random(3)
    glow = Image.new("RGBA", fr.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for _ in range(14):
        x, y, r = rng.randint(0, W), rng.randint(0, H), rng.randint(14, 40)
        col = rng.choice(((255, 63, 164), (59, 130, 246), (255, 201, 60), (34, 211, 238)))
        gd.ellipse((x - r, y - r, x + r, y + r), fill=col + (55,))
    fr.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(fr)
    d.rounded_rectangle((6, 6, W - 7, H - 7), 22, outline=(217, 180, 90, 255), width=3)
    for i in range(18):
        x = 28 + i * (W - 56) / 17
        d.ellipse((x - 4, 14, x + 4, 22), fill=(255, 212, 74, 255) if i % 2 == 0 else (255, 120, 200, 255))
    _glow_text(fr, (W // 2, 66), "ТОП КАЗИНО", _font(44), (255, 226, 130), blur=7)
    d.text((W // 2, 104), "самые богатые игроки по славБакс", font=_font(13, "Regular"), fill=(255, 255, 255, 140), anchor="mm")
    medal = {1: ((255, 238, 160), (222, 150, 20)), 2: ((240, 242, 248), (150, 158, 175)), 3: ((240, 190, 140), (160, 90, 40))}
    chip = _img("chip_100.png").resize((26, 27), Image.LANCZOS)
    for i, r in enumerate(rows, 1):
        y = 126 + (i - 1) * 52
        lay = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).rounded_rectangle((26, y, W - 26, y + 44), 16, fill=(255, 255, 255, 30 if i > 3 else 46), outline=(255, 255, 255, 50), width=1)
        fr.alpha_composite(lay)
        d = ImageDraw.Draw(fr)
        c1, c2 = medal.get(i, ((150, 150, 190), (80, 80, 120)))
        for rr in range(18, 0, -1):
            tt = 1 - rr / 18
            col = tuple(int(c2[j] + (c1[j] - c2[j]) * tt) for j in range(3))
            sh = -3 * tt
            d.ellipse((54 + sh - rr, y + 22 + sh - rr, 54 + sh + rr, y + 22 + sh + rr), fill=col + (255,))
        d.text((54, y + 22), str(i), font=_font(18), fill=(40, 25, 5, 255), anchor="mm")
        d.text((86, y + 22), _clean_name((r["name"] or "?"), 20), font=_font(20, "Bold"), fill=(255, 255, 255, 255), anchor="lm")
        best = r["best"] if "best" in r.keys() else r["chips"]
        tname = _TITLES[0][1]
        for need, tn in _TITLES:
            if (best or 0) >= need:
                tname = tn
        d.text((318, y + 22), tname, font=_font(13, "Regular"), fill=(200, 180, 250, 255), anchor="lm")
        fr.alpha_composite(chip, (W - 150 - 0, y + 9))
        d.text((W - 44, y + 22), _n(r["chips"]), font=_font(21), fill=(255, 220, 110, 255), anchor="rm")
    out = io.BytesIO()
    fr.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    out.seek(0)
    out.name = "top.jpg"
    return out


# ---------------------------------------------------------------- апгрейдер
_UP_C = (320, 262)
_UP_RO, _UP_RI = 165, 135


def _up_bg():
    if "up_bg" not in _c:
        from PIL import Image, ImageDraw, ImageFilter
        W, H = 640, 480
        base = Image.new("RGB", (W, H))
        d = ImageDraw.Draw(base)
        for y in range(H):
            t = y / H
            d.line([(0, y), (W, y)], fill=(int(40 - 24 * t), int(14 - 8 * t), int(66 - 36 * t)))
        fr = base.convert("RGBA")
        rng = random.Random(11)
        glow = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        for _ in range(16):
            x, y, r = rng.randint(0, W), rng.randint(0, H), rng.randint(16, 46)
            col = rng.choice(((255, 63, 164), (59, 130, 246), (255, 201, 60), (34, 211, 238)))
            gd.ellipse((x - r, y - r, x + r, y + r), fill=col + (50,))
        fr.alpha_composite(glow.filter(ImageFilter.GaussianBlur(12)))
        d = ImageDraw.Draw(fr)
        d.rounded_rectangle((6, 6, W - 7, H - 7), 24, outline=(217, 180, 90, 255), width=3)
        for i in range(20):
            x = 30 + i * (W - 60) / 19
            d.ellipse((x - 4, 14, x + 4, 22), fill=(255, 212, 74, 255) if i % 2 == 0 else (255, 120, 200, 255))
        _glow_text(fr, (W // 2, 50), "АПГРЕЙДЕР", _font(34), (255, 226, 130), blur=6)
        _c["up_bg"] = fr
    return _c["up_bg"]


def _up_ring(chance):
    """колесо: зелёная зона начинается сверху и идёт по часовой на chance*360 градусов"""
    from PIL import Image, ImageDraw, ImageFilter
    SS = 2
    Rr = _UP_RO + 18
    S = 2 * Rr
    c = Rr * SS
    ro, ri = _UP_RO * SS, _UP_RI * SS
    bw = ro - ri
    zone = chance * 360
    box = (c - ro, c - ro, c + ro, c + ro)
    big = Image.new("RGBA", (S * SS, S * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).arc(box, -90, -90 + zone, fill=(80, 255, 160, 255), width=bw + 10 * SS)
    big.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10 * SS)))
    d = ImageDraw.Draw(big)
    d.arc(box, 0, 360, fill=(34, 22, 62, 255), width=bw)
    d.arc(box, -90 + zone, 270, fill=(170, 40, 76, 255), width=bw)
    d.arc(box, -90, -90 + zone, fill=(52, 214, 126, 255), width=bw)
    d.ellipse(box, outline=(217, 180, 90, 255), width=2 * SS)
    d.ellipse((c - ri, c - ri, c + ri, c + ri), outline=(217, 180, 90, 255), width=2 * SS)
    for a in range(0, 360, 5):
        ln = 11 if a % 45 == 0 else 5
        ang = math.radians(a - 90)
        r0, r1 = ri + 4 * SS, ri + (4 + ln) * SS
        d.line((c + r0 * math.cos(ang), c + r0 * math.sin(ang), c + r1 * math.cos(ang), c + r1 * math.sin(ang)),
               fill=(255, 255, 255, 120), width=SS)
    return big.resize((S, S), Image.LANCZOS)


def upgrade_video(chance, mult, ok, bet, fps=25):
    """колесо апгрейдера: ok — попала ли стрелка в зелёную зону"""
    from PIL import Image, ImageDraw, ImageFilter
    bg = _up_bg()
    W, H = bg.size
    cx, cy = _UP_C
    ring = _up_ring(chance)
    S = ring.width
    payout = int(bet * mult)
    fm = f"{mult:g}"
    pct = f"{chance * 100:.1f}".rstrip("0").rstrip(".").replace(".", ",")

    # неподвижные слои: центр с суммами и указатель
    hub = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hub)
    hd.ellipse((cx - 112, cy - 112, cx + 112, cy + 112), fill=(14, 8, 30, 238), outline=(217, 180, 90, 255), width=3)
    hd.text((cx, cy - 66), "СТАВКА", font=_font(12, "Bold"), fill=(200, 180, 250, 255), anchor="mm")
    hd.text((cx, cy - 38), _n(bet), font=_font(34), fill=(255, 255, 255, 255), anchor="mm")
    hd.polygon([(cx - 12, cy - 12), (cx + 12, cy - 12), (cx, cy + 4)], fill=(217, 180, 90, 255))
    hd.text((cx, cy + 24), f"ВЫИГРЫШ ×{fm}", font=_font(12, "Bold"), fill=(200, 180, 250, 255), anchor="mm")
    _gtext(hub, (cx, cy + 70), _n(payout), _font(38), (255, 240, 170), (240, 170, 40), anchor="ms")
    info = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(info).text((cx, H - 24), f"шанс {pct}% · ×{fm}", font=_font(14, "Bold"), fill=(255, 255, 255, 150), anchor="mm")

    tri = [(cx - 15, cy - _UP_RO - 22), (cx + 15, cy - _UP_RO - 22), (cx, cy - _UP_RO + 16)]
    ptr_glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(ptr_glow).polygon(tri, fill=(255, 210, 80, 255))
    ptr = ptr_glow.filter(ImageFilter.GaussianBlur(6))
    pd = ImageDraw.Draw(ptr)
    pd.polygon(tri, fill=(255, 215, 90, 255), outline=(60, 35, 5, 255))
    pd.polygon([(cx - 7, cy - _UP_RO - 18), (cx + 7, cy - _UP_RO - 18), (cx, cy - _UP_RO + 4)], fill=(255, 246, 190, 255))

    # куда встанет колесо
    rng = random.Random()
    zone = chance * 360
    if ok:
        a_t = rng.uniform(zone * 0.12, zone * 0.88) if zone > 10 else zone / 2
    else:
        a_t = rng.uniform(zone + 5, 355)
    phi0 = rng.uniform(0, 360)
    delta = 4 * 360 + ((-a_t - phi0) % 360)
    T_spin, T_end = 4.4, 6.9

    def phi_at(t):
        u = max(0.0, min(1.0, t / T_spin))
        return phi0 + delta * (1 - (1 - u) ** 3)

    def wheel(t):
        p = phi_at(t)
        step = p - phi_at(t - 1.0 / fps)
        if step < 8:
            return ring.rotate(-p, resample=Image.BICUBIC)
        a = ring.rotate(-p, resample=Image.BICUBIC)
        b = ring.rotate(-(p - step / 2), resample=Image.BICUBIC)
        c = ring.rotate(-(p - step), resample=Image.BICUBIC)
        return Image.blend(Image.blend(a, b, 0.5), c, 1 / 3)

    good = (125, 255, 176)
    bad = (255, 120, 120)
    parts = []
    for _ in range(70):
        ang = rng.uniform(-math.pi, 0) if rng.random() < 0.85 else rng.uniform(0, math.pi)
        parts.append((ang, rng.uniform(150, 470), rng.uniform(3, 6.5), rng.choice(((255, 215, 90), (125, 255, 176), (255, 255, 255))),
                      rng.uniform(1.3, 2.1)))
    frames = []
    for f in range(int(T_end * fps)):
        t = f / fps
        fr = bg.copy()
        fr.alpha_composite(wheel(t), (cx - S // 2, cy - S // 2))
        fr.alpha_composite(hub)
        fr.alpha_composite(ptr)
        if t < T_spin + 0.3:
            fr.alpha_composite(info)
        if t >= T_spin:
            tt = t - T_spin
            col = good if ok else bad
            pulse = 0.55 + 0.45 * math.sin(tt * 9)
            fl = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
            ImageDraw.Draw(fl).ellipse((40, 40, 80, 80), fill=col + (int(200 * pulse * max(0.0, 1 - tt / 2.4)),))
            fr.alpha_composite(fl.filter(ImageFilter.GaussianBlur(7)), (cx - 60, cy - (_UP_RO + _UP_RI) // 2 - 60))
            if ok:
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ld = ImageDraw.Draw(lay)
                for ang, sp, r, pc, life in parts:
                    if tt > life:
                        continue
                    x = cx + sp * math.cos(ang) * tt
                    y = cy - 150 + sp * math.sin(ang) * tt + 0.5 * 520 * tt * tt
                    al = int(255 * (1 - tt / life))
                    ld.ellipse((x - r, y - r, x + r, y + r), fill=pc + (al,))
                fr.alpha_composite(lay)
            elif tt < 0.5:
                fr.alpha_composite(Image.new("RGBA", (W, H), (255, 40, 70, int(70 * (1 - tt / 0.5)))))
            if tt > 0.3:
                a = min(1.0, (tt - 0.3) / 0.35)
                lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                ld = ImageDraw.Draw(lay)
                ld.rounded_rectangle((130, 432, 510, 470), 18, fill=(4, 20, 18, 255), outline=(217, 180, 90, 255), width=2)
                if ok:
                    ld.text((cx, 452), f"АПГРЕЙД ×{fm}   +{_n(payout - bet)}", font=_font(22), fill=good + (int(255 * a),), anchor="mm")
                else:
                    ld.text((cx, 452), f"НЕ ПОВЕЗЛО   −{_n(bet)}", font=_font(22), fill=bad + (int(255 * a),), anchor="mm")
                fr.alpha_composite(lay)
        frames.append(fr.convert("RGB"))
    return encode(frames, fps, hold_last=1.4)
