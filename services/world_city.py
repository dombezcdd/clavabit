"""Municipal projects, partner stations and collectible exhibition cards."""
from collections import Counter
from services.world import DAY, PROJECTS, _require, _num, _get

STATION = 8000
VIEWS = ("rail", "expo", "album", "projects", "exhibit", "postcard")
ACTIONS = ("station", "ride", "publish", "poll", "support")
STORIES = (
    "Вечером здесь собираются у фонтана. На бортике уже вырезали название города.",
    "В школьном музее хранится первый план столицы. На нём ещё нет моста.",
    "С холма видны огни обоих берегов. Первой зажглась часовая башня.",
    "У больницы разбили сад. Саженцы привезли жители соседних улиц.",
    "Во дворе начали показывать кино. Экраном служит белая стена дома.",
    "От водозабора к реке ведёт тропа. На рассвете здесь видно цапель.",
)


def connected(a, b):
    return bool(a and b and a["mode"] == b["mode"] and
                all(x.get("station") and y["id"] in x["allies"] and y["id"] not in x["closed"]
                    for x, y in ((a,b),(b,a))))


def available(c):
    return [i for i in range(len(PROJECTS)) if i not in c["built"]
            and i != (c.get("pending") or {}).get("id")]


def price(c, idx):
    base = PROJECTS[idx][1]
    return base * 4 // 5 if c.get("priority") == idx else base


def settle(s, now):
    for c in s["countries"].values():
        poll = c.get("poll")
        if not poll or now < poll["end"]:
            continue
        options = available(c)
        votes = Counter(i for user, i in poll["votes"].items()
                        if i in options and s["members"].get(user, {}).get("country") == c["id"])
        # Tie goes to the less expensive project. No votes means no discount.
        winner = min(votes, key=lambda i: (-votes[i], PROJECTS[i][1], i), default=None)
        if winner is not None:
            c["priority"] = winner
        c["result"] = {"winner":winner, "votes":sum(votes.values()), "at":poll["end"]}
        del c["poll"]


def act(s, uid, op, args, now):
    m = s["members"][str(uid)]
    c = _get(s, m["country"])
    if op == "support":
        poll = c.get("poll")
        _require(poll and now < poll["end"], "Голосование закрыто.")
        i = _num(args.get("id"), 0, len(PROJECTS)-1)
        _require(i in available(c), "Этот проект уже запущен.")
        _require(str(uid) not in poll["votes"], "Ты уже проголосовал.")
        poll["votes"][str(uid)] = i
        return "Голос принят · " + PROJECTS[i][0]
    if op == "ride":
        dest = _get(s, args.get("id"))
        _require(connected(c, dest), "Прямого поезда сейчас нет.")
        i = dest.get("expo")
        _require(i is not None, "В городе ещё нет выставки.")
        key = f"{dest['id']}.{i}"
        album = m.setdefault("album", {})
        _require(key not in album, "Такая открытка уже в альбоме.")
        album[key] = {k:dest[k] for k in ("capital","name","flag","stage","built","expo")}
        dest["visits"] = dest.get("visits", 0) + 1
        return f"Поезд прибыл в {dest['capital']}. В альбоме новая открытка!"
    _require(c["president"] == uid or c["roles"].get(str(uid)) == "mayor",
             "Решение принимают президент и мэр.")
    if op == "station":
        _require(not c.get("station"), "Вокзал уже работает.")
        _require(c["cash"] >= STATION, "В казне не хватает крон.")
        c["cash"] -= STATION
        c["station"] = True
        return "Вокзал открыт. Поезда ходят между вокзалами союзников."
    if op == "publish":
        i = _num(args.get("id"), 0, len(PROJECTS)-1)
        _require(i in c["built"], "Сначала закончи стройку.")
        _require(i != c.get("expo"), "Этот район уже на выставке.")
        c.update(expo=i, exhibited=now)
        return "Выставка открыта · " + PROJECTS[i][0]
    _require(op == "poll" and not c.get("poll") and now >= c.get("poll_again",0),
             "Новое голосование пока недоступно.")
    _require(c.get("priority") is None, "Сначала запусти проект, выбранный жителями.")
    _require(len(available(c)) >= 2, "Для выбора нужны хотя бы два проекта.")
    c.update(poll={"end":now+DAY,"votes":{}}, poll_again=now+7*DAY)
    return "Открыто голосование на сутки."


def screen(s, uid, view, arg, now):
    from services.world_panel import _button as b, _link as link, _page, _arrows, _wait
    m = s["members"][str(uid)]
    c = _get(s, m["country"])
    manager = c["president"] == uid or c["roles"].get(str(uid)) == "mayor"
    rows, art = [], None
    if view == "projects":
        lines = ["🗳 Следующий проект", "Голосование раз в неделю на сутки. У каждого гражданина один голос.",
                 "Победитель получает скидку 20% на стройку. При равенстве проходит более дешёвый проект. Учитываются голоса оставшихся жителей за свободные участки."]
        poll = c.get("poll")
        if c.get("priority") is not None:
            i = c["priority"]
            lines.append(f"Выбор жителей · {PROJECTS[i][0]} за {price(c,i)} крон")
        if poll:
            lines += ["", "Осталось · "+_wait(poll["end"]-now)]
            for i in available(c):
                lines.append(f"{PROJECTS[i][0]} · {PROJECTS[i][1]*4//5} крон со скидкой")
                if str(uid) not in poll["votes"]:
                    rows.append([b(PROJECTS[i][0],"support",id=i)])
            if str(uid) in poll["votes"]:
                lines.append("Твой голос · "+PROJECTS[poll["votes"][str(uid)]][0])
        elif c.get("priority") is not None:
            lines.append("Сначала запусти проект, выбранный жителями.")
        elif len(available(c)) < 2:
            lines.append("Для выбора нужны хотя бы два свободных участка.")
        elif c.get("poll_again",0)>now:
            lines.append("Следующее голосование через "+_wait(c["poll_again"]-now))
        elif manager:
            rows.append([b("Начать голосование","poll")])
        else:
            lines.append("Начать голосование может президент или мэр.")
        rows.append([link("Стройки","city")])
    elif view == "album":
        cards = list(reversed(list(m.get("album",{}).values())))
        lines = [f"💌 Открытки · {len(cards)}", "Садись на поезд к союзникам, чтобы пополнить коллекцию."]
        part, page, last = _page(cards,arg)
        for i, card in enumerate(part):
            rows.append([link(card["capital"]+" · "+PROJECTS[card["expo"]][0],"postcard",len(cards)-1-page*5-i)])
        _arrows(rows,view,page,last)
    elif view in ("exhibit","postcard"):
        cards = list(m.get("album",{}).values())
        d = (cards[arg] if arg < len(cards) else {}) if view=="postcard" else s["countries"].get(str(arg),{})
        if d.get("expo") is None:
            lines = ["Экспозиция недоступна."]
        else:
            i = d["expo"]
            lines = [d["capital"]+" · "+PROJECTS[i][0], d["name"], "", STORIES[i]]
            art = ("postcard",d)
            if view=="exhibit":
                if connected(c,d):
                    if f"{arg}.{i}" not in m.get("album",{}):
                        rows.append([b("🚆 Поехать за открыткой","ride",id=arg)])
                    else:
                        lines.append("Открытка уже в альбоме.")
                elif d != c:
                    lines.append("Для поездки нужны союз и вокзалы в обеих столицах.")
    else:
        rail = view=="rail"
        lines = ["🚆 Железные дороги" if rail else "🏛 Выставки городов"]
        if rail:
            lines += ["У союзников с двумя вокзалами открывается прямой маршрут. Поездки бесплатны.",
                      "Вокзал открыт" if c.get("station") else "Вокзал · 8 000 крон из казны"]
            if manager and not c.get("station"):
                rows.append([b("Построить вокзал","station")])
            rows.append([link("Дипломатия","diplomacy")])
        else:
            lines.append(f"Собрано открыток гостями · {c.get('visits',0)}")
            if manager:
                lines.append("Выбери готовый объект для выставки." if c["built"] else "Сначала построй первый объект.")
                for i in c["built"]:
                    if i != c.get("expo"):
                        rows.append([b("Выставить · "+PROJECTS[i][0],"publish",id=i)])
        items = [d for d in s["countries"].values() if d["mode"]==c["mode"] and
                 (d["id"] in c["allies"] if rail else d.get("expo") is not None)]
        part,page,last = _page(items,arg)
        if not items:
            lines.append("Пока нет союзников." if rail else "Здесь появятся первые выставки.")
        for d in part:
            if rail:
                status = "рейс открыт" if connected(c,d) else "ожидаем вокзал"
                lines.append(f"{c['capital']} → {d['capital']} · {status}")
            if d.get("expo") is not None:
                rows.append([link(d["capital"]+" · "+PROJECTS[d["expo"]][0],"exhibit",d["id"])])
        _arrows(rows,view,page,last)
    rows.append([link("Вокзал","rail"),link("Выставки","expo"),link("Альбом","album")])
    return lines,rows,art
