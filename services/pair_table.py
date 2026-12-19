"""Таблица действий пары для сообщения Telegram."""
from PIL import Image, ImageDraw
from services.flow_art import _fit, jpeg

BG = "#211b2c"
INK = "#fbf9ff"
LINE = "#423953"
BLUE = "#8ab5ff"


def table(names, duration, home, sparks, rows, expanded=True):
    height = 432 + (len(rows)*74+102 if expanded else 0)
    im = Image.new("RGB", (850, height), BG)
    d = ImageDraw.Draw(im)

    def label(x,y,text,size,width,fill=INK,face="Bold"):
        text, font = _fit(str(text),size,width,face,22)
        d.text((x,y),text,font=font,fill=fill,anchor="lm")

    def grid(y,n,h,split):
        d.rounded_rectangle((31,y,819,y+h*n),23,outline=LINE,width=2)
        d.line((split,y,split,y+h*n),fill=LINE,width=2)
        for i in range(1,n):
            d.line((31,y+i*h,819,y+i*h),fill=LINE,width=2)

    def token(x,y,i):
        palette = ["#fc96bd","#ff7991","#ffae70","#b9a2ff","#86d8ff","#ffe594","#ff9f87","#ffbadd","#83e7cd","#aabfff","#efa391"]
        col=palette[i%len(palette)]
        def poly(points,fill):
            d.polygon([(x+a,y+b) for a,b in points],fill)
        def disk(a,b,r,fill):
            d.ellipse((x+a-r,y+b-r,x+a+r,y+b+r),fill)
        if i==11:
            poly([(-13,-3),(13,-3),(13,15),(-13,15)],"#ffba64")
            poly([(-19,-1),(0,-18),(19,-1)],"#ff775e")
            poly([(-4,4),(4,4),(4,15),(-4,15)],"#82453d")
        elif i==0:
            for a in (-12,12):
                disk(a,-10,8,"#f1a162")
                disk(a,-10,4,"#9f563d")
            disk(0,1,16,"#ffc287")
            for a in (-6,6):
                disk(a,-2,2,BG)
            disk(0,6,7,"#ffebc3")
            disk(0,4,3,"#693d42")
        elif i==1:
            disk(-8,-5,10,col)
            disk(8,-5,10,col)
            poly([(-17,-1),(17,-1),(0,17)],col)
            disk(-10,-8,3,"#ffd7ef")
        elif i==2:
            disk(0,0,17,col)
            disk(12,-11,8,BG)
            disk(16,0,6,BG)
            for a,b in [(-7,-6),(-3,6),(4,-2)]:
                disk(a,b,3,"#88482d")
        elif i in (3,7,9):
            for j in range(5):
                a=-12+6*j
                d.rounded_rectangle((x+a-2,y-17+abs(2-j)*3,x+a+2,y+7),2,fill=col)
            disk(0,4,13,col)
            d.line((x-10,y+6,x-19,y-3),fill=col,width=6)
        elif i==6:
            disk(0,0,16,col)
            poly([(-4,-13),(2,-22),(13,-19),(6,-13)],"#86e2af")
        elif i==8:
            for a,c in [(-7,col),(7,"#cdbaff")]:
                d.ellipse((x+a-11,y-11,x+a+11,y+11),outline=c,width=6)
        elif i==10:
            poly([(1,-19),(-14,4),(-2,4),(-6,20),(15,-4),(3,-4),(9,-19)],col)
        else:
            poly([(0,-19),(6,-6),(19,0),(6,6),(0,19),(-6,6),(-19,0),(-6,-6)],col)
            disk(0,0,4,INK)

    label(35,47,"Моя пара",37,500,INK,"ExtraBold")
    label(655,47,"clavabit",29,158,"#c9b4ff")
    label(36,105,names,33,778,"#f1b3d5")
    grid(154,3,80,442)
    for i,(name,value) in enumerate([("Вместе",duration),("Искры",sparks),("Дом",home)]):
        y=194+80*i
        token(75,y,[8,5,11][i])
        label(115,y,name,32,308,BLUE)
        label(470,y,value,32,322,INK,"Regular")
    if expanded:
        label(36,454,"Обнимашки, поцелуи и остальное",36,775,INK,"ExtraBold")
        grid(503,len(rows),74,654)
        for i,(key,n) in enumerate(rows.items()):
            y=540+i*74
            token(76,y,i)
            label(117,y,key,32,514)
            label(685,y,n,33,115)
    return jpeg(im)
