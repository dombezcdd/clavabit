"""Flow-карточки стран. Данные для картинки берём до запуска потока отрисовки."""
import json
import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from services.flow_art import DARK, GRAY, WHITE, _fit, _font, flow_canvas, jpeg, progress_bar
from services.flow_details import _canvas
from services.work_card import _line

_ASSETS = Path(__file__).resolve().parents[1] / "assets" / "world"
_BLUE, _GREEN = "#a6c6ff", "#92e7c7"
_FLAGS = (
    ("#29245e", "#8c77ed", ((18, 2), (20.5, 9.5), (28, 12), (20.5, 14.5),
                            (18, 22), (15.5, 14.5), (8, 12), (15.5, 9.5))),
    ("#165442", "#54ca9a", ((18, 2), (11, 13), (14, 13), (9, 18), (27, 18), (22, 13), (25, 13))),
    ("#1e3665", "#669ff7", ((4, 17), (12, 7), (16, 11), (21, 4), (32, 17))),
    ("#8d4a19", "#ffb651", ()),
    ("#823650", "#f582ad", ((18, 2), (26, 12), (18, 22), (10, 12))),
)


def citizenship(chat, uid):
    """Только конкретная группа и участник. Для ЛС нет подстановки основной группы."""
    if not isinstance(chat, int) or chat >= 0:
        return None
    try:
        from services.world import snapshot, ROLES
        from database.db import db

        state = snapshot(db, chat, uid)
        member = state["members"].get(str(uid))
        if not member or not member.get("country"):
            return None
        country = state["countries"].get(str(member["country"]))
        if not country:
            return None
        if country["president"] == uid:
            role = "Президент"
        else:
            title = country.get("roles", {}).get(str(uid))
            role = ROLES.get(title, "Основатель" if country["founder"] == uid else "Гражданин")
        return {"id": country["id"], "name": country["name"], "role": role, "flag": country["flag"]}
    except ImportError:
        return None
    except Exception:
        # Профиль и анкета должны открываться даже во время миграции данных мира.
        logging.getLogger(__name__).exception("Не удалось прочитать гражданство")
        return None


@lru_cache(maxsize=15)
def _flag(index, width):
    """Два поля и один из пяти гербов, как на карте Mini App."""
    top, bottom, emblem = _FLAGS[index]
    size = (432, 288)
    flag = Image.new("RGBA", size, top)
    draw = ImageDraw.Draw(flag)
    draw.rectangle((0, 144, 431, 287), fill=bottom)
    if emblem:
        draw.polygon([(x*12, y*12) for x, y in emblem], fill=WHITE)
    else:
        draw.ellipse((132, 60, 300, 228), fill=WHITE)
    bounds = (0, 0, 431, 287)
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).rounded_rectangle(bounds, 46, fill=255)
    draw.rounded_rectangle(bounds, 46, outline="#a7aec6", width=5)
    flag.putalpha(mask)
    return flag.resize((width, round(width*2/3)), Image.Resampling.LANCZOS)


def _title(value, default):
    return _line(str(value or "")[:128]) or default


def citizen_row(im, y, citizen, photo=False):
    """Одна строка с резервом справа под должность."""
    draw = ImageDraw.Draw(im)
    fg = WHITE if photo else GRAY
    stroke = dict(stroke_width=int(photo), stroke_fill=DARK)
    draw.text((58, y), "Гражданство", fill=fg, font=_font(26, "Regular"), anchor="ls", **stroke)
    emblem = _flag(citizen["flag"], 51)
    im.paste(emblem, (248, y-27), emblem)
    role, role_font = _fit(citizen["role"], 25, 262, "Bold", 20)
    width = 941 - 313 - round(role_font.getlength(role)) - 24
    title, font = _fit(_title(citizen["name"], "Страна"), 28, width, "Bold", 20)
    draw.text((313, y), title, fill=WHITE, font=font, anchor="ls", **stroke)
    draw.text((941, y), role, fill=_BLUE, font=role_font, anchor="rs", **stroke)


def _number(value):
    return f"{value:,}".replace(",", " ")


def _players(n):
    if 11 <= n % 100 <= 14:
        return "игроков"
    if n % 10 == 1:
        return "игрок"
    return "игрока" if 2 <= n % 10 <= 4 else "игроков"


def _mode(mode):
    return "PvP" if mode == "pvp" else "Песочница"


def country_card(state, country_id, background=("8654E0", None)):
    from services.world import STAGES
    country = state["countries"][str(country_id)]
    members = state["members"]
    count = sum(1 for m in members.values() if m.get("country") == country["id"])
    president = members.get(str(country["president"]), {})
    office = "Основатель и президент" if country["president"] == country["founder"] else "Президент"
    stage = country["stage"]
    happy = min(100, max(0, country["happy"]))
    npc = country["npc"]
    im, draw, label = _canvas(background)
    flag = _flag(country["flag"], 92)
    im.paste(flag, (56, 43), flag)
    label(171, 85, "Страна   ·   " + _mode(country["mode"]), 28, 476)
    label(51, 222, _title(country["name"], "Страна"), 99, 890, WHITE, "ExtraBold")
    label(58, 288, "Столица   ·   " + _title(country["capital"], "Город"), 34, 882)
    label(58, 341, office + "   ·   " + _title(president.get("name"), "Игрок"),
          27, 882, WHITE if background[1] else GRAY, "Regular")
    label(58, 410, "Счастье жителей", 25, 540)
    label(941, 410, f"{happy}%", 29, 201, _GREEN, anchor="rs")
    progress_bar(draw, happy/100)
    for x, width, heading, value, desc in [
        (58, 359, "Население", _number(npc+count), f"{_number(count)} {_players(count)} и {_number(npc)} NPC"),
        (449, 232, "Развитие", STAGES[stage-1], f"Стадия {stage} из {len(STAGES)}"),
        (709, 234, "Казна", _number(country["cash"]), "крон"),
    ]:
        label(x, 509, heading, 24, width, GRAY)
        label(x-2, 570, value, 47, width)
        label(x, 614, desc, 22, width, GRAY, "Regular")
    return jpeg(im)


@lru_cache(maxsize=1)
def _atlas():
    """Подложка в двойном разрешении, координаты в JSON в исходных пикселях."""
    layout = json.loads((_ASSETS / "atlas.json").read_text(encoding="utf-8"))
    with Image.open(_ASSETS / "atlas.webp") as source:
        scale = 1000 / source.width
        atlas = source.convert("RGB").resize((1000, round(source.height*scale)), Image.Resampling.LANCZOS)
    points = tuple((round(x*2*scale), round(y*2*scale)) for x, y in (part["xy"] for part in layout))
    return atlas, points


def _marker(im, x, y, country, bounds):
    draw = ImageDraw.Draw(im)
    if country:
        title = _title(country["name"], "Страна")
        flag = _flag(country["flag"], 45)
        label, font = _fit(title, 28, 264, "Bold", 20)
        width = 89 + round(font.getlength(label))
    else:
        label, font = "Свободно", _font(23, "Regular")
        width = 34 + round(font.getlength(label))
    left = max(bounds[0], min(x-width//2, bounds[1]-width))
    top = y-32
    draw.rounded_rectangle((left, top+5, left+width, top+63), 17, fill="#19273e")
    draw.rounded_rectangle((left, top, left+width, top+58), 17, fill=DARK,
                           outline="#b9c9ee" if country else "#5b7598", width=2)
    if country:
        im.paste(flag, (left+15, top+14), flag)
    draw.text((left+72 if country else left+17, top+29), label, font=font,
              fill=WHITE if country else GRAY, anchor="lm")


def map_card(state, mode="peace", page=0):
    """Страница с пятью территориями. Номер страницы начинается с нуля."""
    countries = sorted((c for c in state["countries"].values() if c["mode"] == mode),
                       key=lambda c: c["id"])
    atlas, points = _atlas()
    pages = max(1, (len(countries)+4)//5)
    page = max(0, min(pages-1, page))
    current = countries[page*5:page*5+5]
    im = Image.new("RGB", (1000, 950), DARK)
    im.paste(flow_canvas("8654E0", None).crop((0, 0, 1000, 119)))
    im.paste(atlas.crop((0, 30, 1000, 785)), (0, 119))
    draw = ImageDraw.Draw(im)
    draw.text((56, 76), "Карта мира   ·   " + _mode(mode), font=_font(36, "Bold"), fill=WHITE, anchor="ls")
    # Верхние и нижние соседи не пересекаются даже при предельно длинных названиях.
    bounds = [(10, 990)] * 5
    for left, right in ((1, 2), (3, 4)):
        middle = (points[left][0] + points[right][0]) // 2
        bounds[left], bounds[right] = (10, middle-8), (middle+8, 990)
    from services.world_city import connected
    for i, a in enumerate(current):
        for j, b in enumerate(current[:i]):
            if not connected(a,b):
                continue
            x,y = points[i]
            u,v = points[j]
            draw.line((x,y+89,u,v+89), fill=DARK, width=11)
            count = max(1,int(((u-x)**2+(v-y)**2)**.5/13))
            for k in range(count):
                left,right = k/count,(k+.55)/count
                draw.line((x+(u-x)*left,y+89+(v-y)*left,x+(u-x)*right,y+89+(v-y)*right),
                          fill="#ffdd97",width=5)
    for idx, (x, y) in enumerate(points):
        country = current[idx] if idx < len(current) else None
        _marker(im, x, y+89, country, bounds[idx])
    draw.text((55, 912), f"Занято территорий   {len(current)} из 5", font=_font(26, "Bold"),
              fill=WHITE, anchor="lm")
    draw.text((945, 912), f"Страница {page+1} из {pages}", font=_font(26, "Bold"),
              fill=_BLUE, anchor="rm")
    return jpeg(im)
