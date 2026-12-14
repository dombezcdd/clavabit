"""Два пейзажа Flow и две рамки. Один набор на сезон, без сетевых запросов."""
from functools import lru_cache
import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageChops

DARK = (13,16,23)
PALETTES = [
    ((101,246,219),(255,145,116),(166,129,255)),
    ((163,180,255),(254,128,168),(127,180,255)),
    ((113,229,255),(255,176,99),(248,146,224)),
    ((193,149,255),(255,111,132),(104,230,242)),
]


def mix(a, b, t):
    return tuple(round(i+(j-i)*t) for i,j in zip(a,b))


def star(draw,x,y,r,tone):
    draw.polygon([(x,y-r),(x+r*.23,y-r*.22),(x+r*.82,y),(x+r*.23,y+r*.22),
                  (x,y+r),(x-r*.23,y+r*.22),(x-r*.82,y),(x-r*.23,y-r*.22)],fill=tone)


@lru_cache(maxsize=4)
def cover(season, level):
    rng = random.Random(season*101+level)
    ice, sun, lilac = PALETTES[(season-693)%4]
    polar = level == 5
    sky = Image.new("RGB",(1000,460),DARK)
    d = ImageDraw.Draw(sky)
    horizon = 298
    for y in range(horizon):
        t = y/horizon
        tone = mix((13,14,47), (56,68,141) if polar else (94,48,144), min(1,1.9*t))
        tone = mix(tone,ice if polar else sun,t**3)
        d.line((0,y,999,y),fill=tone)
    if polar:
        glow = Image.new("RGB",sky.size)
        g = ImageDraw.Draw(glow)
        phase = rng.random()*2
        for x in range(310,1000):
            y = int(185+46*math.sin(x/69+phase)+25*math.cos(x/37) - (x-630)*.24)
            hue = mix(ice,lilac,.45+.45*math.sin(x/43))
            g.line((x,y,x+16,y-rng.randint(35,120)),fill=mix((0,0,0),hue,rng.uniform(.14,.55)))
            g.line((x,y,x+5,y-18),fill=mix((0,0,0),hue,.69))
        sky = ImageChops.add(sky,glow.filter(ImageFilter.GaussianBlur(9)))
        d = ImageDraw.Draw(sky)
    for _ in range(74):
        x,y = rng.randrange(338,1000),rng.randrange(10,210)
        r = rng.choice([1,1,1,1,2,3])
        star(d,x,y,r,(190,220,250))
    cx = rng.randrange(762,860)
    if polar:
        d.ellipse((cx-26,123,cx+26,175),fill="#edffff")
        for idx,tone in enumerate(["#465698","#28376c","#141e40"]):
            line = [(300,310)]
            for x in range(300,1060,36):
                y = 247+idx*24 + rng.randint(-38,14)+22*math.sin(x/59+idx)
                line.append((x,int(y)))
            d.polygon(line+[(1050,320),(300,320)],fill=tone)
            if not idx:
                for a,b in zip(line[1:],line[2:]):
                    if a[1]<b[1]:
                        d.polygon([a,b,(a[0]+7,a[1]+24)],fill="#869dd1")
    else:
        for i in range(-80,81):
            if i>0 and i%10<1+i//21:
                continue
            half = math.sqrt(80**2-i*i)
            d.line((cx-half,192+i,cx+half,192+i),fill=mix((255,235,168),sun,(i+80)/160))
        for layer,tone in enumerate(["#553477","#271e51","#14162e"]):
            x = 340
            while x<1000:
                w = rng.randint(13,40)
                h = rng.randint(25,142)-layer*9
                if abs(x-cx)<60:
                    h = rng.randint(25,62)
                y = horizon-h
                d.rectangle((x,y,x+w,horizon),fill=tone)
                if h>90:
                    d.line((x+w//2,y,x+w//2,y-21),fill=tone,width=2)
                    d.line((x,y,x+1,horizon),fill=lilac)
                for k in range(9):
                    a,b = x+rng.randrange(3,w-3),rng.randrange(y+2,horizon)
                    d.line((a,b,a+2,b),fill=rng.choice([lilac,sun,tone,tone]))
                x += w+rng.randrange(1,7)
    lake = sky.crop((0,136,1000,298)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    lake = Image.blend(Image.new("RGB",lake.size,DARK),lake.filter(ImageFilter.GaussianBlur(2)),.55)
    sky.paste(lake,(0,horizon))
    for _ in range(104):
        x,y = rng.randrange(475,1000),rng.randrange(300,398)
        d.line((x,y,x+rng.randint(2,35),y),fill=mix(DARK,ice if polar else sun,rng.uniform(.09,.58)))
    left = Image.new("L",(1000,1))
    left.putdata([round(255*min(1,max(0,(x-280)/440))**1.5) for x in range(1000)])
    bottom = Image.new("L",(1,460))
    bottom.putdata([round(255*min(1,max(0,(414-y)/90))) for y in range(460)])
    mask = ImageChops.multiply(left.resize(sky.size),bottom.resize(sky.size))
    return Image.composite(sky,Image.new("RGB",sky.size,DARK),mask)


@lru_cache(maxsize=6)
def border(season,level):
    ice,sun,lilac = PALETTES[(season-693)%4]
    im = Image.new("RGBA",(800,800))
    d = ImageDraw.Draw(im)
    if level == 10:
        d.ellipse((128,128,672,672),outline=ice,width=14)
        d.arc((109,109,691,691),101,248,fill=lilac,width=7)
        d.arc((109,109,691,691),280,400,fill=lilac,width=7)
        orbit = Image.new("RGBA",im.size)
        o = ImageDraw.Draw(orbit)
        o.arc((29,300,771,500),-45,225,fill="#eefbff",width=10)
        o.arc((29,300,771,500),45,160,fill=lilac,width=9)
        im = Image.alpha_composite(im,orbit.rotate(24,resample=Image.Resampling.BICUBIC))
        d = ImageDraw.Draw(im)
        star(d,604,191,70,"#ffffff")
        star(d,679,129,32,ice)
        d.ellipse((173,606,210,643),fill=lilac)
    else:
        gold = "#ffd890"
        d.ellipse((119,119,681,681),outline=gold,width=13)
        d.ellipse((135,135,665,665),outline="#bf7647",width=9)
        for side in (-1,1):
            for i in range(5):
                x,y = 400+side*(170+i*33),649-29*i-i*i*6
                d.polygon([(x,y),(x+side*54,y-17),(x+side*69,y-52),(x+side*24,y-36)],fill=gold)
        d.polygon([(277,57),(345,103),(400,20),(455,103),(523,57),(490,153),(310,153)],
                  fill=gold,outline="#8b503b",width=5)
        d.polygon([(365,106),(400,50),(435,106),(400,145)],fill=lilac)
        d.polygon([(365,106),(400,50),(400,109)],fill="#fff2e6")
        star(d,400,673,51,gold)
        star(d,400,673,29,sun)
    # Оттенок и положение мелких камней отличают выпуски даже при повторе палитры.
    rng = random.Random(season * 31 + level)
    for i in range(3):
        angle = math.radians(175 + i*11 + rng.uniform(-3,3))
        x,y = 400+295*math.cos(angle),400+295*math.sin(angle)
        r = rng.randrange(8,15)
        tone = mix(ice if level==10 else sun, lilac, rng.random())
        d.ellipse((x-r,y-r,x+r,y+r),fill=tone,outline="#fff9ee",width=3)
    return im.resize((200,200), Image.Resampling.LANCZOS)
