# -*- coding: utf-8 -*-
"""Дома и питомцы."""

from telegram import InlineKeyboardButton

from core.helpers import reply
from core.utils import disp, esc, link, today, urow
from database.db import db
from handlers.common import own_kb
from handlers.flow_ui import present
from services import community_art as art
from services.economy import coins_of, give_coins
from services.jobs import HOUSES, PET_GUARD, PET_GUARD_MAX, PETS, PET_FEED_COST, PET_MAX, PET_RUNAWAY_DAYS, my_pets
from services.relations import uname


# ---------- дома ----------
async def life_houses(update, context):
    me = update.effective_user
    row = urow(me.id)
    cur = row["house"] if row["house"] in HOUSES else None
    lines = ["🏠 <b>Недвижимость</b>", f"Твой баланс: {row['coins'] or 0} славКоин"]
    if cur:
        lines.append(f"Сейчас у тебя: {HOUSES[cur][0]} (старое жильё продаётся за 50%)")
    lines.append("Жильё даёт прибавку к зарплате и общее для супругов.\n")
    btns = []
    for k, (name, price, bonus, url) in HOUSES.items():
        lines.append(f"• {name}: {price} славКоин, +{bonus}% к зарплате")
        r = [InlineKeyboardButton(f"🏠 {name} · {price} славКоин", callback_data=f"life:house:{me.id}:{k}")]
        if url:
            r.append(InlineKeyboardButton("👀 Посмотреть", url=url))
        btns.append(r)
    await present(update, "\n".join(lines), own_kb(btns), art.homes, (HOUSES, cur, row["coins"] or 0))


async def life_pet_shop(update, context):
    me = update.effective_user
    lines = ["🐾 <b>Зоомагазин</b>", f"Баланс: {coins_of(me.id)} славКоин. Питомцев можно держать до {PET_MAX}.",
             f"Кормить: «покормить питомца» ({PET_FEED_COST} славКоин в день за каждого). "
             f"Без еды {PET_RUNAWAY_DAYS} дней питомец уходит.\n"]
    btns = []
    for k, (name, price, em) in PETS.items():
        gd = PET_GUARD.get(k, 0)
        lines.append(f"{em} {name}: {price} славКоин" + (f" · 🛡 {int(gd * 100)}% отбить вора" if gd else ""))
        btns.append([InlineKeyboardButton(f"{em} {name} · {price} славКоин", callback_data=f"life:pet:{me.id}:{k}")])
    items = [(name, f"{price} славКоин", f"Защита · {int(100*PET_GUARD.get(k,0))}%", True)
             for k,(name,price,_) in PETS.items()]
    await present(update, "\n".join(lines), own_kb(btns), art.collection,
                  ("Зоомагазин", f"Баланс · {coins_of(me.id)}   /   Корм · {PET_FEED_COST} в день", items))


async def life_pet_my(update, context):
    pets = my_pets(update.effective_user.id)
    if not pets:
        return await reply(update, "Питомцев нет. Купить: «купить питомца» 🐾")
    lines = ["🐾 <b>Питомцы</b>"]
    for p in pets:
        em = PETS[p["kind"]][2] if p["kind"] in PETS else "🐾"
        fed = "накормлен сегодня" if p["fed_day"] == today() else "голодный"
        lines.append(f"{em} {esc(p['name'])} ({esc(uname(p['owner']))}): {fed}")
    miss = 1.0
    for p in pets:
        if p["fed_day"] == today() and p["kind"] in PET_GUARD:
            miss *= 1 - PET_GUARD[p["kind"]]
    prot = int(min(PET_GUARD_MAX, 1 - miss) * 100)
    lines.append(f"\n🛡 Защита от грабителей сейчас: <b>{prot}%</b>" + ("" if prot else " (накорми питомцев, голодные не защищают)"))
    items = [(p["name"], "Сыт" if p["fed_day"] == today() else "Нужен корм",
              uname(p["owner"]), p["fed_day"] == today()) for p in pets]
    cost = sum(p["fed_day"] != today() for p in pets) * PET_FEED_COST
    uid = update.effective_user.id
    kb = own_kb([[InlineKeyboardButton(f"Покормить всех · {cost} славКоин",
                                      callback_data=f"life:feed:{uid}:{cost}")]]) if cost else None
    await present(update, "\n".join(lines) + "\n\nПереименовать · «назвать питомца Барсик»", kb,
                  art.collection, ("Мои питомцы", f"Защита · {prot}%   /   Корм на сегодня · {cost}", items),
                  edit=bool(update.callback_query))


async def life_pet_feed(update, context, expected=None):
    me = update.effective_user
    family = my_pets(me.id)
    pets = [p for p in family if p["fed_day"] != today()]
    if not family:
        return await reply(update, "Питомцев нет. Купить: «купить питомца» 🐾")
    if not pets:
        return await reply(update, "Все питомцы уже сыты сегодня 😺")
    cost = PET_FEED_COST * len(pets)
    if expected is not None and str(cost) != expected:
        return await reply(update, "Стоимость изменилась. Открой «питомцы» ещё раз.")
    if coins_of(me.id) < cost:
        return await reply(update, f"Корм стоит {cost} славКоин, а у тебя {coins_of(me.id)}.")
    with db:
        give_coins(me.id, -cost, commit=False)
        for p in pets:
            db.execute("UPDATE pets SET fed_day=? WHERE id=?", (today(), p["id"]))
    from services.xp import quest_hit
    await quest_hit(context.bot, me.id, "feed", update.effective_chat.id)
    miss = 1.0
    for p in family:
        miss *= 1 - PET_GUARD.get(p["kind"], 0)
    prot = int(min(PET_GUARD_MAX, 1 - miss) * 100)
    text = f"🍖 {link(me.id, disp(me))} кормит питомцев\n\n" + ", ".join(esc(p["name"]) for p in pets)
    await present(update, text + f"\nРасход · {cost} славКоин\nЗащита · {prot}%", render=art.status,
                  args=("food", "Кормление", "Все сыты", "Следующее кормление завтра",
                        [("За корм", str(cost)), ("Сыты", str(len(family))), ("Защита", f"{prot}%")]),
                  edit=bool(update.callback_query))


async def life_pet_rename(update, context, new):
    me = update.effective_user
    pets = [p for p in my_pets(me.id) if p["owner"] == me.id]
    if not pets:
        return await reply(update, "У тебя нет своих питомцев.")
    new = new.strip()[:20]
    if not new:
        return await reply(update, "Напиши имя: «назвать питомца Барсик»")
    db.execute("UPDATE pets SET name=? WHERE id=?", (new, pets[-1]["id"]))
    db.commit()
    await reply(update, f"✏️ Теперь питомца зовут <b>{esc(new)}</b>")
