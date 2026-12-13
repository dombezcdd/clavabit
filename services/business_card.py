"""Карточка Flow без запросов к Telegram и базе."""
from PIL import Image, ImageDraw

from services import flow_art as flow

BLUE = "#94baff"


def _icon(im, level):
    art = Image.new("RGBA", (240, 240))
    pen = ImageDraw.Draw(art)

    def line(*points):
        pen.line(tuple(n * 10 for n in points), fill=BLUE, width=17, joint="curve")

    if level >= 4:
        line(2, 21, 2, 11, 9, 7, 9, 11, 16, 7, 16, 12, 17, 3, 21, 3, 22, 21, 2, 21, 2, 19)
        for x in (6, 11, 16):
            line(x, 16, x + 2, 16)
    elif level == 3:
        pen.rounded_rectangle((25, 65, 177, 188), 42, outline=BLUE, width=17)
        pen.arc((136, 67, 228, 156), 270, 450, fill=BLUE, width=16)
        line(2, 22, 20, 22)
        line(7, 1, 7, 4)
        line(13, 1, 13, 4)
    else:
        line(2, 10, 5, 3, 19, 3, 22, 10, 2, 10)
        line(4, 10, 4, 21, 20, 21, 20, 10)
        line(9, 21, 9, 14, 14, 14, 14, 21)
    art = art.resize((55, 55), Image.Resampling.LANCZOS)
    im.paste(art, (53, 42), art)


def render(b, time_label, period, levels):
    im = flow.flow_canvas("386EF3", None)
    draw = ImageDraw.Draw(im)

    def text(x, y, value, size, color=flow.WHITE, anchor="ls"):
        draw.text((x, y), value, font=flow._font(size, "Bold"), fill=color, anchor=anchor)

    _icon(im, b.level)
    text(128, 81, "Мой бизнес", 33)
    font = flow._font(53, "ExtraBold")
    draw.text((55, 174), b.tier.name, font=font, fill=flow.WHITE, anchor="ls")
    text(75 + font.getlength(b.tier.name), 172, f"·  Уровень {b.level} из {levels}", 27, flow.GRAY)
    text(58, 249, "В кассе", 28, flow.GRAY)
    value, font = flow._fit(f"{b.cash:,}".replace(",", " "), 106, 630, "ExtraBold", 32)
    draw.text((50, 356), value, font=font, fill=flow.WHITE, anchor="ls")
    text(72 + font.getlength(value), 352, "славКоин", 34, BLUE)
    text(57, 410, "Следующее начисление", 27)
    text(941, 410, time_label, 29, flow.WHITE, "rs")
    flow.progress_bar(draw, max(0, min(1, (b.stamp - b.start) / period)))
    t = b.current
    for x, label, amount, color in (
        (57, "Выручка за 3 ч", f"+{t.sales}", flow.WHITE),
        (362, "Расходы за 3 ч", f"−{t.wages + t.upkeep}", flow.WHITE),
        (682, "Чистая прибыль", f"+{t.profit}", "#85ebc5"),
    ):
        text(x, 537, label, 25, flow.GRAY)
        text(x - 2, 603, amount, 50, color)
    return flow.jpeg(im)
