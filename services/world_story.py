"""Seven shared choices. No external payments or individual monetary rewards."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json

from services.world import WorldError

DATA = Path(__file__).resolve().parents[1] / "assets" / "world"
CHAPTERS = json.loads((DATA / "chapters.json").read_text(encoding="utf-8"))
MSK = timezone(timedelta(hours=3))
NAMES = ("Мира", "Лев", "Соня", "Ян")
FIELDS = {"eco":"Экология", "happy":"Счастье", "power":"Энергия", "water":"Вода", "npc":"Жители", "crime":"Преступность"}


def day(ts):
    return datetime.fromtimestamp(ts, MSK).date().isoformat()


def cost(c, step, choice):
    event = CHAPTERS[step]
    return 0 if event[1] in c["built"] else event[4 + choice][2]


def story_action(state, uid, action, args, owner, now):
    if action == "digest":
        if not owner or type(args.get("enabled")) is not bool:
            raise WorldError("Рассылкой управляет владелец бота.")
        state["digest"] = args["enabled"]
        return "Газета включена." if state["digest"] else "Газета выключена."
    m = state["members"].get(str(uid))
    c = state["countries"].get(str(m["country"])) if m else None
    if not c or (c["president"] != uid and c.get("roles", {}).get(str(uid)) != "mayor"):
        raise WorldError("Решение принимают президент и мэр.")
    story = c.setdefault("story", {"step": 0, "log": []})
    step, log = story["step"], story["log"]
    if type(args.get("step")) is not int or args["step"] != step:
        raise WorldError("Глава уже сменилась. Открой «жители» ещё раз.")
    if action == "next":
        if len(log) != step + 1 or len(log) >= len(CHAPTERS):
            raise WorldError("Сейчас нет следующей главы.")
        if log[-1]["day"] >= day(now):
            raise WorldError("Следующая история откроется после полуночи по Москве.")
        story["step"] += 1
        return "Новое письмо · " + CHAPTERS[step + 1][2]
    idx = args.get("choice")
    if action != "choose" or type(idx) is not int or idx not in (0, 1):
        raise WorldError("Выбери один из двух ответов.")
    if len(log) != step:
        raise WorldError("Решение уже принято.")
    _, title, _, metric, delta = CHAPTERS[step][4+idx]
    amount = cost(c, step, idx)
    if amount > c["cash"]:
        raise WorldError("В казне мало крон. У этой истории есть и бесплатный вариант.")
    c["cash"] -= amount
    before = c[metric]
    c[metric] = before + delta if metric == "npc" else max(0, min(100, before + delta))
    log.append({"choice": idx, "cost": amount, "day": day(now), "change": c[metric]-before})
    if len(log) == len(CHAPTERS):
        c["festival_badge"] = "Ночь фонарей"
    return title + ". " + FIELDS[metric] + f" {c[metric] - before:+d}."


def headlines(state, ts):
    """Only real events on this Moscow date. Plain text, deterministic, no random chatter."""
    events = []
    for c in state["countries"].values():
        story = c.get("story", {}).get("log", [])
        result = c.get("result")
        if result and result["winner"] is not None and day(result["at"]) == day(ts):
            from services.world import PROJECTS
            events.append(f"{c['capital']} · жители выбрали проект «{PROJECTS[result['winner']][0]}».")
        if c.get("exhibited") and day(c["exhibited"]) == day(ts):
            from services.world import PROJECTS
            events.append(f"{c['capital']} · открыта выставка «{PROJECTS[c['expo']][0]}».")
        if story and story[-1]["day"] == day(ts):
            ev = CHAPTERS[len(story)-1]
            events.append(f"{c['name']} · {ev[4 + story[-1]['choice']][1]}")
        elif c.get("created") and day(c["created"]) == day(ts):
            events.append(f"На карте появилась страна {c['name']}. Столица · {c['capital']}.")
        elif c.get("crisis") and day(c["crisis"]["since"]) == day(ts):
            events.append(f"{c['name']} · жители ждут помощи коммунальных служб.")
    return events
