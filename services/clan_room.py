"""Six positions in a shared pixel-art clubhouse."""
from PIL import Image,ImageDraw
from services.flow_art import jpeg,_font,_fit

ITEMS=(("Диван",120),("Аркадный автомат",180),("Монстера",55),("Книжный шкаф",110),
       ("Торшер",60),("Телевизор",160),("Столик",80),("Аквариум",145))


def render(name,stock,layout):
    art=Image.new("RGB",(300,174),"#55486a")
    d=ImageDraw.Draw(art)
    dark="#211e34"
    def box(x,y,w,h,fill,edge=None):
        d.rectangle((x,y,x+w-1,y+h-1),fill,outline=edge)
    def oval(x,y,w,h,color):
        d.ellipse((x,y,x+w,y+h),fill=color)
    for x in range(0,300,15):
        box(x,0,1,62,"#625374")
    box(0,58,300,5,dark)
    for y in range(63,174,10):
        box(0,y,300,10,"#ad775e" if y%20==3 else "#b98365")
        for x in range((y%20)*3,300,65):
            box(x,y,1,10,"#92624f")
        box(0,y+9,300,1,"#996853")
    for x in (20,224):
        box(x,5,56,47,dark)
        box(x+3,8,50,40,"#9f95d5")
        oval(x+30,12,10,10,"#fff3c9")
        for i in range(10):
            h=(i*17)%19+6
            box(x+3+i*5,48-h,5,h,"#3d4266")
            box(x+4+i*5,50-h,2,2,"#f7be87")
        box(x+26,7,3,41,dark)
        box(x+1,27,54,2,dark)
        box(x-3,49,62,4,"#d4a47d",dark)
    box(114,10,72,37,"#deb888",dark)
    box(117,13,66,31,"#27213f")
    for x in (131,143,155):
        d.polygon([(x,37),(x+9,20),(x+16,20),(x+7,37)],fill="#bca8fa")
    box(15,86,270,82,"#754459",dark)
    box(18,89,264,76,"#98536a","#f1bc8a")
    box(21,92,258,70,"#823e5e","#f1bc8a")
    placed={v:k for k,v in layout.items() if v}
    for n in range(1,7):
        x,y=51+(n-1)%3*99,96+(n-1)//3*62
        i=placed.get(n)
        oval(x-31,y-9,62,12,"#60384a")
        if i==0:
            box(x-30,y-31,60,28,"#56428d",dark)
            for a in (-27,0):
                box(x+a,y-28,27,15,"#9d81d8",dark)
                box(x+a,y-13,27,7,"#bfa3f1",dark)
            for a in (-34,26):box(x+a,y-20,9,18,"#8467b9",dark)
            box(x-23,y-24,11,11,"#efaa78",dark)
        elif i==1:
            box(x-16,y-51,32,50,"#50426f",dark)
            box(x-13,y-48,26,6,"#ef9972",dark)
            box(x-13,y-40,26,20,dark)
            for a in range(4):box(x-10+a*6,y-36,4,4,"#81dece")
            box(x-4,y-24,8,2,"#ffca73")
            box(x-18,y-19,36,6,"#ab8ae2",dark)
            box(x-10,y-21,3,4,"#e95350")
            box(x-4,y-10,8,6,dark)
        elif i==2:
            box(x-2,y-42,4,31,"#244642")
            for a,b in [(-14,38),(-3,48),(-20,28),(1,34),(0,23)]:
                oval(x+a,y-b,18,14,"#234748")
                oval(x+a+1,y-b,14,10,"#6dc598")
            box(x-10,y-15,20,15,"#c96950",dark)
            box(x-12,y-17,24,5,"#f2a76e",dark)
        elif i==3:
            box(x-21,y-52,42,52,"#edb380",dark)
            for b in (49,33,17):
                box(x-18,y-b,36,13,"#563d41")
                for a in range(7):
                    box(x-17+a*5,y-b+2+a%4,4,11-a%4,["#dd7864","#90cabe","#f3c691","#968ad3"][a%4])
        elif i==4:
            box(x-2,y-42,4,42,dark)
            box(x-12,y-3,24,4,dark)
            d.polygon([(x-9,y-50),(x+9,y-50),(x+16,y-32),(x-16,y-32)],fill="#ffdd95",outline=dark)
            box(x-12,y-35,25,2,"#dd8953")
        elif i==5:
            box(x-28,y-16,56,15,"#cf845f",dark)
            box(x-25,y-11,50,7,"#674342")
            box(x-24,y-47,48,31,dark)
            box(x-21,y-44,42,24,"#877ad3")
            oval(x+5,y-42,11,11,"#fada99")
            d.polygon([(x-21,y-20),(x-8,y-36),(x+4,y-25),(x+12,y-31),(x+20,y-20)],fill="#373666")
        elif i==6:
            for a in (-20,16):box(x+a,y-13,4,13,dark)
            box(x-25,y-20,50,12,"#f3bf83",dark)
            box(x-16,y-19,14,6,"#7769bb",dark)
            box(x+7,y-23,7,8,"#fff2be",dark)
        elif i==7:
            box(x-25,y-41,50,41,dark)
            box(x-22,y-36,44,24,"#408da6")
            box(x-22,y-36,44,3,"#94dccc")
            for a,b in [(-14,-29),(4,-22),(-6,-18)]:
                oval(x+a,y+b,7,4,"#ffbe77")
            box(x-21,y-8,42,6,"#be815e")
        else:
            box(x-5,y-6,11,2,"#ffdfb6")
            box(x-1,y-10,3,11,"#ffdfb6")
    im=Image.new("RGB",(1200,820),"#14131e")
    im.paste(art.resize((1200,696),Image.Resampling.NEAREST),(0,124))
    d=ImageDraw.Draw(im)
    t,font=_fit("Штаб · "+name,46,690,"ExtraBold",24)
    d.text((40,60),t,font=font,anchor="lm",fill="white")
    d.text((1160,60),f"Материалы · {stock}",font=_font(31,"Bold"),anchor="rm",fill="#ccbaff")
    for n in range(6):
        x,y=4*(51+n%3*99),124+4*(96+n//3*62)
        d.rounded_rectangle((x-21,y-5,x+21,y+35),12,fill=dark)
        d.text((x,y+14),str(n+1),font=_font(26,"Bold"),anchor="mm",fill="white")
    return jpeg(im)
