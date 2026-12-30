"""Clavabit World. Синхронная транзакция на команду, без вызовов Telegram."""
import json
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone

PRICE = 5000
DAY = 86400
MSK = timezone(timedelta(hours=3))
STAGES = ("Деревня", "Посёлок", "Город", "Большой город", "Мегаполис")
ROLES = {"mayor": "Мэр", "finance": "Министр финансов", "minister": "Министр развития"}
PROJECTS = (
    ("Сквер", 12000, 80, "eco", 6),
    ("Школа", 24000, 140, "happy", 3),
    ("Подстанция", 18000, 100, "power", 8),
    ("Больница", 32000, 170, "happy", 5),
    ("Жилой квартал", 26000, 160, "npc", 120),
    ("Водозабор", 15000, 90, "water", 4),
)
JOBS = (("Энергетик", 3200, 1), ("Эколог", 2800, 0), ("Архитектор", 3600, 2))
_MUTEX = threading.RLock()
_MAX_INT = (1 << 63) - 1


class WorldError(ValueError):
    """Сообщение без разметки, которое можно показать игроку."""


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS world_state(chat INTEGER PRIMARY KEY, payload TEXT NOT NULL)")


def _require(test, text):
    if not test:
        raise WorldError(text)


def _num(value, lo=1, hi=_MAX_INT):
    _require(type(value) is int and lo <= value <= hi, "Недопустимый номер или значение.")
    return value


def _title(value):
    _require(type(value) is str and len(value) <= 48, "Укажи название длиной до 20 символов.")
    value = unicodedata.normalize("NFC", value).strip(" ")
    _require(2 <= len(value) <= 20 and
             re.fullmatch(r"[A-Za-zА-Яа-яЁё][A-Za-zА-Яа-яЁё0-9]*(?:[ -][A-Za-zА-Яа-яЁё0-9]+)*", value),
             "Название от 2 до 20 символов. Начни с буквы. Разрешены русские и латинские буквы, цифры, пробел и дефис.")
    return value


def _day(now):
    return datetime.fromtimestamp(now, MSK).date().isoformat()


def _get(s, key):
    country = s["countries"].get(str(_num(key)))
    _require(country, "Страна не найдена.")
    return country


def _same(s, c, who):
    return s["members"].get(str(who), {}).get("country") == c["id"]


def _president(c, who):
    c["president"] = who
    c["roles"].pop(str(who), None)
    c["election"] = None


def _election_end(s, c, now):
    event = c["election"]
    totals = {k: 0 for k in event["candidates"] if _same(s, c, k)}
    for voter, candidate in event["votes"].items():
        if candidate in totals and _same(s, c, voter):
            totals[candidate] += 1
    best = max(totals.values(), default=0)
    winners = [k for k, n in totals.items() if n == best]
    if not best or c["president"] in winners:
        c["election"] = None
    elif len(winners) == 1:
        _president(c, winners[0])
    else:
        c["election"] = dict(end=now + DAY, candidates=winners, votes={}, runoff=True)


def _settle(s, now):
    from services.world_city import settle
    settle(s, now)
    day = _day(now)
    for player in s["members"].values():
        if player["day"] < day:
            player.update(day=day, done=[], sent=False)
    for c in s["countries"].values():
        project = c["pending"]
        if project and project["end"] <= now:
            idx = project["id"]
            c["pending"] = None
            if idx not in c["built"]:
                c["built"].append(idx)
                _, _, _, key, delta = PROJECTS[idx]
                c[key] += delta
                if key != "npc":
                    c[key] = min(100, c[key])
                c["stage"] = sum(len(c["built"]) >= n for n in (0, 1, 3, 5, 6))
        if c["election"] and c["election"]["end"] <= now:
            _election_end(s, c, now)


def _move(db, s, uid, c, now):
    me = s["members"].get(str(uid))
    if me:
        prev = _get(s, me["country"])
        _require(prev["id"] != c["id"], "У тебя уже есть это гражданство.")
        _require(prev["president"] != uid, "Сначала передай пост президента преемнику.")
        _require(c["id"] not in prev["closed"] and prev["id"] not in c["closed"],
                 "Граница между странами закрыта.")
        prev["roles"].pop(str(uid), None)
        election = prev["election"]
        if election and uid in election["candidates"]:
            election["candidates"].remove(uid)
        me.update(country=c["id"], joined=now)
    else:
        row = db.execute("SELECT name FROM users WHERE user_id=?", (uid,)).fetchone()
        name = " ".join(str(row[0] or "").split())[:48] if row else ""
        s["members"][str(uid)] = dict(country=c["id"], joined=now, name=name or "Игрок",
                                     cash=18400, day=_day(now), done=[], sent=False, furnished=False)


def _found(db, s, uid, args, now):
    countries = s["countries"]
    _require(not any(c["founder"] == uid for c in countries.values()),
             "В этом чате ты уже основал страну.")
    name, capital = _title(args.get("name")), _title(args.get("capital"))
    flag = _num(args.get("flag"), 0, 4)
    mode = args.get("mode")
    _require(mode in ("peace", "pvp"), "Выбери песочницу или PvP.")
    _require(not any(c["name"].casefold() == name.casefold() for c in countries.values()),
             "Страна с таким названием уже есть.")
    cid = max(map(int, countries), default=0) + 1
    c = dict(id=cid, name=name, capital=capital, flag=flag, mode=mode, founder=uid, president=uid,
             created=now, cash=128400, npc=160, happy=84, power=92, water=96, eco=78, crime=8,
             tax=5, built=[], pending=None, stage=1, resource=(cid-1) % 5, roles={}, allies=[],
             closed=[], election=None)
    _move(db, s, uid, c, now)
    paid = db.execute("UPDATE users SET coins=coins-? WHERE user_id=? AND coins>=?",
                      (PRICE, uid, PRICE))
    _require(paid.rowcount == 1, "Для основания страны нужно 5 000 славКоинов.")
    countries[str(cid)] = c
    return f"Основана страна «{name}». Списано 5 000 славКоинов. Столица · {capital}."


def _politics(s, c, uid, action, args, owner, now):
    president = c["president"] == uid
    event = c["election"]
    if action == "election":
        _require(president or owner, "Выборы объявляет президент или владелец бота.")
        _require(not event, "Выборы уже идут.")
        c["election"] = dict(end=now + DAY, candidates=[c["president"]], votes={}, runoff=False)
        return "Выборы открыты на сутки. Жители могут выдвигать свои кандидатуры и голосовать."
    if action in ("candidate", "vote"):
        _require(event, "Сейчас выборы не проходят.")
        if action == "candidate":
            _require(not event["runoff"], "Во втором туре участвуют только финалисты.")
            _require(uid not in event["candidates"], "Твоя кандидатура уже в списке.")
            event["candidates"].append(uid)
            return "Ты в списке кандидатов."
        target = _num(args.get("uid"))
        _require(target in event["candidates"], "Кандидат не найден.")
        _require(str(uid) not in event["votes"], "Твой голос уже учтён.")
        event["votes"][str(uid)] = target
        return "Голос учтён."
    if action == "remove":
        _require(owner, "Снять президента может только владелец бота.")
    else:
        _require(president, "Только президент может это сделать.")
    target = _num(args.get("uid"))
    _require(_same(s, c, target), "Выбери гражданина этой страны.")
    _require(target != c["president"], "Выбери другого гражданина.")
    if action in ("transfer", "remove"):
        _require(action == "remove" or not event, "Дождись завершения выборов.")
        _president(c, target)
        return "Полномочия переданы новому президенту."
    key, role = str(target), args.get("role")
    if role == "none":
        _require(key in c["roles"], "У этого жителя нет должности.")
        del c["roles"][key]
        return "Назначение отменено."
    _require(type(role) is str and role in ROLES, "Выбери доступную должность.")
    _require(role not in c["roles"].values(), "Эта должность уже занята.")
    c["roles"][key] = role
    return f"Назначение подтверждено. Должность · {ROLES[role]}."


def _apply(db, s, uid, action, args, owner, now, extension):
    if action == "digest":
        _require(owner, "Рассылкой управляет владелец бота.")
        _require(extension, "Модуль рассылки недоступен.")
        return extension.act_extra(s, uid, action, args, owner, now)
    if action == "create":
        return _found(db, s, uid, args, now)
    me = s["members"].get(str(uid))
    if action in ("join", "migrate"):
        if action == "join":
            _require(not me, "У тебя уже есть гражданство. Для переезда выбери смену страны.")
        else:
            _require(me, "Сначала выбери страну для вступления.")
        target = _get(s, args.get("id"))
        _move(db, s, uid, target, now)
        return f"Твоё гражданство · {target['name']}."
    if action == "remove" or (action == "election" and owner and "id" in args):
        return _politics(s, _get(s, args.get("id")), uid, action, args, owner, now)
    _require(me, "Сначала вступи в страну или создай свою.")
    c = _get(s, me["country"])
    role = c["roles"].get(str(uid))
    president = c["president"] == uid
    if action in ("appoint", "transfer", "election", "candidate", "vote"):
        return _politics(s, c, uid, action, args, owner, now)
    from services.world_city import ACTIONS, act, price as project_price
    if action in ACTIONS:
        return act(s, uid, action, args, now)
    if action == "build":
        _require(president or role in ("mayor", "minister"), "Проект запускает президент, мэр или министр развития.")
        idx = _num(args.get("id"), 0, len(PROJECTS)-1)
        title, price, seconds, _, _ = PROJECTS[idx]
        _require(not c["pending"], "Дождись завершения текущей стройки.")
        _require(idx not in c["built"], "Этот объект уже построен.")
        price = project_price(c, idx)
        if c.get("priority") == idx:
            c.pop("priority")
        _require(c["cash"] >= price, "В казне не хватает крон.")
        c["cash"] -= price
        c["pending"] = {"id": idx, "end": now + seconds}
        return f"Стройка началась · {title}. До открытия {seconds} сек."
    if action == "work":
        idx = _num(args.get("id"), 0, len(JOBS)-1)
        title, salary, correct = JOBS[idx]
        _require(idx not in me["done"], "Эту смену ты уже прошёл. Новые смены в полночь по Москве.")
        _require(_num(args.get("answer"), 0, 2) == correct, "Попробуй ещё раз.")
        tax = salary * c["tax"] // 100
        me["done"].append(idx)
        me["cash"] += salary-tax
        c["cash"] += tax
        return f"{title} · +{salary-tax} крон. В казну поступило {tax}."
    if action == "contribute":
        _require(not me["sent"], "Взнос за сегодня уже внесён.")
        _require(me["cash"] >= 1000, "На счёте не хватает крон.")
        me["cash"] -= 1000
        me["sent"] = True
        c["cash"] += 1000
        return "В казну поступило 1 000 крон."
    if action == "place":
        from services.world_homes import place
        return place(me,args)
    if action == "house":
        _require(not me["furnished"], "В квартире уже есть мебель.")
        _require(me["cash"] >= 2500, "На счёте не хватает крон.")
        me["furnished"] = True
        me["cash"] -= 2500
        return "Квартира обустроена. Потрачено 2 500 крон."
    if action == "tax":
        _require(president or role == "finance", "Налог меняет президент или министр финансов.")
        rate = _num(args.get("value"), 0, 10)
        _require(rate in (0, 5, 10), "Доступные ставки · 0%, 5% и 10%.")
        c["tax"] = rate
        return f"Налог для новых смен · {rate}%."
    if action == "flag":
        _require(president, "Флаг меняет президент.")
        c["flag"] = _num(args.get("value"), 0, 4)
        return "Флаг обновлён."
    _require(extension, "Неизвестная команда.")
    return extension.act_extra(s, uid, action, args, owner, now)


def _execute(db, chat, uid, action, args, owner, now):
    _num(uid)
    _num(chat, -_MAX_INT)
    _require(chat != 0, "Выбери чат.")
    now = int(time.time() if now is None else now)
    try:
        import services.world_events as extension
    except ModuleNotFoundError as e:
        if e.name != "services.world_events":
            raise
        extension = None
    with _MUTEX:
        db.execute("SAVEPOINT clavabit_world")
        try:
            setup(db)
            # Take SQLite's write lock before reading. Two parallel writers must
            # never both spend the same coins or apply the same payroll.
            db.execute("INSERT OR IGNORE INTO world_state(chat,payload) VALUES(?,?)",
                       (chat, '{"countries":{},"members":{},"rev":0}'))
            raw = db.execute("SELECT payload FROM world_state WHERE chat=?", (chat,)).fetchone()[0]
            s = json.loads(raw)
            if "_rev" in args:
                _require(_num(args.pop("_rev"), 0) == s["rev"], "Данные обновились. Открой карточку заново.")
            _settle(s, now)
            if extension and hasattr(extension, "tick_extra"):
                extension.tick_extra(s, now)
            message = ""
            if action:
                message = _apply(db, s, uid, action, args, owner, now, extension)
            encoded = json.dumps(s, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            if encoded != raw:
                s["rev"] += 1
                db.execute("UPDATE world_state SET payload=? WHERE chat=?",
                           (json.dumps(s, ensure_ascii=False, separators=(",", ":"), allow_nan=False), chat))
            db.execute("RELEASE clavabit_world")
            return s, message
        except BaseException:
            db.execute("ROLLBACK TO clavabit_world")
            db.execute("RELEASE clavabit_world")
            raise


def snapshot(db, chat, uid, now=None):
    """Полное серверное состояние. Для клиента нужна проекция без чужих данных."""
    return _execute(db, chat, uid, None, {}, False, now)[0]


def run(db, chat, uid, action, args=None, *, owner=False, now=None):
    _require(type(action) is str and 0 < len(action) <= 48, "Неизвестная команда.")
    _require(args is None or (type(args) is dict and len(args) <= 16), "Проверь параметры.")
    return _execute(db, chat, uid, action, dict(args or {}), owner is True, now)
