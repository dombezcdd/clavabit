"""World UI transport. Server-side actions and single-use personal controls."""
import base64
import collections
import json
import secrets
import time
from urllib.parse import urljoin, urlsplit

from services.world import WorldError

_TTL = 900
_pool = collections.OrderedDict()
_STALE = "Это меню устарело. Напиши «страна», чтобы открыть новое."
_API = {
    "create": {"name": str, "capital": str, "flag": int, "mode": str},
    "join": {"id": int}, "migrate": {"id": int},
    "build": {"id": int}, "work": {"id": int, "answer": int},
    "place": {"item": int, "slot": int},
    "contribute": {}, "house": {}, "repair": {}, "tax": {"value": int}, "flag": {"value": int},
    "choose": {"step": int, "choice": int}, "next": {"step": int},
    "ally": {"id": int}, "trade": {"id": int}, "border": {"id": int},
    "defend": {"units": list}, "raid": {"id": int, "units": list},
    "candidate": {}, "election": {},
}


def ticket(uid, chat, source, rev, operations=None):
    """No actor, permissions, money, or callback arguments are trusted to a link."""
    now = time.monotonic()
    while _pool and (len(_pool) >= 3000 or next(iter(_pool.values()))[0] <= now):
        _pool.popitem(last=False)
    key = secrets.token_urlsafe(10)
    _pool[key] = (now + _TTL, uid, chat, source, rev, operations)
    return key


def take(token, uid, source, *, web=False):
    if not isinstance(token, str) or len(token) != 14:
        raise WorldError(_STALE)
    entry = _pool.get(token)
    if entry is None or entry[0] <= time.monotonic():
        raise WorldError(_STALE)
    expires, who, chat, scope, revision, ops = entry
    if who != uid or scope != source or web != (ops is None):
        raise WorldError("Это чужое меню. Своё можно открыть командой «страна».")
    del _pool[token]
    return chat, revision, ops


def project(state, uid, mode=None, page=None):
    """Five public countries and the requester's own game data. Never includes Telegram IDs."""
    countries = state["countries"]
    m = state["members"].get(str(uid), {})
    c = countries.get(str(m.get("country")), {})
    mode = mode if mode in ("peace", "pvp") else c.get("mode", "peace")
    same = sorted((v for v in countries.values() if v["mode"] == mode), key=lambda v: v["id"])
    total = max(1, (len(same) + 4) // 5)
    if page is None:
        page = next((i // 5 for i,v in enumerate(same) if v["id"] == c.get("id")), 0)
    page = max(0, min(page, total-1))
    counts = collections.Counter(mem["country"] for mem in state["members"].values())
    rows = []
    for obj in same[page*5:page*5+5]:
        ident = obj["id"]
        key = str(ident)
        relation = (int(ident in c.get("allies", [])) +
                    2*int(ident in c.get("closed", [])) +
                    4*int(key in c.get("ally_in", {})) +
                    8*int(key in c.get("trade_in", {})) +
                    16*int(c.get("id") in obj.get("closed", [])))
        rows.append([ident, obj["name"], obj["capital"], obj["flag"], obj["stage"],
                     obj["npc"], counts[ident], obj["happy"], obj["resource"], obj["cash"],
                     relation, obj.get("prestige", 0)])
    data = {"r": rows, "mode": mode, "page": page, "pages": total, "has": any(
            x["founder"] == uid for x in countries.values())}
    from services.world_city import connected
    routes = [[a,b] for a,*_ in rows for b,*_ in rows if a<b and connected(countries[str(a)],countries[str(b)])]
    if routes:
        data["routes"] = routes
    if not c:
        return data
    if c.get("priority") is not None:
        data["discount"] = c["priority"]
    story = c.get("story", {"step": 0, "log": []})
    pending = c.get("pending")
    data["c"] = {k:c[k] for k in ("id","name","capital","mode","cash","built","flag",
                                  "power","water","eco","crime","stage","tax","happy")}
    data["c"].update(p=[pending["id"],pending["end"]] if pending else None,
                     s=story["step"], log=[x["choice"] for x in story["log"]],
                     issue=(c.get("crisis") or {}).get("kind"),
                     role="president" if c["president"] == uid else c["roles"].get(str(uid),"resident"))
    if "plot" in m:
        data["plot"] = list(m["plot"])
    data["me"] = {k:m[k] for k in ("cash","done","sent","furnished")}
    return data


def make_url(base, state, uid, chat, mode=None, page=None):
    p = urlsplit(base)
    if p.scheme != "https" or not p.hostname or p.fragment or p.query:
        raise WorldError("Адрес карты не настроен. Используй кнопки бота.")
    data = project(state, uid, mode, page)
    data["t"] = ticket(uid, chat, uid, state["rev"])
    raw = json.dumps(data, ensure_ascii=False, separators=(",",":")).encode()
    url = base+"?w="+base64.urlsafe_b64encode(raw).decode().rstrip("=")
    if len(url) > 2000:
        raise WorldError("Данные карты слишком длинные. Открой «карта мира» в чате.")
    return url


def web_action(payload, uid):
    """Return one intent only. Final operations are confirmed in a bot message."""
    if not isinstance(payload, str) or not payload.startswith("cw1:") or len(payload)>840:
        raise WorldError("Не удалось прочитать действие.")
    try:
        msg = json.loads(payload[4:])
    except (ValueError, RecursionError):
        raise WorldError("Не удалось прочитать действие.") from None
    if type(msg) is not dict or set(msg) != {"t","op","args"}:
        raise WorldError("Неизвестный формат действия.")
    op, args = msg["op"], msg["args"]
    if type(op) is not str or type(args) is not dict:
        raise WorldError("Неизвестное действие.")
    if op == "page":
        if set(args) != {"mode","page"} or args["mode"] not in ("peace","pvp") or type(args["page"]) is not int:
            raise WorldError("Неизвестный раздел.")
    elif op == "panel":
        if set(args) != {"view"} or args["view"] not in ("main","rank","news","government","resident","city","jobs","rail","expo","projects","album"):
            raise WorldError("Неизвестный раздел.")
    else:
        schema = _API.get(op)
        if schema is None or set(args) != set(schema) or any(type(args[k]) is not t for k,t in schema.items()):
            raise WorldError("Недопустимые параметры.")
    if op in ("raid", "defend"):
        units = args["units"]
        if len(units) != 3 or any(type(x) is not int or not 0 <= x <= 6 for x in units) or sum(units) != 6:
            raise WorldError("Распредели шесть отрядов по трём направлениям.")
    chat, rev, _ = take(msg["t"], uid, uid, web=True)
    return chat, rev, op, args


def preview_url(base, state, country_id, scope):
    """Public snapshot. Never include a Mini App ticket or player records."""
    p = urlsplit(base)
    if p.scheme != "https" or not p.hostname or p.query or p.fragment:
        raise WorldError("Адрес страницы страны не настроен.")
    c = state["countries"][str(country_id)]
    data = [scope, c["id"], c["name"], c["capital"], c["mode"], c["stage"],
            c["npc"] + sum(m["country"] == country_id for m in state["members"].values()),
            c["happy"], c["built"], int(time.time())]
    raw = json.dumps(data, ensure_ascii=False, separators=(",",":")).encode()
    return urljoin(base, "country.html") + "#" + base64.urlsafe_b64encode(raw).decode().rstrip("=")
