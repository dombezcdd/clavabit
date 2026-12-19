"""Пасс чата. Прогресс, задания и награды в одном сообщении."""
from core.emoji_scope import themed
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup

from config import ALLOWED, HTML
from core.utils import disp, esc, touch, urow
from handlers.finance import _send_photo
from handlers.flow_ui import present
from services.battlepass import (LEVELS, PTS_PER_LEVEL, claim_all, completed, DAILY, reward,
                                 season_id, season_left_days, state)
from services.hub_art import pass_card
from services.season_style import bonus


@themed("news")
async def show_pass(update, page="view", rewards=None):
    uid = update.effective_user.id
    pts, level, got = state(uid)
    remaining = max(0, level*PTS_PER_LEVEL+PTS_PER_LEVEL-pts) if level < LEVELS else 0
    ready = level - len(got)
    season = season_id()
    left = season_left_days()
    def prize(n):
        extra = bonus(n)
        return reward(n)[2] + (" + " + extra if extra else "")
    def button(title, action):
        return B(title, callback_data=f"ps:{action}:{uid}:{season}")
    lines = [f"🎟 <b>Пасс чата</b> · {esc(disp(update.effective_user)[:40])}",
             f"Уровень {level}/{LEVELS} · {pts} очков\n⏳ До конца сезона · {left} д.", ""]
    if rewards:
        lines.extend([f"Награды получены · {len(rewards)}", *rewards, ""])
    if page == "tasks":
        done = completed(uid)
        lines.extend([("✓ " if k in done else "▫️ ")+name+" · +20" for k,name in DAILY.items()])
        lines += ["", "Ответь словом «цитата» на чужую фразу. Очки за голос начисляются раз в день. Ещё очки дают квесты и достижения.",
                  "Напиши «квесты», чтобы посмотреть задания дня."]
    elif page.startswith("list"):
        first = int(page[-1])*10 + 1
        for n in range(first, first+10):
            mark = "✓" if n in got else "●" if n <= level else "○"
            lines.append(f"{mark} {n} · {prize(n)}")
        lines.extend(["", "✓ выдано   ● доступно   ○ впереди"])
    else:
        if level < LEVELS:
            lines += [f"До уровня {level+1} · {remaining} очк.", f"Дальше · {prize(level+1)}"]
        else:
            lines.append("Все уровни открыты!")
        lines += ["", "5 · Фон «Полярная ночь»", "10 · Рамка «Орбита» и значок",
                  "20 · Фон «Неоновый порт» и значок", "30 · Рамка «Корона» и VIP на 3 дня",
                  "", "Забери награды до конца сезона. Оформление останется у тебя."]
    rows = [[button("Мой пасс","view"), button("Задания","tasks")],
            [button(f"{10*i+1}–{10*i+10}",f"list{i}") for i in range(3)]]
    rows.append([B("Примерить фоны и рамки", url=f"https://t.me/{update.get_bot().username}?start=style")])
    if ready:
        rows.insert(0,[button(f"Забрать награды · {ready}","claim")])
    cap = "\n".join(lines)
    args = (pts,level,LEVELS,PTS_PER_LEVEL,left,ready)
    await present(update, cap, InlineKeyboardMarkup(rows), pass_card, args, edit=bool(update.callback_query))


@themed("news")
async def handle_pass_text(update, context, low, text):
    if update.effective_chat.id not in ALLOWED or low not in ("пасс", "мой пасс", "pass", "батлпасс"):
        return False
    touch(update.effective_user)
    await show_pass(update)
    return True


@themed("news")
async def handle_ach_text(update, context, low, text):
    if update.effective_chat.id not in ALLOWED or low not in ("достижения", "ачивки", "мои достижения", "мои ачивки"):
        return False
    import asyncio
    from services.achievements import check, showcase, have, ACHS
    me = update.effective_user
    touch(me)
    check(me.id, True)
    buf = await asyncio.to_thread(showcase, disp(me), me.id)
    await _send_photo(update.effective_message, buf, f"🏅 Достижения: {len(have(me.id))} из {len(ACHS)}. Новые открываются сами")
    return True


@themed("news")
async def announce_ach(bot, uid, chat_id):
    """Сообщение о новых достижениях (вызывается после игровых действий)."""
    from services.achievements import ACH_XP, check
    new = check(uid)
    if not new or not chat_id:
        return
    from services.xp import give_xp
    give_xp(uid, ACH_XP * len(new))
    r = urow(uid)
    lines = "\n".join(f"{ic} <b>{name}</b>" for _, ic, name in new)
    await bot.send_message(chat_id, f"🏅 {esc(r['name'] if r else '')}: новое достижение!\n{lines}\n+{ACH_XP * len(new)} опыта", parse_mode=HTML)


@themed("news")
async def on_pass_btn(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if (not q.message or q.message.chat_id not in ALLOWED or len(parts) != 4
            or parts[2] != str(q.from_user.id) or parts[3] != str(season_id())
            or parts[1] not in ("view","claim","tasks","list0","list1","list2")):
        return await q.answer("Открой свой актуальный пасс командой «пасс».", show_alert=True)
    action = parts[1]
    awards = claim_all(q.from_user.id, int(parts[3])) if action == "claim" else []
    if action == "claim" and not awards:
        return await q.answer("Нет новых наград.")
    await q.answer("Награды получены!" if awards else None)
    await show_pass(update,action,awards)
