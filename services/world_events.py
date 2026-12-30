"""Clavabit World. Межгосударственные действия внутри транзакции одного чата.

Здесь нет подключения к БД. Владельцем состояния и транзакции остаётся world.
Все сроки в секундах UTC, ключи заявок в JSON строковые.
"""

_DAY = 86400
_TURN = 6 * 3600
_DEFAULT_DEFENCE = (2, 2, 2)
_STATS = {"power": "электричество", "water": "вода", "eco": "экология",
          "happy": "счастье", "crime": "преступность"}
# За каждую поставку страна расходует одну экспортную партию своего ресурса.
# После обмена следующая партия готовится 6 часов. Импорт сразу идёт в город.
_IMPORT = (
    ("золото", "happy", 1),
    ("древесина", "eco", 2),
    ("газ", "power", 3),
    ("нефть", "crime", -1),
    ("медь", "water", 3),
)


def _require(ok, message):
    if not ok:
        from services.world import WorldError
        raise WorldError(message)


def ranking(state, mode=None):
    """Рейтинг качества жизни. При равенстве показателей порядок стабилен."""
    def key(c):
        score = 2 * c["happy"] + c["eco"] + 100 - c["crime"]
        return -score, -c["happy"], -c["eco"], c["id"]

    countries = (c for c in state["countries"].values()
                 if mode is None or c["mode"] == mode)
    return [c["id"] for c in sorted(countries, key=key)]


def _finish_crisis(c, now):
    c["crisis"] = None
    c["crisis_at"] = now + _DAY


def tick_extra(state, now):
    """Снять просроченные заявки, предложить жителям одно дело без штрафов."""
    changed = False
    countries = state["countries"]
    for c in countries.values():
        for key in ("ally_in", "trade_in"):
            inbox = c.get(key, {})
            for sender, expiry in list(inbox.items()):
                if expiry <= now or sender not in countries:
                    del inbox[sender]
                    changed = True
        if c.get("crisis"):
            if c[c["crisis"]["kind"]] >= 100:
                _finish_crisis(c, now)
                changed = True
            continue
        if "created" not in c and "crisis_at" not in c:
            c["crisis_at"] = now + _DAY
            changed = True
        if now >= c.get("crisis_at", c.get("created", now) + _DAY):
            kind = min(("power", "water", "eco"), key=c.__getitem__)
            if c[kind] < 100:
                c["crisis"] = {"kind": kind, "since": now}
                changed = True
    return changed


def _repair(c, now):
    _require(c.get("crisis"), "Все службы работают в штатном режиме.")
    key = c["crisis"]["kind"]
    actual = min(2, 100 - c[key])
    c[key] += actual
    _finish_crisis(c, now)
    return f"Перебой устранён. Показатель «{_STATS[key]}» вырос на {actual} п."


def _units(args):
    units = args.get("units")
    _require(isinstance(units, list) and len(units) == 3
             and all(type(n) is int and 0 <= n <= 6 for n in units)
             and sum(units) == 6, "Распредели 6 отрядов по трём направлениям.")
    return units.copy()


def _raid(c, other, args, now):
    _require(c["mode"] == other["mode"] == "pvp", "В песочнице нельзя нападать.")
    _require(other["id"] not in c["allies"] and c["id"] not in other["allies"],
             "Нельзя атаковать союзника.")
    _require(c.get("raid_at", 0) <= now, "Отряды ещё не вернулись. Между походами 6 часов.")
    _require(other.get("protected_until", 0) <= now, "Эта страна пока под защитой.")
    attack = _units(args)
    defence = other.get("defence") or _DEFAULT_DEFENCE
    wins = sum(a > b for a, b in zip(attack, defence))
    losses = sum(a < b for a, b in zip(attack, defence))
    c["attack_id"] = other["id"]
    c["raid_at"] = now + _TURN
    other["protected_until"] = now + _TURN
    verdict = "Ничья. Флаги остались на местах."
    if max(wins, losses) >= 2:
        winner = c if wins > losses else other
        winner["prestige"] = winner.get("prestige", 0) + 1
        verdict = ("Флаг захвачен. +1 к престижу." if winner is c
                   else "Соперник удержал флаг и получил 1 очко престижа.")
    return f"Счёт по направлениям {wins}:{losses}. {verdict}"


def _border(c, other):
    closed = c.setdefault("closed", [])
    cid = other["id"]
    if cid in closed:
        closed.remove(cid)
        if c["id"] in other.get("closed", []):
            return "Мы открыли границу. Соседи пока держат её закрытой."
        return "Граница открыта. Снова можно заключить союз."
    closed.append(cid)
    for left, right in ((c, other), (other, c)):
        target = right["id"]
        if target in left["allies"]:
            left["allies"].remove(target)
        for key in ("ally_in", "trade_in"):
            left.get(key, {}).pop(str(target), None)
    return "Граница закрыта. Договоры отменены, переезд и обмен приостановлены."


def _offer(c, other, key, now):
    """Обратный запрос подтверждает предложение. Повторный клик отправителя нет."""
    src, dst = str(c["id"]), str(other["id"])
    if c.get(key, {}).get(dst, 0) > now:
        return True
    inbox = other.setdefault(key, {})
    _require(inbox.get(src, 0) <= now, "Предложение уже отправлено. Дождись ответа.")
    inbox[src] = now + _DAY
    return False


def _deal(state, c, other, now):
    _require(c["resource"] != other["resource"], "Нужен союзник с другим ресурсом.")
    _require(c.get("trade_at", 0) <= now, "Твоя экспортная партия ещё не готова.")
    _require(other.get("trade_at", 0) <= now, "Союзник ещё готовит экспортную партию.")
    if not _offer(c, other, "trade_in", now):
        return "Обмен предложен на сутки. Ждём согласия союзника."
    for recipient, supplier in ((c, other), (other, c)):
        resource = supplier["resource"]
        _, key, delta = _IMPORT[resource]
        recipient[key] = max(0, min(100, recipient[key] + delta))
        recipient["last_import"] = resource
        recipient["trade_at"] = now + _TURN
        if (recipient.get("crisis") or {}).get("kind") == key:
            _finish_crisis(recipient, now)
        recipient["trade_in"] = {}
    # Нельзя повторно использовать заявку на уже отправленную партию.
    for country in state["countries"].values():
        inbox = country.get("trade_in", {})
        inbox.pop(str(c["id"]), None)
        inbox.pop(str(other["id"]), None)
    name, key, _ = _IMPORT[c["last_import"]]
    return f"Обмен завершён. Получено сырьё «{name}». Показатель «{_STATS[key]}» теперь {c[key]}%."


def act_extra(state, uid, action, args, owner, now):
    """Вызов после обычных команд world. Дополнительных прав для владельца нет."""
    if action in ("choose", "next", "digest"):
        from services.world_story import story_action
        return story_action(state, uid, action, args, owner, now)
    _require(action in ("ally", "border", "trade", "raid", "defend", "repair"),
             "Неизвестное действие.")
    _require(type(uid) is int and uid > 0 and isinstance(args, dict), "Проверь данные запроса.")
    member = state["members"].get(str(uid))
    countries = state["countries"]
    c = countries.get(str(member["country"])) if member else None
    _require(c, "Сначала вступи в страну.")
    if action == "repair":
        return _repair(c, now)
    _require(uid == c["president"], "Это действие доступно только президенту.")
    if action == "defend":
        _require(c["mode"] == "pvp", "Оборона нужна только в режиме PvP.")
        c["defence"] = _units(args)
        return "Оборона обновлена. Расстановка скрыта от соседей."
    cid = args.get("id")
    _require(type(cid) is int and cid > 0, "Выбери страну на карте.")
    other = countries.get(str(cid))
    _require(other and other is not c, "Выбери другую страну на карте.")
    _require(c["mode"] == other["mode"], "Страны находятся в разных режимах.")
    if action == "raid":
        return _raid(c, other, args, now)
    if action == "border":
        return _border(c, other)
    _require(cid not in c.get("closed", []) and c["id"] not in other.get("closed", []),
             "Граница закрыта. Обе стороны должны её открыть.")
    allied = cid in c["allies"] and c["id"] in other["allies"]
    if action == "trade":
        _require(allied, "Для обмена сначала нужен союз.")
        return _deal(state, c, other, now)
    _require(not allied, "Ваши страны уже в союзе.")
    if not _offer(c, other, "ally_in", now):
        return "Союз предложен на сутки. Ждём ответа."
    for left, right in ((c, other), (other, c)):
        left.get("ally_in", {}).pop(str(right["id"]), None)
        if right["id"] not in left["allies"]:
            left["allies"].append(right["id"])
    return "Союз заключён. Теперь ваши страны могут обмениваться ресурсами."
