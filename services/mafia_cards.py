from pathlib import Path
from functools import lru_cache
import random

from PIL import Image, ImageDraw, ImageFont

from services.mafia import ROLES

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


@lru_cache(maxsize=32)
def _font(s, w="Bold"):
    return ImageFont.truetype(str(FONTS / f"Inter-{w}.otf"), s)


def _night(kind, title, sub, description, team="town"):
    rnd = random.Random(12)
    im = Image.new("RGB", (1000, 540), "#0d0e17")
    d = ImageDraw.Draw(im)
    rgb, accent = {"town": ((107, 92, 175), "#beb7ff"), "mafia": ((160, 49, 66), "#ff9790"),
                   "solo": ((155, 88, 52), "#ffc082")}[team]
    mask = Image.radial_gradient("L").resize((1050, 900)).point(lambda v: int(208*(1-v/255)**2))
    im.paste(rgb, (262, -212, 1312, 688), mask)
    d.ellipse((668, 74, 910, 316), fill=accent)
    for i in range(54):
        x, y = rnd.randrange(480, 1000), rnd.randrange(16, 300)
        if (x-789)**2+(y-195)**2>15500:
            d.ellipse((x,y,x+2,y+2), fill=accent)
    for i in range(4):
        x,y = [(695,149),(729,130),(681,117),(754,154)][i]
        d.line((x-10,y-4,x,y,x+8,y-6),fill="#222034",width=3)
    for layer, ink in enumerate(("#393251","#211d33","#121321","#080a11")):
        x = 485 - layer * 152
        while x < 1000:
            w = rnd.randint(34, 76)
            y = int(315+layer*52 + max(0,765-x)*.35 - rnd.randrange(90))
            d.rectangle((x,y,x+w,850),fill=ink)
            d.rectangle((x+7,y-9,x+22,y),fill=ink)
            if rnd.random()<.42:
                d.line((x+15,y,x+15,y-42), fill=ink,width=2)
            for a in range(x+6,x+w-5,10):
                for b in range(y+10,530,16):
                    if rnd.random()<.12 and (a>530 or b>475):
                        d.rectangle((a,b,a+3,b+6),fill=accent if rnd.random()<.26 else rgb)
            x+=w
    ink="#110f20"
    d.polygon([(793,390),(793,239),(802,239),(805,192),(815,184),(821,110),(826,184),(837,192),(840,239),(848,239),(848,390)],ink)
    for x in range(805,840,9):
        d.rectangle((x,251,x+3,282),accent)
    for i in range(3):
        x=55+12*i
        d.polygon((x,74,x+8,53,x+16,53,x+8,74),fill=accent)
    d.text((109,74), "МАФИЯ   /   "+kind, font=_font(23), fill=accent, anchor="ls")
    for s in range(77,32,-2):
        f=_font(s,"ExtraBold")
        if f.getlength(title)<595:
            break
    d.text((49,190),title,font=f,anchor="ls",fill="#f7f5ff")
    d.text((55,242),sub,font=_font(28),fill=accent,anchor="ls")
    lines=[]
    for word in description.split():
        if not lines or _font(27,"Regular").getlength(lines[-1]+" "+word)>530:
            lines.append(word)
        else:
            lines[-1]+=" "+word
    for i,line in enumerate(lines):
        d.text((56,323+39*i),line,font=_font(27,"Regular"),fill="#e1dfef",anchor="ls")
    d.text((56,498),"clavekGift",font=_font(21,"ExtraBold"),fill="#a09bb3",anchor="ls")
    from io import BytesIO
    out=BytesIO()
    im.save(out,"JPEG",quality=89)
    out.seek(0)
    return out


def role_card(role):
    name,_,team,desc=ROLES[role]
    return _night("ТВОЯ РОЛЬ", name, {"town":"Город","mafia":"Мафия","solo":"Одиночка"}[team],desc,team)


def phase_card(kind,n):
    if kind=="night":
        return _night("НОЧЬ",f"Ночь {n}","Город засыпает","Выбери действие в личке с ботом. На ход есть 60 секунд.","mafia")
    return _night("УТРО",f"День {n}","Город просыпается","Время узнать итоги ночи и обсудить подозрения.")


def end_card(side):
    title={"town":"Город победил","solo":"Победа одиночки","mafia":"Мафия победила","draw":"Ничья"}[side]
    return _night("ФИНАЛ",title,"Игра окончена","Роли открыты. Свои результаты можно посмотреть командой «мафия стата».",
                  side if side!="draw" else "town")
