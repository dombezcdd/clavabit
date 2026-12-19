"""Карточка рабочего пропуска. Рендер выполняется вне цикла Telegram."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps
from services.flow_art import _fit, jpeg

KEYS = ["программист","курьер","монтажёр","славикклуб","уборщик","продавец","официант","таксист","врач","пилот","рыбак","повар","сварщик","машинист","стюардесса","адвокат","директор","грузчик","дизайнер","стример","инженер","бариста","тестировщик","default"]
S = 2


@lru_cache(maxsize=1)
def _atlas():
    with Image.open(Path(__file__).resolve().parents[1] / "assets" / "work_icons.webp") as sheet:
        return sheet.convert("RGBA")


@lru_cache(maxsize=2)
def _paper(light):
    color = "#f6f4ff" if light else "#1e1d31"
    edge = "#c5bdff" if light else "#503c89"
    mask = Image.new("L", (150, 106))
    mask.putdata([round(205 * max(0, 1-((x-127)/83)**2-((y-35)/66)**2)**2)
                  for y in range(106) for x in range(150)])
    im = ImageOps.colorize(mask.resize((1200, 852), Image.Resampling.BICUBIC), color, edge)
    d = ImageDraw.Draw(im, "RGBA")
    for x in range(346,595,13):
        for y in range(9,256,13):
            d.ellipse((2*x,2*y,2*x+3,2*y+3), fill=(113,80,194,44) if light else (206,190,255,42))
    d.rectangle((0,724,1199,851), fill="#e1dcfa" if light else "#151523")
    return im


def employee_card(*, job, job_key, person, rank, shifts, used, limit, messages,
                  required, pct, pay, available, light, background):
    im = _paper(light).copy()
    draw = ImageDraw.Draw(im)
    fg, dim, line, accent, ok = (("#201c36","#625e7b","#c2bddb","#6044c6","#08654e") if light else
                                 ("#faf9ff","#c1bddb","#494362","#c9baff","#8df3d2"))

    def label(x,y,s,size,width,color=fg,weight="Bold",minimum=13):
        value, font = _fit(str(s),size*S,width*S,weight,minimum*S)
        draw.text((x*S,y*S),value,font=font,anchor="ls",fill=color)
        return font.getlength(value)/S

    def stroke(points, color=accent, width=2):
        draw.line([(2*x,2*y) for x,y in points], fill=color, width=width*2, joint="curve")

    for x in (29,39):
        draw.polygon([(x*2,98),((x+9)*2,60),((x+16)*2,60),((x+7)*2,98)],fill=fg)
    label(62,47,"clavabit",21,91,fg,"ExtraBold")
    stroke([(164,31),(164,49)],line,1)
    label(179,46,"Пропуск",16,132,dim)
    draw.rounded_rectangle((872,48,1142,119),26,fill="#faf9ff" if light else "#201b38",outline=line,width=2)
    draw.ellipse((900,75,917,92),fill="#28b68d" if pct==100 else "#a787f9")
    label(468,48,f"Ставка {pct}%",16,96)
    idx = KEYS.index(job_key) if job_key in KEYS else len(KEYS)-1
    x,y = idx%6*360,idx//6*284
    try:
        art = _atlas().crop((x,y,x+360,y+284)).resize((526,415),Image.Resampling.LANCZOS)
        im.paste(art,(674,112),art)
    except OSError:
        label(396,179,"//",78,155,accent)
    if len(job)>16 and " " in job:
        words = job.split()
        split = min(range(1,len(words)), key=lambda n:abs(len(" ".join(words[:n]))-len(job)/2))
        for i,part in enumerate((words[:split],words[split:])):
            label(28,101+32*i," ".join(part),30,328,fg,"ExtraBold",20)
    else:
        label(28,132,job,41,330,fg,"ExtraBold",24)
    label(30,168,f"{person}  ·  {rank}",19,314,dim,"Bold",15)
    x = 28+label(28,231,pay,52,157,fg,"ExtraBold")
    x += 9+label(x+9,231,"сК",31,54)
    label(x+12,230,"за смену",18,109,dim,"Regular")
    stroke([(28,265),(572,265)],line,1)
    for x in (207,390):
        stroke([(x,283),(x,342)],line,1)
    for x,title,value,tail in [(30,"Смены сегодня",used,f"/ {limit}"),
                               (227,"Сообщения",messages,f"/ {required}"),
                               (411,"Стаж",shifts,"смена" if shifts%10==1 and shifts%100!=11 else
                                "смены" if 2<=shifts%10<=4 and not 12<=shifts%100<=14 else "смен")]:
        if x==30:
            draw.rounded_rectangle((60,573,94,604),6,outline=accent,width=3)
            stroke([(30,292),(47,292)],accent,1)
            for k in (34,43):
                stroke([(k,284),(k,289)])
        elif x==227:
            draw.rounded_rectangle((454,572,489,598),11,outline=accent,width=3)
            stroke([(232,299),(230,303),(238,299)],accent,1)
            stroke([(232,293),(240,293)],accent,1)
        else:
            draw.rounded_rectangle((822,578,858,604),5,outline=accent,width=3)
            stroke([(416,289),(416,285),(424,285),(424,289)],accent,1)
            stroke([(411,294),(420,297),(429,294)],accent,1)
        label(x+25,301,title,16,146,dim,"Bold")
        width = label(x,337,value,27,83,ok if x==227 and messages>=required else fg,"ExtraBold")
        label(x+width+6,337,tail,21,91,dim,"Regular")
    for x in range(0,600,10):
        stroke([(x,361),(x+6,361)],line,1)
    for x in (0,600):
        draw.ellipse((x*2-23,699,x*2+23,745),fill="#101116",outline=line,width=2)
    ready = available == "доступна сейчас"
    color = ok if ready else accent
    draw.ellipse((60,771,97,808),outline=color,width=4)
    if ready:
        stroke([(34,395),(38,399),(45,391)],color)
        note = "Можно выйти на смену"
    else:
        stroke([(39,388),(39,395),(44,398)],color)
        note = ("Смена идёт" if available=="смена идёт" else
                f"До полной ставки ещё {required-messages} сообщ." if used>=limit and messages<required else
                f"Следующая смена {available}")
    label(60,402,note,19,411,color)
    for i in range(27):
        stroke([(488+i*3,384),(488+i*3,405)],dim,1+(i%3==1))
    return jpeg(im)
