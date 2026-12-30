"""Clan cards, 760 by 440. All layout coordinates are in logical pixels."""
from io import BytesIO
from random import Random
from functools import lru_cache
from PIL import Image,ImageDraw,ImageOps
from services.flow_art import _fit,jpeg
from services.clan_cards import MODES

@lru_cache(maxsize=2)
def scenery(style):
    sky=Image.new("RGB",(1520,440),"#b9acdd" if style==5 else "#f3d9aa")
    d=ImageDraw.Draw(sky)
    if style==3:
        d.ellipse((840,50,1090,300),fill="#dc704f")
        for color,points in [
          ("#9c9990",[(0,185),(246,104),(380,194),(630,62),(850,210),(946,178),(1040,218),(1278,94),(1520,230)]),
          ("#53646b",[(0,136),(266,246),(464,168),(760,278),(978,208),(1220,250),(1520,112)]),
          ("#293d45",[(0,178),(486,256),(880,304),(1102,252),(1520,174)])]:
            d.polygon(points+[(1520,440),(0,440)],fill=color)
        rng=Random(10)
        for x in range(0,1540,19):
            h=rng.randint(35,95)+abs(x-760)//12
            for y in (0,25,48):
                d.polygon([(x,332-h+y),(x-25,332-h+y+72),(x+25,332-h+y+72)],fill="#0e1920")
            d.rectangle((x-10,332-h+46,x+10,360),fill="#0e1920")
        return sky.crop((0,0,1520,332))
    d.ellipse((978,60,1230,312),fill="#fff2d6")
    rng=Random(15)
    for i,color in enumerate(("#83749f","#50466e","#252640")):
        x=0
        while x<1520:
            w=rng.randint(42,112)
            y=247+rng.randrange(106)+58*i-(rng.randrange(95) if x>870 else 0)
            d.rectangle((x,y,x+w,520),fill=color)
            d.rectangle((x+15,y-15,x+36,y),fill=color)
            for u in range(x+10,x+w-11,19):
                for v in range(y+12,440,23):
                    if rng.randrange(4)==1:
                        d.rectangle((u,v,u+9,v+6),fill=rng.choice(("#ffcdac","#a9a0d2")))
            x+=w
    ink="#191b30"
    for start,middle,end in ((16,334,84),(42,412,106),(-104,250,64),(192,400,158)):
        d.line([(round(1310*t/200),round(start*(1-t/200)**2+2*middle*(1-t/200)*t/200+end*(t/200)**2)) for t in range(201)]+[(1530,end-74)],fill=ink,width=4)
    d.line((1310,30,1317,440),fill=ink,width=16)
    for y in (68,108,160,270):
        d.line((1265,y,1350,y),fill=ink,width=7)
    return sky


def render(info):
    style=info["style"]
    bg={1:"#101118",3:"#0e1920",4:"#12121a",5:"#111523"}[style]
    im=Image.new("RGB",(1520,880),bg)
    d=ImageDraw.Draw(im)
    white,grey,accent="#f6f7fb","#b2b4c6","#fbe2ae" if style==3 else "#bfafff"
    def label(x,y,s,size,width,color=white,weight="Bold",anchor="lm"):
        t,f=_fit(str(s),size*2,width*2,weight,28)
        d.text((x*2,y*2),t,font=f,fill=color,anchor=anchor)
        return f.getlength(t)/2
    def photo(raw,box):
        x,y,w,h=box
        with Image.open(BytesIO(raw)) as src:
            im.paste(ImageOps.fit(src.convert("RGB"),(w*2,h*2)),(x*2,y*2))
    def logo(x,y,n,color):
        if info.get("logo"):
            photo(info["logo"],(x,y,n,n))
            return
        badge=Image.new("RGBA",(200,200))
        pen=ImageDraw.Draw(badge)
        pen.ellipse((32,22,174,166),fill=color)
        pen.polygon([(32,90),(174,90),(174,176),(132,155),(100,181),(68,155),(19,179)],fill=color)
        for a in (55,99):
            pen.ellipse((a,76,a+26,119),fill=(0,0,0,0))
        badge=badge.resize((n*2,n*2),Image.Resampling.LANCZOS)
        im.paste(badge,(2*x,2*y),badge)
    def bar(x,y,w):
        d.rounded_rectangle((x*2,y*2,(x+w)*2,y*2+16),6,fill="#36394a")
        width=round(w*2*info["progress"]/1000)
        if width:
            d.rounded_rectangle((x*2,y*2,x*2+width,y*2+16),6,fill=accent)
    tag=info.get("tag") or ""
    level=f'{info["level"]} уровень'
    progress=f'{info["progress"]} / 1 000' if info["level"]<10 else "Максимум"
    admission=MODES[info["admission"]]
    if style in (1,4):
        x=270 if style==4 else 40
        label(x,48,"///  clavabit",22,175,accent,"ExtraBold")
        label(720,48,admission,21,255,grey,"Regular","rm")
        if style==4:
            d.polygon([(90,0),(440,0),(440,562),(265,494),(90,562)],fill=accent)
            for a in (110,418):
                d.line((a,0,a,550),fill="#9582cb",width=4)
            logo(72,49,121,bg)
            label(132,201,tag or info["name"][:3].upper(),26,145,bg,"ExtraBold","mm")
            label(270,143,info["name"],70,446,white,"ExtraBold")
            label(270,203,"Глава · "+info["leader"],23,442,grey,"Regular")
        else:
            logo(38,88,103,accent)
            w=label(166,124,info["name"],61,410 if tag else 548,white,"ExtraBold")
            if tag:
                label(180+w,135,"["+tag+"]",22,120,accent)
            label(166,179,"Глава · "+info["leader"],22,538,grey,"Regular")
        label(x,248,level,24,195)
        label(720,248,progress,21,220,grey,"Regular","rm")
        bar(x,278,720-x)
    else:
        h=166 if style==3 else 220
        if info.get("cover"):
            photo(info["cover"],(0,0,760,h))
        else:
            im.paste(scenery(style),(0,0))
        y=193 if style==3 else 227
        logo(39,y,84,accent)
        w=label(137,y+21,info["name"],48,310 if tag else 400,white,"ExtraBold")
        if tag:
            label(148+w,y+26,"["+tag+"]",20,95,accent)
        label(138,y+64,"Глава · "+info["leader"],21,392,grey,"Regular")
        label(720,y+24,level,23,176,white,"Bold","rm")
        bar(560,y+55,160)
    d.line((80,654,1440,654),fill="#343642",width=2)
    for x,title,value in [(40,"Состав",f'{info["size"]} / {info["limit"]}'),(272,"За неделю",f'{info["rank"]} место' if info["rank"] else "Нет очков"),(505,"Опыт",f'{info["xp"]:,}'.replace(","," ")) if style in (1,4) else (505,"Приём",admission)]:
        label(x,360,title,21,206,grey,"Regular")
        label(x,400,value,28,219)
    return jpeg(im.resize((1140,660),Image.Resampling.LANCZOS))
