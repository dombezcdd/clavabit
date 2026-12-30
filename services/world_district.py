"""The same six plots in Telegram and the Mini App."""
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw
from services.flow_art import DARK, WHITE, GRAY, _font, _fit, flow_canvas, jpeg
from services.world_art import _flag, _number
from services.world import PROJECTS, STAGES

ASSETS = Path(__file__).resolve().parents[1] / "docs" / "world"
PLOTS = ((68,74),(209,73),(64,202),(409,75),(192,201),(401,201))


@lru_cache(maxsize=7)
def layer(name):
    with Image.open(ASSETS / (name + ".png")) as im:
        return im.convert("RGBA")


def district_card(c, postcard=False):
    im = Image.new("RGB", (1000, 815), DARK)
    im.paste(flow_canvas("8654E0", None).crop((0,0,1000,115)))
    draw = ImageDraw.Draw(im)
    flag = _flag(c["flag"], 78)
    im.paste(flag, (43,32), flag)
    title, font = _fit(c["capital"], 44, 535, "Bold", 22)
    draw.text((148,56), title, font=font, fill=WHITE, anchor="lm")
    draw.text((148,89), STAGES[c["stage"]-1], font=_font(22,"Bold"), fill="#beacff", anchor="lm")
    city = layer("district").copy()
    for i in c["built"]:
        city.alpha_composite(layer(f"slot-{i}"))
    im.paste(city.resize((1000,600), Image.Resampling.NEAREST), (0,115))
    label = f"Построено   {len(c['built'])} из 6"
    for i,(u,v) in enumerate(PLOTS):
        if postcard or i in c["built"]:
            continue
        x,y = round(u*1000/480),115+round(v*600/288)
        busy = c["pending"] and i == c["pending"]["id"]
        color = "#ffd589" if busy else WHITE
        draw.ellipse((x-25,y-25,x+25,y+25),fill=DARK,outline=color,width=3)
        draw.text((x,y-2),"…" if busy else str(i+1),font=_font(28,"Bold"),fill=color,anchor="mm")
        if busy:
            label = "Строится   ·   "+PROJECTS[i][0]
    if postcard:
        label = "На память   ·   "+PROJECTS[c["expo"]][0]
    draw.text((44,762), label, font=_font(29,"Bold"), fill=WHITE, anchor="lm")
    draw.text((952,762), "Clavabit World" if postcard else _number(c["cash"])+" крон", font=_font(28,"Bold"), fill=GRAY, anchor="rm")
    return jpeg(im)
