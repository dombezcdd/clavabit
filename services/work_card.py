"""Карточка новой смены Flow. Входные данные берутся из уже выбранного задания."""
import html
import re
from functools import lru_cache

from PIL import Image, ImageDraw

from services.flow_art import DARK, GRAY, WHITE, _fit, _font, flow_canvas, jpeg, progress_bar

ACCENT = "#a9cbff"


@lru_cache(maxsize=3)
def _badge(kind):
    icon = Image.new("RGBA", (256, 256))
    pen = ImageDraw.Draw(icon)
    pen.ellipse((0, 0, 255, 255), fill=ACCENT)
    if kind == "math":
        pen.line([(69, 97), (111, 97)], fill=DARK, width=11)
        pen.line([(90, 76), (90, 118)], fill=DARK, width=11)
        pen.line([(145, 97), (187, 97)], fill=DARK, width=11)
        pen.line([(72, 143), (108, 179)], fill=DARK, width=11)
        pen.line([(72, 179), (108, 143)], fill=DARK, width=11)
        for y in (151, 171):
            pen.line([(145, y), (187, y)], fill=DARK, width=11)
    elif kind == "deliver":
        pen.rounded_rectangle((62, 84, 194, 180), 18, outline=DARK, width=12)
        pen.rounded_rectangle((96, 59, 160, 94), 13, outline=DARK, width=11)
        pen.line([(69, 125), (187, 125)], fill=DARK, width=10)
        pen.rounded_rectangle((117, 114, 139, 138), 5, fill=DARK)
    else:
        pen.rounded_rectangle((61, 70, 195, 168), 22, outline=DARK, width=12)
        pen.polygon([(90, 161), (90, 195), (133, 161)], fill=DARK)
        for x in (93, 128, 163):
            pen.ellipse((x-8, 111, x+8, 127), fill=DARK)
    return icon.resize((64, 64), Image.Resampling.LANCZOS)


def _line(text):
    return " ".join("".join(c for c in text if c.isprintable() and ord(c) < 0x2600).split())


def _task(draw, text):
    # Длинная инструкция переносится на две строки, в подписи остаётся полный текст.
    bold = _font(32, "Bold")
    if bold.getlength(text) <= 882:
        value, font = _fit(text, 49, 882, "Bold", 32)
        draw.text((55, 601), value, font=font, fill=WHITE, anchor="ls")
        return
    words = text.split()
    split = 1
    while split < len(words) and bold.getlength(" ".join(words[:split+1])) <= 882:
        split += 1
    for y, part in zip((575, 619), (words[:split], words[split:])):
        value, font = _fit(" ".join(part), 32, 882, "Bold", 22)
        draw.text((56, y), value, font=font, fill=WHITE, anchor="ls")


def work_card(*, job, person, shifts, rank, promotion, minutes, kind, prompt, background):
    theme, photo = background
    im = flow_canvas(theme, photo)
    draw = ImageDraw.Draw(im)

    def label(x, y, text, size, color=WHITE, weight="Bold", anchor="ls"):
        draw.text((x, y), text, fill=color, font=_font(size, weight), anchor=anchor)

    badge = _badge(kind)
    im.paste(badge, (56, 49), badge)
    label(140, 90, f"Смена №{shifts + 1}", 26)
    title, font = _fit(_line(job) or "Работа", 82, 855, "ExtraBold", 36)
    draw.text((52, 239), title, font=font, fill=WHITE, anchor="ls",
              stroke_width=int(bool(photo)), stroke_fill=DARK)
    subtitle = "   ·   ".join(filter(None, (_line(person), rank)))
    sub, font = _fit(subtitle, 26, 760, "Regular", 20)
    draw.text((58, 299), sub, font=font, fill=WHITE if photo else GRAY, anchor="ls",
              stroke_width=int(bool(photo)), stroke_fill=DARK)
    if promotion:
        goal, next_rank = promotion
        label(58, 410, f"До звания «{next_rank}»", 23)
        label(941, 410, f"{shifts} / {goal} смен", 23, anchor="rs")
        progress_bar(draw, min(1, max(0, shifts / goal)))
    else:
        label(58, 410, "Высшее звание", 23)
        label(941, 410, f"Смен завершено: {shifts}", 23, anchor="rs")
        progress_bar(draw, 1)
    if kind == "math":
        instruction = "Ответь числом"
    elif kind == "word":
        instruction = "Напиши слово"
    else:
        instruction = "Задание"
        prompt = html.unescape(re.sub(r"<[^>]*>", "", prompt.partition("</b>")[-1]))
    label(58, 522, instruction, 24, ACCENT)
    duration = f"{minutes} мин"
    cx = 941 - round(_font(23, "Bold").getlength(duration)) - 26
    draw.ellipse((cx-12, 501, cx+12, 525), outline=GRAY, width=2)
    draw.line([(cx, 506), (cx, 513), (cx+5, 516)], fill=GRAY, width=2)
    label(941, 522, duration, 23, GRAY, anchor="rs")
    _task(draw, _line(prompt) or "Подробности под карточкой")
    return jpeg(im)
