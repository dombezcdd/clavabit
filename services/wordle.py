# -*- coding: utf-8 -*-
"""Игра «Слова» (угадай слово из 5 букв): оценка попытки и картинка поля. Только Pillow."""

import io
import os

from config import BASE

MAX_ROWS = 8
RU_ROWS = ("йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю")

GREEN, YELLOW, GRAY = (46, 184, 108), (222, 170, 40), (64, 72, 98)
_c = {}


def norm(w):
    return (w or "").strip().lower().replace("ё", "е")


def is_word(w):
    return len(w) == 5 and all("а" <= ch <= "я" for ch in w)


def evaluate(guess, secret):
    """-> список из 5 чисел: 2 — буква на месте, 1 — есть в слове, но не здесь, 0 — нет (учтены повторы букв)"""
    res = [0] * 5
    left = {}
    for i in range(5):
        if guess[i] == secret[i]:
            res[i] = 2
        else:
            left[secret[i]] = left.get(secret[i], 0) + 1
    for i in range(5):
        if res[i] == 0 and left.get(guess[i], 0) > 0:
            res[i] = 1
            left[guess[i]] -= 1
    return res


def letter_status(rows):
    """лучшее известное состояние каждой буквы: 2 / 1 / 0 (в слове нет)"""
    st = {}
    for guess, marks, *_ in rows:
        for ch, m in zip(guess, marks):
            st[ch] = max(st.get(ch, -1), m)
    return st


def _font(size, weight="ExtraBold"):
    from PIL import ImageFont
    key = (size, weight)
    if key not in _c:
        _c[key] = ImageFont.truetype(os.path.join(BASE, "assets", "fonts", f"Inter-{weight}.otf"), size)
    return _c[key]


def _clean(s, n=14):
    ok = lambda ch: ord(ch) < 0x2190 and ch.isprintable() and not (0x2000 <= ord(ch) <= 0x200F)
    return "".join(ch for ch in (s or "") if ok(ch))[:n].strip() or "Игрок"


def board_image(rows, final=None, secret=None):
    """rows: [(слово, оценка, uid, имя), ...]. final: None | 'win' | 'lose' (тогда показываем загаданное слово)"""
    from PIL import Image, ImageDraw
    W, TILE, GAP = 560, 56, 7
    top = 78
    rows_h = MAX_ROWS * (TILE + GAP)
    ban = 74 if (final and secret) else 0                   # полоса с результатом между полем и клавиатурой
    kb_top = top + rows_h + 14 + ban
    H = kb_top + 3 * 38 + 20
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=(int(12 + 14 * t), int(18 + 16 * t), int(40 + 30 * t)))
    d.text((30, 40), "СЛОВА", font=_font(30), fill=(150, 215, 255), anchor="lm")
    tries = len(rows)
    d.text((W - 30, 40), f"попытка {min(tries + (0 if final else 1), MAX_ROWS)} из {MAX_ROWS}", font=_font(15, "Bold"),
           fill=(160, 175, 210), anchor="rm")
    x0 = 30
    for r in range(MAX_ROWS):
        y = top + r * (TILE + GAP)
        row = rows[r] if r < len(rows) else None
        for i in range(5):
            x = x0 + i * (TILE + GAP)
            if row:
                col = (GRAY, YELLOW, GREEN)[row[1][i]]
                d.rounded_rectangle((x, y, x + TILE, y + TILE), 11, fill=col)
                d.text((x + TILE / 2, y + TILE / 2 + 1), row[0][i].upper(), font=_font(30), fill=(255, 255, 255), anchor="mm")
            else:
                d.rounded_rectangle((x, y, x + TILE, y + TILE), 11, fill=(26, 36, 64), outline=(52, 66, 104), width=2)
        if row:
            nx = x0 + 5 * (TILE + GAP) + 10
            d.text((nx, y + TILE / 2), _clean(row[3]), font=_font(14, "Bold"), fill=(170, 185, 220), anchor="lm")
    st = letter_status(rows)
    kw, kh, kg = 38, 34, 4
    for ri, line in enumerate(RU_ROWS):
        total = len(line) * kw + (len(line) - 1) * kg
        kx = (W - total) // 2
        ky = kb_top + ri * (kh + 5)
        for ch in line:
            s = st.get(ch)
            fill = (46, 58, 94) if s is None else (GRAY if s == 0 else YELLOW if s == 1 else GREEN)
            tcol = (230, 238, 255) if s != 0 else (120, 128, 150)
            if s == 0:
                fill = (30, 36, 56)
            d.rounded_rectangle((kx, ky, kx + kw, ky + kh), 7, fill=fill)
            d.text((kx + kw / 2, ky + kh / 2 + 1), ch.upper(), font=_font(17), fill=tcol, anchor="mm")
            kx += kw + kg
    if final and secret:
        by = top + rows_h + 6
        win = final == "win"
        d.rounded_rectangle((30, by, W - 30, by + 62), 16, fill=(10, 24, 40) if win else (40, 16, 26),
                            outline=(46, 184, 108) if win else (230, 90, 90), width=3)
        d.text((W / 2, by + 17), "СЛОВО УГАДАНО" if win else "СЛОВО БЫЛО", font=_font(13, "Bold"), fill=(160, 175, 210), anchor="mm")
        d.text((W / 2, by + 43), secret.upper(), font=_font(30), fill=(125, 255, 176) if win else (255, 140, 140), anchor="mm")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=90, optimize=True)
    out.seek(0)
    out.name = "words.jpg"
    return out
