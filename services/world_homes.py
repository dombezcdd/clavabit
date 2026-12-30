"""Personal plots. A positive number is the lot, 0 is storage, -1 is unowned."""
from services.world import _num, _require

CATALOG = (
    ("Дача", 3500), ("Шале", 6500), ("Таунхаус", 9800), ("Вилла", 16000),
    ("Яблоневый сад", 1200), ("Пруд", 1800), ("Беседка", 2400), ("Теплица", 2900),
)
EMPTY = (-1,) * len(CATALOG)


def description(m, args):
    item = _num(args.get("item"), 0, len(CATALOG)-1)
    target = _num(args.get("slot"), 0, 6)
    plan = m.get("plot", EMPTY)
    old = plan[item]
    name, cost = CATALOG[item]
    _require(target != old, "Объект уже на месте.")
    if not target:
        _require(old > 0, "Сначала поставь объект на участок.")
        return f"Убрать «{name}» на склад? Вернуть на участок можно бесплатно."
    if old < 0:
        _require(target not in plan, "Здесь уже есть постройка. Выбери свободное место.")
        _require(m["cash"] >= cost, "Не хватает личных крон. Пройди смену в городе.")
        return f"Купить «{name}» за {cost} личных крон и поставить на место №{target}?"
    if target in plan:
        other = CATALOG[plan.index(target)][0]
        if old:
            return f"Поменять местами «{name}» и «{other}»?"
        return f"Поставить «{name}» на место №{target}? «{other}» отправится на склад."
    return f"Поставить «{name}» на место №{target}? Перенос бесплатный."


def place(m, args):
    description(m, args)
    plan = m.setdefault("plot", list(EMPTY))
    i, target = args["item"], args["slot"]
    name, cost = CATALOG[i]
    if plan[i] < 0:
        m["cash"] -= cost
    elif target and target in plan:
        plan[plan.index(target)] = plan[i]
    plan[i] = target
    return f"{name} · " + (f"место №{target}" if target else "на складе")


def screen(m, view, arg, private):
    from services.world_panel import _button, _link, _fmt
    plan = m.get("plot", EMPTY)
    rows = []
    lines = ["🏡 Мой участок", "Выбери дом или украшение, затем место на карте. Каждый объект можно купить один раз."]
    if private:
        lines.append("На счёте · "+_fmt(m["cash"])+" крон")
    if view == "lot" and 0 <= arg < len(CATALOG):
        name, price = CATALOG[arg]
        owned = plan[arg] >= 0
        lines = [name, "Перенос бесплатный. Можно поменять постройки местами." if owned else
                 f"Цена · {_fmt(price)} личных крон. Выбери свободное место."]
        choices = []
        for n in range(1,7):
            if n == plan[arg] or (not owned and n in plan):
                continue
            label = CATALOG[plan.index(n)][0] if n in plan else "Свободно"
            choices.append(_button(f"{n} · {label}", "place", item=arg, slot=n))
        rows.extend(choices[k:k+2] for k in range(0,len(choices),2))
        if not choices:
            lines.append("Участок заполнен. Убери любой объект на склад.")
        if plan[arg] > 0:
            rows.append([_button("На склад","place",item=arg,slot=0)])
        rows.append([_link("К участку","plot")])
    else:
        for i,(name,price) in enumerate(CATALOG):
            if i%2 == 0:
                rows.append([])
            status = _fmt(price)+" кр." if plan[i]<0 else (f"№{plan[i]}" if plan[i] else "склад")
            rows[-1].append(_link(name+" · "+status,"lot",i))
        rows.append([_link("Работа в городе","jobs")])
    return lines,rows,("plot",plan)


def plot_card(plan):
    from PIL import Image, ImageDraw
    from services.flow_art import DARK, WHITE, _font, jpeg
    from services.world_district import layer
    sheet = layer("homes")
    im = Image.new("RGB",(960,600),DARK)
    draw = ImageDraw.Draw(im)
    draw.text((34,45),"Мой участок",font=_font(36,"Bold"),fill=WHITE,anchor="lm")
    draw.text((926,45),f"Занято   {sum(v>0 for v in plan)} / 6",font=_font(24,"Bold"),fill="#bfafff",anchor="rm")
    for n in range(1,7):
        x,y = (n-1)%3*320, 90+(n-1)//3*240
        i = plan.index(n)+1 if n in plan else 0
        tile = sheet.crop((80*i,0,80*i+80,60))
        im.paste(tile.resize((320,240),Image.Resampling.NEAREST),(x,y))
        draw.rounded_rectangle((x+10,y+10,x+49,y+49),10,fill=DARK)
        draw.text((x+30,y+28),str(n),font=_font(23,"Bold"),fill=WHITE,anchor="mm")
    return jpeg(im)
