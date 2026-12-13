"""Flow. Итоги смены и повышение. Данные предоставляет обработчик."""
from PIL import Image, ImageDraw
from functools import lru_cache
from services.flow_art import DARK, WHITE, GRAY, _fit, flow_canvas, jpeg, progress_bar
from services.work_card import _line

MINT = "#8CE9C5"
GOLD = "#FFD88E"

def num(n):
    return f"{n:,}".replace(",", " ")

@lru_cache(maxsize=2)
def symbol(promoted):
    badge = Image.new("RGBA",(256,256))
    p = ImageDraw.Draw(badge)
    p.ellipse((0,0,255,255), fill=GOLD if promoted else MINT)
    if promoted:
        for y in (70,123):
            p.line([(65,y+45),(128,y),(191,y+45)],fill=DARK,width=19,joint="curve")
    else:
        p.line([(64,126),(110,170),(194,83)],fill=DARK,width=21,joint="curve")
    return badge.resize((64,64), Image.Resampling.LANCZOS)

def result_card(*, job, person, shifts, rank, promotion, pay, xp, balance, next_shift,
                background, promotion_bonus=0):
    promoted = promotion_bonus > 0
    im = flow_canvas(*background)
    draw = ImageDraw.Draw(im)
    def label(x,y,t,size,width,color=WHITE,weight="Bold",anchor="ls"):
        text, font = _fit(t,size,width,weight,18)
        stroke = int(bool(background[1]) and y < 350)
        draw.text((x,y),text,font=font,fill=color,anchor=anchor,stroke_width=stroke,stroke_fill=DARK)
        return round(font.getlength(text))
    badge = symbol(promoted)
    im.paste(badge,(56,49),badge)
    label(140,90,"Новое звание" if promoted else f"Смена №{shifts} завершена",26,520)
    if promoted:
        label(51,241,rank,94,680,GOLD,"ExtraBold")
    else:
        width = label(52,241,"+"+num(pay),102,454,MINT,"ExtraBold")
        label(69+width,241,"славКоин",36,290)
    sub = "   ·   ".join(filter(None,(_line(person),_line(job),None if promoted else rank)))
    label(58,300,sub,26,820,WHITE if background[1] else GRAY,"Regular")
    if promotion:
        goal, title = promotion
        label(58,410,f"До звания «{title}»",23,540)
        label(941,410,f"{num(shifts)} / {goal} смен",23,308,anchor="rs")
        progress_bar(draw, min(1,shifts/goal))
    else:
        label(58,410,"Высшее звание",23,510)
        label(941,410,f"Смен завершено · {num(shifts)}",23,372,anchor="rs")
        progress_bar(draw,1)
    if promoted:
        stats = [(58,164,"За смену","+"+num(pay),WHITE),
                 (244,208,"Повышение","+"+num(promotion_bonus),GOLD),
                 (476,125,"Опыт","+"+num(xp),WHITE),
                 (635,308,"Следующая смена",next_shift,WHITE)]
    else:
        stats = [(58,301,"Баланс",num(balance),WHITE),
                 (391,185,"Опыт","+"+num(xp),WHITE),
                 (635,308,"Следующая смена",next_shift,WHITE)]
    for x,w,k,v,fill in stats:
        label(x,522,k,22,w,GRAY)
        label(x-1,596,v,42,w,fill)
    return jpeg(im)
