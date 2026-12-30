"""Чистое представление World. Кнопки содержат команды, не Telegram callback_data."""
import time

from services.world import JOBS, PRICE, PROJECTS, ROLES, STAGES
from services.world_events import ranking
from services import world_city
from services.world_story import CHAPTERS, FIELDS, NAMES, cost, day, headlines

MODES = {"peace": "Песочница", "pvp": "PvP"}
RESOURCES = ("золото", "древесина", "газ", "нефть", "медь")
QUESTIONS = (
    ("Показания трёх датчиков 220, 0 и 220 В. На какой линии нет питания?",
     ("Первая", "Вторая", "Третья")),
    ("Что улучшит качество воздуха в жилом районе?", ("Сквер", "Парковка", "Склад")),
    ("В квартале 3 дома по 4 подъезда. Сколько входов отметить на плане?", ("7", "9", "12")),
)
TACTICS = ((2, 2, 2), (3, 3, 0), (0, 3, 3), (3, 0, 3))


def _fmt(n):
    return f"{n:,}".replace(",", " ")


def _trim(text, n):
    raw = text.encode("utf-16-le", "replace")
    if len(raw) > n * 2:
        return raw[:(n-1)*2].decode("utf-16-le", "ignore").rstrip() + "…"
    return text


def _button(text, action, **args):
    return _trim(text, 50), action, args


def _link(text, screen, n=0):
    return _button(text, "view", view=screen, arg=n)


def _page(items, number, length=5):
    last = max(0, (len(items)-1)//length)
    number = min(number, last)
    return items[number*length:(number+1)*length], number, last


def _arrows(rows, view, page, last):
    buttons = []
    if page:
        buttons.append(_link("‹ Назад", view, page-1))
    if page < last:
        buttons.append(_link("Дальше ›", view, page+1))
    if buttons:
        rows.append(buttons)


def _wait(seconds):
    m = (max(0, int(seconds)) + 59) // 60
    return (f"{m//60} ч " if m >= 60 else "") + f"{m%60} мин"


def _player(state, uid):
    name = state["members"].get(str(uid), {}).get("name") or "Игрок"
    clean = "".join(ch for ch in name if ch.isprintable() and ch not in "<>&—")
    return _trim(" ".join(clean.split()) or "Игрок", 24)


def _project_help(c, step):
    idx = CHAPTERS[step][1]
    title = PROJECTS[idx][0]
    if idx in c["built"]:
        return f"Объект «{title}» уже построен. Оба решения бесплатны."
    return f"Если построить «{title}», оба решения будут бесплатными."


def _story(rows, c, can_decide, now):
    story = c.get("story", {"step": 0, "log": []})
    step, log = story["step"], story["log"]
    person, _, title, body, *choices = CHAPTERS[step]
    lines = [f"🏮 Ночь фонарей · {step+1}/{len(CHAPTERS)}", f"{NAMES[person]} · {title}", ""]
    if len(log) > step:
        rec = log[step]
        _, result, _, key, _ = choices[rec["choice"]]
        lines.extend([result + ".", f"{FIELDS[key]} {rec['change']:+d} · расход {_fmt(rec['cost'])} крон"])
        if step + 1 == len(CHAPTERS):
            lines.append("Страна получила знак «Ночь фонарей».")
        elif rec["day"] >= day(now):
            lines.append("Следующее письмо откроется после полуночи по Москве.")
        elif can_decide:
            rows.append([_button("Следующее письмо", "next", step=step)])
        else:
            lines.append("Новое письмо может открыть президент или мэр.")
    else:
        lines.extend([body, "", _project_help(c, step), f"В казне {_fmt(c['cash'])} крон.", ""])
        for i, (name, _, _, key, effect) in enumerate(choices):
            price = cost(c, step, i)
            expense = f"{_fmt(price)} крон" if price else "бесплатно"
            lines.append(f"{name} · {FIELDS[key].lower()} {effect:+d} · {expense}")
            if can_decide and price <= c["cash"]:
                rows.append([_button(f"{name} · {expense}", "choose", step=step, choice=i)])
        if not can_decide:
            lines.append("\nРешение принимают президент и мэр.")
    rows.append([_link("Стройки", "city"), _link("Газета", "news")])
    return lines


def panel(state, uid, view="main", arg=0, *, owner=False, private=False, now=None):
    """Вернуть обычную подпись, строки кнопок и необязательное описание картинки."""
    now = int(time.time() if now is None else now)
    countries = state["countries"]
    members = state["members"]
    me = members.get(str(uid))
    own = countries.get(str(me["country"])) if me else None
    own_mode = own["mode"] if own else "peace"
    president = bool(own and own["president"] == uid)
    role = own["roles"].get(str(uid)) if own else None
    arg = arg if type(arg) is int and arg >= 0 else 0
    rows, lines, art = [], [], None
    if not own and view not in ("main", "peace", "pvp", "rank", "rankpvp", "rankpeace",
                                "country", "news", "found"):
        view = "main"
    if view in ("main", "peace", "pvp"):
        mode = own_mode if view == "main" else view
        group = sorted((c for c in countries.values() if c["mode"] == mode), key=lambda c: c["id"])
        current, page, last = _page(group, arg)
        art = ("map", mode, page)
        lines = [f"🌍 Карта мира · {MODES[mode]} · {page+1}/{last+1}", ""]
        if current:
            lines += [f"{c['id']} · {c['name']} · {c['capital']}" for c in current]
        else:
            lines.append("Здесь ещё нет стран. Можно основать первую.")
        if own:
            lines += ["", f"Твоя страна · {own['name']}"]
        if private and me:
            lines.append(f"Личный счёт · {_fmt(me['cash'])} крон")
        rows.append([_link("Песочница", "peace"), _link("PvP", "pvp")])
        buttons = [_link(c["name"], "country", c["id"]) for c in current]
        rows.extend(buttons[i:i+2] for i in range(0, len(buttons), 2))
        _arrows(rows, mode, page, last)
        if own:
            rows += [[_link("Моя страна", "country", own["id"]), _link("Город", "city")],
                     [_link("Работа", "jobs"), _link("Жители", "resident")],
                     [_link("Власть", "government"), _button("Паспорт", "profile")]]
        if not any(c["founder"] == uid for c in countries.values()):
            rows.append([_link("Как основать страну", "found")])
        rows += [[_link("Газета", "news"), _link("Рейтинг", "rank"+mode)],
                 [_button("Открыть Mini App", "open")]]
    elif view == "found":
        lines = ["🏳 Создание страны", "", f"Цена · {_fmt(PRICE)} славКоинов. Одна страна на игрока в чате.",
                 "В группе отправь команду со своими названиями.", "",
                 "создать страну Велария | Люмен | 1 | мир", "",
                 "Поля по порядку · страна, столица, флаг от 1 до 5, режим «мир» или «пвп».",
                 "Создатель станет президентом. Внутри города используется отдельная валюта, кроны."]
    elif view == "country":
        c = countries.get(str(arg)) if arg else own
        if not c:
            lines = ["Страна не найдена. Вернись на карту."]
        else:
            cid = c["id"]
            count = sum(m["country"] == cid for m in members.values())
            art = ("country", cid)
            lines = [f"🏛 {c['name']} · №{cid} · {MODES[c['mode']]}",
                     f"Столица · {c['capital']} · {STAGES[c['stage']-1]}",
                     f"Президент · {_player(state, c['president'])}", "",
                     f"Игроков {count} · виртуальных жителей {_fmt(c['npc'])}",
                     f"Счастье {c['happy']}% · экология {c['eco']}% · безопасность {100-c['crime']}%",
                     f"Казна {_fmt(c['cash'])} крон · налог {c['tax']}%",
                     f"Ресурс · {RESOURCES[c['resource']]}"]
            if c["mode"] == "pvp":
                lines.append(f"Престиж · {c.get('prestige', 0)}")
            if c.get("festival_badge"):
                lines.append("🏮 Ночь фонарей")
            if c == own:
                rows += [[_link("Город", "city"), _link("Работа", "jobs")],
                         [_link("Жители", "resident"), _link("Власть", "government")],
                         [_link("Дипломатия", "diplomacy"), _button("Паспорт", "profile")]]
            elif not own:
                rows.append([_button("Получить гражданство", "join", id=cid)])
            else:
                if c["mode"] == own_mode:
                    rows.append([_link("Дипломатия", "diplomacy", cid)])
                if president:
                    lines.append("Для переезда сначала передай полномочия.")
                elif cid in own["closed"] or own["id"] in c["closed"]:
                    lines.append("Граница закрыта.")
                else:
                    rows.append([_button("Сменить гражданство", "migrate", id=cid)])
            if owner and c != own and not c.get("election"):
                rows.append([_button("Начать выборы здесь", "election", id=cid)])
    elif view in ("plot","lot"):
        from services.world_homes import screen
        lines, rows, art = screen(me,view,arg,private)
    elif view in world_city.VIEWS:
        lines, rows, art = world_city.screen(state,uid,view,arg,now)
    elif view == "city":
        c = own
        lines = [f"🏙 {c['capital']} · {STAGES[c['stage']-1]}",
                 f"Казна {_fmt(c['cash'])} крон · объектов {len(c['built'])}/{len(PROJECTS)}",
                 f"Энергия {c['power']}% · вода {c['water']}% · экология {c['eco']}%",
                 f"Счастье {c['happy']}% · преступность {c['crime']}%", ""]
        if c.get("crisis"):
            key = c["crisis"]["kind"]
            lines.append(f"Перебой · {FIELDS[key]}. Помочь может любой житель бесплатно.")
            rows.append([_button("Устранить перебой", "repair")])
        allowed = president or role in ("mayor", "minister")
        pending = c["pending"]
        for idx, (title, price, sec, key, delta) in enumerate(PROJECTS):
            price = world_city.price(c, idx)
            if idx in c["built"]:
                lines.append(f"✓ {title}")
            elif pending and idx == pending["id"]:
                lines.append(f"⏳ {title} · осталось {max(0,pending['end']-now)} сек.")
            else:
                lines.append(f"{idx+1}. {title} · {FIELDS[key].lower()} +{delta} · {_fmt(price)} крон · {sec} сек.")
                if not pending and allowed and c["cash"] >= price:
                    rows.append([_button(f"Строить · {title} · {_fmt(price)}", "build", id=idx)])
        if not allowed:
            lines.append("\nПроект запускает президент, мэр или министр развития.")
        rows.append([_link("Обновить", "city"), _link("Жители", "resident")])
    elif view == "jobs":
        lines = ["💼 Работа в городе", f"Налог {own['tax']}% · обновление смен в 00:00 МСК", ""]
        for idx, (name, pay, _) in enumerate(JOBS):
            if idx in me["done"]:
                lines.append(f"✓ {name} · готово")
            else:
                lines.append(f"{name} · {_fmt(pay-pay*own['tax']//100)} крон на руки")
                rows.append([_link(name, "question", idx)])
        if private:
            lines += ["", f"Личный счёт · {_fmt(me['cash'])} крон"]
            if me["furnished"]:
                lines.append("Квартира обустроена.")
            elif me["cash"] >= 2500:
                rows.append([_button("Мебель · 2 500 крон", "house")])
            if not me["sent"] and me["cash"] >= 1000:
                rows.append([_button("Внести в казну 1 000 крон", "contribute")])
        else:
            lines += ["", "Квартира и личный счёт доступны в личке."]
    elif view == "question":
        if arg >= len(JOBS) or arg in me["done"]:
            lines = ["Выбери другую смену."]
        else:
            q, answers = QUESTIONS[arg]
            lines = [f"💼 {JOBS[arg][0]}", "", q]
            for i, answer in enumerate(answers):
                rows.append([_button(answer, "work", id=arg, answer=i)])
        rows.append([_link("Смены", "jobs")])
    elif view == "government":
        event = own["election"]
        lines = [f"🏛 Власть · {own['name']}", f"Президент · {_player(state, own['president'])}",
                 f"Налог на зарплату · {own['tax']}%", f"Флаг · {own['flag']+1}"]
        if event:
            lines.append(f"До конца выборов · {_wait(event['end']-now)}")
            rows.append([_link("Выборы", "ballot")])
        elif president or owner:
            rows.append([_button("Объявить выборы на сутки", "election")])
        if president or role == "finance":
            rows.append([_button(f"Налог {v}%", "tax", value=v) for v in (0, 5, 10)])
        if president:
            rows.append([_button(f"Флаг {v+1}", "flag", value=v) for v in range(5)])
        rows.append([_link("Кабинет", "cabinet"), _link("Дипломатия", "diplomacy")])
    elif view == "cabinet":
        lines = ["🏛 Кабинет", ""]
        for key, label in ROLES.items():
            who = next((u for u, r in own["roles"].items() if r == key), None)
            lines.append(label + " · " + (_player(state, who) if who else "вакансия"))
        if president or owner:
            lines.append("\nОтветь на сообщение нужного гражданина в группе.")
        if president:
            lines.extend(["назначить мэра", "назначить министра финансов", "назначить министра развития",
                          "снять министра", "передать страну"])
        if owner:
            lines.append(f"снять президента {own['id']}")
        rows.append([_link("Власть", "government")])
    elif view == "ballot":
        event = own["election"]
        if not event:
            lines = ["Выборы сейчас не проходят."]
        else:
            listed, page, last = _page(event["candidates"], arg, 6)
            voted = str(uid) in event["votes"]
            lines = ["🗳 " + ("Второй тур" if event["runoff"] else "Выборы президента"),
                     f"Осталось {_wait(event['end']-now)} · голосов {len(event['votes'])}",
                     "Твой голос учтён." if voted else "Выбери кандидата. Изменить голос нельзя.", ""]
            if not event["runoff"] and uid not in event["candidates"]:
                rows.append([_button("Выдвинуться", "candidate")])
            for i, who in enumerate(listed, page*6+1):
                name = f"{i}. {_player(state, who)}"
                lines.append(name)
                if not voted:
                    rows.append([_button("За · " + name, "vote", uid=who)])
            _arrows(rows, "ballot", page, last)
        rows.append([_link("Власть", "government")])
    elif view == "resident":
        lines = _story(rows, own, president or role == "mayor", now)
    elif view in ("tactics", "diplomacy", "offence", "defence"):
        c = countries.get(str(arg))
        can_attack = False
        if not c or c == own or own_mode != c["mode"]:
            lines = ["🌐 Дипломатия", "Выбери страну на карте и открой «Дипломатия».",
                     "Решения принимает президент."]
            rows.append([_link("Открыть карту", own_mode)])
            if president and own_mode == "pvp":
                rows.append([_link("Оборона", "defence", own["id"])])
        else:
            cid, oid = c["id"], own["id"]
            allied = cid in own["allies"]
            closed = cid in own["closed"] or oid in c["closed"]
            lines = [f"🌐 {own['name']} · {c['name']}",
                     f"Наш ресурс · {RESOURCES[own['resource']]}",
                     f"Их ресурс · {RESOURCES[c['resource']]}",
                     "Граница закрыта" if closed else "Союзники" if allied else "Нейтралитет"]
            if president:
                if not closed:
                    if not allied:
                        incoming = own.get("ally_in", {}).get(str(cid), 0) > now
                        sent = c.get("ally_in", {}).get(str(oid), 0) > now
                        if sent:
                            lines.append("Союз предложен, ждём ответа.")
                        else:
                            rows.append([_button("Принять союз" if incoming else "Предложить союз", "ally", id=cid)])
                    elif c["resource"] == own["resource"]:
                        lines.append("Для обмена нужен другой ресурс.")
                    else:
                        ready = max(c.get("trade_at", 0), own.get("trade_at", 0))
                        if ready > now:
                            lines.append("Обмен через " + _wait(ready-now))
                        elif c.get("trade_in", {}).get(str(oid), 0) > now:
                            lines.append("Обмен предложен, ждём ответа.")
                        else:
                            incoming = own.get("trade_in", {}).get(str(cid), 0) > now
                            rows.append([_button("Принять обмен" if incoming else "Предложить обмен", "trade", id=cid)])
                if cid in own["closed"]:
                    rows.append([_button("Открыть границу", "border", id=cid)])
                elif not closed:
                    lines.append("Закрытие отменяет союз и останавливает обмен и переезд.")
                    rows.append([_button("Закрыть границу", "border", id=cid)])
                if own_mode == "pvp":
                    ready = max(own.get("raid_at", 0), c.get("protected_until", 0))
                    if not allied and ready > now:
                        lines.append("Поход через " + _wait(ready-now))
                    can_attack = not allied and ready <= now
                    if can_attack:
                        rows.append([_link("За флагом", "offence", cid)])
                    rows.append([_link("Оборона", "defence", cid)])
            rows.append([_link("К стране", "country", cid)])
        if view in ("offence", "defence", "tactics") and own_mode == "pvp" and president:
            attack = view == "offence"
            if not attack or can_attack:
                rows = []
                lines = [f"⚔ Поход · {c['name']}" if attack else "🛡 Оборона",
                         "Распредели 6 отрядов по трём направлениям. Победи на двух и получи престиж.",
                         "Поход раз в 6 часов. Город и казна не пострадают."]
                for units in TACTICS:
                    label = ("Атака " if attack else "Защита ") + " · ".join(map(str, units))
                    rows.append([_button(label, "raid", id=c["id"], units=list(units)) if attack
                                 else _button(label, "defend", units=list(units))])
                rows.append([_link("Дипломатия", "diplomacy", arg)])
    elif view == "news":
        events, page, last = _page(headlines(state, now), arg)
        lines = ["📰 Газета мира · " + day(now), ""] + (events or ["Сегодня пока тихо."])
        _arrows(rows, "news", page, last)
        if owner and not private:
            enabled = bool(state.get("digest", False))
            rows.append([_button("Выключить дайджест" if enabled else "Включить дайджест",
                                 "digest", enabled=not enabled)])
    elif view in ("rank", "rankpeace", "rankpvp"):
        mode = own_mode if view == "rank" else view[4:]
        entries, page, last = _page(ranking(state, mode), arg)
        lines = ["🏆 Рейтинг сейчас · " + MODES[mode],
                 "Счастье даёт половину баллов, экология и безопасность по четверти.", ""]
        for i, cid in enumerate(entries, page*5+1):
            c = countries[str(cid)]
            score = (2*c["happy"] + c["eco"] + 100-c["crime"])/4
            lines.append(f"{i}. {c['name']} · {score:g} из 100")
            rows.append([_link(c["name"], "country", cid)])
        if not entries:
            lines.append("В этом режиме пока нет стран.")
        lines += ["", "Герб «Город недели»",
                  "Основатель лучшей страны получает герб за среднее качество жизни за семь дней. "
                  "Счастье, вода, энергия, экология и безопасность здесь равны по весу.",
                  "Для награды нужны хотя бы две страны в режиме с данными за всю неделю."]
        _arrows(rows, "rank"+mode, page, last)
        rows.append([_link("Песочница", "rankpeace"), _link("PvP", "rankpvp")])
    else:
        lines = ["Открой карту заново."]
    if own and view in ("city","jobs"):
        rows.append([_link("🏡 Мой участок","plot")])
    if own and view in ("city","country","main"):
        rows.append([_link("Вокзал","rail"),_link("Выставки","expo"),_link("Проекты","projects")])
    if art is None or art[0] != "map":
        rows.append([_link("Карта мира", "main")])
    return _trim("\n".join(lines), 950), rows, art
