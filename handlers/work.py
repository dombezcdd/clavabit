# -*- coding: utf-8 -*-
"""Работа: поиск, смены, задания и увольнение."""

import asyncio
import math
from core.emoji_scope import themed
from datetime import timedelta

import random
import time

from telegram import InlineKeyboardButton, ReplyParameters

from config import HTML

from core.durations import fmt_minutes
from core.helpers import reply
from core.logger import log
from core.utils import disp, esc, link, today, urow
from database.db import db
from handlers.common import life_send, own_kb
from services.court import jail_left
from services import work_access
from services.clans import PTS_SHIFT, war_add
from services.finance import SALARY_TAX, tax_rate
from services.economy import coins_of, give_coins
from services.virus import is_sick, sick_for_shift
from services.xp import give_xp
from services.jobs import CAREER, has_business, CAREER_BONUS, MAX_SHIFTS_DAY, shown_cd, PAY_GROW_CAP, PAY_GROW_MAX, job_cd_hours, shift_xp, DELIVER, JOBS, MATH_FLAVOR, THEMED, FISH, PLACES_DOC, PLACES_SERVICE, PLACES_STATION, PLACES_TAXI, TASK_MIN, WORDS, _math_task, career_next, career_title, house_bonus_pct, job_missing, job_pay, open_task, shown_pay, tag_user
from services.miniapp import mini_enabled, mini_link, mini_open
from services.relations import pair_of, spark_add


JOBS_PER_PAGE = 6
_work_render = asyncio.Semaphore(1)


def jobs_page(uid, page=0, *, chat=None):
    """-> (items для карточки, подпись, кнопки, текущая страница, всего страниц, строка)"""
    row = urow(uid)
    from config import CHAT_ID
    limit, pct = work_access.terms(CHAT_ID if chat is None else chat, uid)

    def wage(base):
        return work_access.salary(shown_pay(base), pct)

    lines = ["💼 <b>Биржа труда</b>", f"Сегодня · до {limit} смен по ставке {pct}%"]
    if pct < 100:
        lines.append(f"Для полной ставки нужно {work_access.REQUIRED} сообщений за день.")
    if row["job"] in JOBS:
        lines.append(f"\nТвоя профессия · <b>{esc(JOBS[row['job']][0])}</b>\n\nНапиши «работать», чтобы начать смену.\nЧтобы сменить профессию, сначала напиши «уволиться».")
    lines.append("")
    avail, locked = [], []
    for k, (name, pay, cd, req) in JOBS.items():
        miss = job_missing(row, req)
        (locked if miss else avail).append((k, name, pay, cd, miss))
    avail.sort(key=lambda x: x[2])
    locked.sort(key=lambda x: x[2])
    lines.append(f"✅ Доступно: <b>{len(avail)}</b>  ·  🔒 Закрыто: <b>{len(locked)}</b>")
    if avail:
        best = avail[-1]
        lines.append(f"\nСамая высокая оплата · <b>{esc(best[1])}</b>, {wage(best[2])} славКоин за смену")
    if locked:
        nxt = locked[0]
        lines.append(f"\nБлижайшая цель · <b>{esc(nxt[1])}</b>, нужно {', '.join(nxt[4])}")
    allj = [(x, False) for x in avail] + [(x, True) for x in locked]
    pages = max(1, (len(allj) + JOBS_PER_PAGE - 1) // JOBS_PER_PAGE)
    page = max(0, min(page, pages - 1))
    part = allj[page * JOBS_PER_PAGE:(page + 1) * JOBS_PER_PAGE]
    lines.append(f"\nСтраница {page + 1}/{pages}.\n\nВыбери профессию, чтобы устроиться на работу.\n🔒 Нажми на закрытую вакансию, чтобы узнать требования.")
    btns = [InlineKeyboardButton(("🔒 " if lk else "") + f"{x[1]} · {wage(x[2])}", callback_data=f"life:job:{uid}:{x[0]}")
            for x, lk in part]
    rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    if pages > 1:
        rows.append([InlineKeyboardButton("◀", callback_data=f"life:jpg:{uid}:{(page - 1) % pages}"),
                     InlineKeyboardButton(f"{page + 1}/{pages}", callback_data=f"life:jpg:{uid}:{page}"),
                     InlineKeyboardButton("▶", callback_data=f"life:jpg:{uid}:{(page + 1) % pages}")])
    items = [(x[0], x[1], wage(x[2]), shown_cd(x[3], x[2]), lk) for x, lk in part]
    return items, "\n".join(lines)[:1000], own_kb(rows), row["job"]


async def vacancies_image(uid, items, cur):
    from services.profile_flow import background
    from services.flow_details import vacancies_card
    async with _work_render:
        return await asyncio.to_thread(vacancies_card, items, cur, background(uid))


@themed("work")
async def life_jobs_find(update, context):
    from handlers.finance import _send_photo
    me = update.effective_user
    items, cap, kb, cur = jobs_page(me.id, 0, chat=update.effective_chat.id)
    try:
        data = await vacancies_image(me.id, items, cur)
    except Exception:
        log.exception("Не удалось создать карточку вакансий")
        return await life_send(update, context, cap, kb=kb)
    return await _send_photo(update.effective_message, data, cap, reply_markup=kb)


def _worked(uid):
    from services.xp import progress
    return progress(uid, today())["shifts"]


@themed("work")
async def _vacancy_hint(update):
    uid = update.effective_user.id
    kb = own_kb([[InlineKeyboardButton("🔍 Найти работу", callback_data=f"life:jpg:{uid}:0")]])
    return await reply(update, "💼 <b>Ты пока без работы</b>\n\n"
                       "Выбери профессию. С каждой сменой растёт стаж, а вместе с ним и зарплата.",
                       reply_markup=kb)


@themed("work")
async def life_work(update, context):
    me = update.effective_user
    row = urow(me.id)
    if row["job"] not in JOBS:
        return await _vacancy_hint(update)
    jl = jail_left(row)
    if jl:
        return await reply(update, f"🔒 Ты в тюрьме ещё {fmt_minutes(jl // 60 + 1)}. Работать нельзя. Залог: «залог»")
    t = open_task(me.id)
    if t and t["expires"] > time.time():
        return await reply(update, "💼 <b>Смена уже идёт</b>\n\nЗакончи задание из предыдущей карточки.\n\n"
                                   f"⏳ Осталось {fmt_minutes((t['expires'] - time.time()) // 60 + 1)}")
    chat = update.effective_chat.id
    limit, pct = work_access.terms(chat, me.id)
    used = _worked(me.id)
    if used >= MAX_SHIFTS_DAY:
        return await reply(update, f"☕ <b>Рабочий день окончен</b>\n\nВсе {MAX_SHIFTS_DAY} смен завершены. Новый день начнётся в 00:00 МСК.")
    if used >= limit:
        return await reply(update, f"☕ <b>Лимит смен на полставки исчерпан</b>\n\n"
                           + work_access.status(chat, me.id))
    name, base, cd, req = JOBS[row["job"]]
    left = (row["last_work"] or 0) + job_cd_hours(row) * 3600 - time.time()
    if left > 0:
        return await reply(update, f"⏳ <b>До следующей смены · {_time_label(math.ceil(left / 60))}</b>\n\nКогда перерыв закончится, напиши «работать».")
    job = row["job"]
    n = random.randint(100, 999)
    kind, answer, target, extra = "word", "", 0, ""
    q = ""
    if job in DELIVER:
        others = db.execute("SELECT * FROM users WHERE user_id!=? AND last_seen>? ORDER BY RANDOM() LIMIT 1",
                            (me.id, time.time() - 3 * 86400)).fetchone()
        if others:
            kind, target = "deliver", others["user_id"]
            tpl, phrase = DELIVER[job]
            place = random.choice({"таксист": PLACES_TAXI, "машинист": PLACES_STATION, "стюардесса": PLACES_SERVICE}.get(job, PLACES_DOC))
            text = tpl.format(n=n, t=tag_user(others), place=place)
            answer = phrase
            hint = (f"\n\nНапиши «{phrase}» или нажми кнопку «Выполнить».\n\n"
                    f"⏳ У тебя {TASK_MIN} минут.")
    if kind != "deliver":
        if job in MATH_FLAVOR:
            kind = "math"
            q, ans = _math_task(job)
            answer = str(ans)
            text = MATH_FLAVOR[job].format(q=q, n=n)
            hint = f"\n\nНапиши ответ числом.\n\n⏳ У тебя {TASK_MIN} минут."
        else:
            kind = "word"
            if job in THEMED:
                tpl, words = THEMED[job]
                answer = random.choice(words)
                text = tpl.format(n=n, w=answer)
            else:
                answer = random.choice(FISH if job == "рыбак" else WORDS)
                text = (f"🧹 <b>Уборка</b>\n\nНаведи порядок. Напиши слово «{answer}»" if job == "уборщик"
                        else f"🎪 <b>славикКлуб №{n}</b>\n\nЧтобы начать работу, напиши «{answer}»" if job == "славикклуб"
                        else f"🎣 <b>Рыбалка №{n}</b>\n\nЗапиши улов в журнал. Напиши «{answer}»" if job == "рыбак"
                        else f"🛠 <b>Рабочее задание</b>\n\nНапиши слово «{answer}»")
            hint = f"\n\n⏳ У тебя {TASK_MIN} минут."
    created = time.time()
    db.execute("INSERT OR REPLACE INTO job_tasks(user_id,job,kind,answer,target_id,created,expires,pay_pct) "
               "VALUES(?,?,?,?,?,?,?,?)", (me.id, job, kind, answer, target, created,
                                          created + TASK_MIN * 60, pct))
    db.execute("UPDATE users SET last_work=? WHERE user_id=?", (time.time(), me.id))
    db.commit()
    rows = []
    if kind == "deliver":
        rows.append([InlineKeyboardButton("✅ Выполнить", callback_data=f"life:done:{me.id}:{int(created)}")])
    if mini_enabled():
        sid = mini_open(me.id, update.effective_chat.id, update.effective_message.message_id, job, created)
        rows.append([InlineKeyboardButton("🎮 Сыграть в смену (мини-игра)",
                                          url=mini_link(context.bot.username, sid))])
        hint += "\n🎮 Или пройди мини-игру смены по кнопке: чем лучше результат, тем выше оплата."
    kb = own_kb(rows) if rows else None
    try:
        from handlers.needs import banner
        hint += banner(me.id)
    except Exception:
        pass
    caption = (f"💼 <b>{esc(name)} · смена {used+1} из {limit}</b>\n"
               f"{link(me.id, disp(me))} · ставка {pct}%\n\n{text}{hint}")
    # Для примера на карточку попадает только вопрос. Ответ хранится в job_tasks.
    prompt = q if kind == "math" else answer if kind == "word" else text
    try:
        from handlers.finance import _send_photo
        from services.profile_flow import background
        from services.work_card import work_card

        shifts = row["job_shifts"] or 0
        async with _work_render:
            card = await asyncio.to_thread(
                work_card, job=name, person="@" + me.username if me.username else disp(me),
                shifts=shifts, rank=career_title(shifts), promotion=career_next(shifts),
                minutes=TASK_MIN, kind=kind, prompt=prompt, background=background(me.id),
            )
    except Exception:
        log.exception("Не удалось создать карточку смены Flow")
        return await reply(update, caption, reply_markup=kb)
    await _send_photo(update.effective_message, card, caption, reply_markup=kb)


def _num(value):
    return f"{value:,}".replace(",", " ")


def _until(shifts):
    goal = career_next(shifts)
    if not goal:
        return "У тебя высшее звание."
    n = goal[0] - shifts
    ending = n % 10 if n % 100 not in (11, 12, 13, 14) else 0
    noun = "смена" if ending == 1 else "смены" if 2 <= ending <= 4 else "смен"
    verb = "осталась" if ending == 1 else "осталось"
    return f"До звания «{goal[1]}» {verb} {n} {noun}."


def _time_label(minutes):
    return fmt_minutes(minutes).replace(".", "")


def _availability(row, chat):
    pause = job_cd_hours(row)
    left = (row["last_work"] or 0) + pause * 3600 - time.time()
    used = _worked(row["user_id"])
    if used >= MAX_SHIFTS_DAY:
        from core.utils import now
        current = now()
        midnight = current.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        left = max(left, (midnight - current).total_seconds())
    elif used >= work_access.terms(chat, row["user_id"])[0]:
        return f"после {work_access.REQUIRED} сообщений", _time_label(round(pause * 60))
    return ("через " + _time_label(math.ceil(left / 60)) if left > 0 else "доступна сейчас",
            _time_label(round(pause * 60)))


def _work_buttons(uid, result=False):
    first = ("Моя работа", "work") if result else ("Работать", "shift")
    return own_kb([[InlineKeyboardButton(first[0], callback_data=f"hub:{uid}:{first[1]}"),
                    InlineKeyboardButton("Допуск", callback_data=f"hub:{uid}:access")]])


async def _personal_card(target, uid, renderer, caption, **kwargs):
    from handlers.finance import _send_photo
    from services.profile_flow import background
    try:
        async with _work_render:
            data = await asyncio.to_thread(renderer, background=background(uid), **kwargs)
    except Exception:
        log.exception("Не удалось создать карточку работы")
        return await target.reply_text(caption, parse_mode=HTML, reply_markup=_work_buttons(uid))
    return await _send_photo(target, data, caption, reply_markup=_work_buttons(uid))


@themed("work")
async def finish_task(bot, chat_id, uid, reply_to=None, mult=1.0, score=None):
    t = open_task(uid)
    row = urow(uid)
    if not t or not row:
        return
    cur = db.execute("DELETE FROM job_tasks WHERE user_id=? AND created=?", (uid, t["created"]))
    db.commit()
    if not cur.rowcount or row["job"] not in JOBS or t["job"] != row["job"]:
        return
    pay = job_pay(row, t["created"])
    details = []
    r = random.random()
    if r < 0.10:
        pay = int(pay * 1.2)
        details.append("Премия за смену · +20%")
    elif r > 0.95:
        pay = int(pay * 0.5)
        details.append("Клиент недоволен. Оплата снижена вдвое.")
    if score is not None:
        pay = max(1, int(pay * mult))
        details.append(f"Мини-игра · {score}/100 · оплата ×{mult:g}")
    rate = tax_rate(row)
    gross = pay
    tax = int(pay * rate)
    pay = work_access.salary(pay - tax, t["pay_pct"])
    if t["pay_pct"] == 50:
        details.append("Ставка на начало смены · 50% от зарплаты после налога")
    if tax:
        details.append(f"Удержан налог {_num(round(rate * 100))}% · −{_num(tax)}"
                       + (" (с НДС после подарка)" if rate > SALARY_TAX else ""))
    shifts = (row["job_shifts"] or 0) + 1
    db.execute("UPDATE users SET job_shifts=? WHERE user_id=?", (shifts, uid))
    db.commit()
    give_coins(uid, pay)
    war_add(uid, PTS_SHIFT)
    from services.xp import quest_hit
    await quest_hit(bot, uid, "shifts", chat_id)
    if sick_for_shift(row, t["created"]):
        details.append("Из-за болезни зарплата на 25% ниже. Для лечения напиши «аптека».")
    elif is_sick(row):
        details.append("Болезнь началась во время смены. Снижение на 25% действует со следующей смены. Напиши «аптека».")
    previous = urow(uid)["xp"] or 0
    events = give_xp(uid, shift_xp(shifts))
    current = urow(uid)
    xp = (current["xp"] or 0) - previous
    promotion_bonus = next((CAREER_BONUS*i for i, (start, _) in enumerate(CAREER) if shifts == start), 0)
    if promotion_bonus:
        give_coins(uid, promotion_bonus)
    pair = pair_of(uid)
    if pair:
        sparks = max(1, pay // 5)
        spark_add(pair["id"], sparks, "работа", row["name"])
        details.append(f"Искры для пары · +{sparks}")
    if t["kind"] == "deliver" and t["target_id"]:
        tr = urow(t["target_id"])
        if tr:
            details.append(f"Клиент · {link(tr['user_id'], tr['name'])}")
    try:
        from services.needs import heavy_mult, is_heavy
        if is_heavy(uid):
            details.append("Тяжёлый день. Оплата снижена вдвое. Напиши «поесть» и «поспать»."
                           if heavy_mult(uid) < 1 else "Ты поел и выспался. Штраф за усталость не применяется.")
    except Exception:
        log.exception("Не удалось проверить состояние сотрудника")
    name = JOBS[row["job"]][0]
    rank = career_title(shifts)
    available, _ = _availability(current, chat_id)
    balance = coins_of(uid)
    lines = [f"💼 <b>{esc(name)} · смена завершена</b>", link(uid, row['name']), "",
             f"💰 <b>Зарплата · +{_num(pay)} славКоин</b>"]
    if promotion_bonus:
        lines.append(f"Новое звание · <b>{esc(rank)}</b>")
    if tax or t["pay_pct"] < 100:
        details.insert(0, f"Начислено до налога и применения ставки · {_num(gross)} славКоин")
    if promotion_bonus:
        lines.append(f"Бонус за повышение · +{_num(promotion_bonus)} славКоин")
    lines.extend([f"Опыт · +{xp}", f"Баланс · {_num(balance)}"])
    if details:
        lines.extend(["", *details])
    if events:
        lines.extend(["", *(e.removeprefix("🎉 ").removeprefix("⬆️ ") for e in events)])
    lines.extend(["", _until(shifts), "", f"⏳ Следующая смена {available}."])
    caption = "\n".join(lines)
    rp = ReplyParameters(message_id=reply_to, allow_sending_without_reply=True) if reply_to else None
    try:
        from services.profile_flow import background
        from services.work_result import result_card
        async with _work_render:
            data = await asyncio.to_thread(
                result_card, job=name, person="@" + row["username"] if row["username"] else row["name"],
                shifts=shifts, rank=rank, promotion=career_next(shifts), pay=pay, xp=xp,
                balance=balance, next_shift=available, promotion_bonus=promotion_bonus,
                background=background(uid))
    except Exception:
        log.exception("Не удалось создать карточку итогов смены")
        return await bot.send_message(chat_id, text=caption, parse_mode=HTML, reply_parameters=rp, reply_markup=_work_buttons(uid, True))
    from handlers.finance import _send_photo
    return await _send_photo((bot, chat_id), data, caption, reply_parameters=rp, reply_markup=_work_buttons(uid, True))


@themed("work")
async def task_check(update, context, clean):
    """Вызывается на каждое сообщение. True, если сообщение было ответом на задание."""
    me = update.effective_user
    t = open_task(me.id)
    if not t:
        return False
    if t["expires"] < time.time():
        db.execute("DELETE FROM job_tasks WHERE user_id=?", (me.id,))
        db.commit()
        await reply(update, "⌛ <b>Время вышло</b>\n\nЗадание осталось незавершённым. За эту смену зарплата не начислена.")
        return False
    ok = False
    if t["kind"] == "deliver":
        ok = clean.startswith(t["answer"]) or clean in ("готово", "доставил", "доставила")
    elif t["kind"] == "math":
        ok = clean.replace(" ", "") == t["answer"]
    else:
        ok = clean == t["answer"]
    if not ok:
        return False
    await finish_task(context.bot, update.effective_chat.id, me.id, update.effective_message.message_id)
    return True


@themed("work")
async def life_job_quit(update, context):
    me = update.effective_user
    row = urow(me.id)
    if row["job"] not in JOBS:
        return await _vacancy_hint(update)
    t = open_task(me.id)
    if t and t["expires"] > time.time():
        return await reply(update, "Сначала закончи текущую смену, потом можно уволиться.")
    db.execute("UPDATE users SET job='' WHERE user_id=?", (me.id,))
    db.commit()
    await reply(update, f"📤 Ты уволился с должности «{esc(JOBS[row['job']][0])}».\n\nЧтобы выбрать новую профессию, напиши «найти работу».")


@themed("work")
async def life_job_my(update, context, *, hired=False):
    me = update.effective_user
    row = urow(me.id)
    if row["job"] not in JOBS:
        return await _vacancy_hint(update)
    name, base, cd, req = JOBS[row["job"]]
    available, pause = _availability(row, update.effective_chat.id)
    t = open_task(me.id)
    if t and t["expires"] > time.time():
        available = "смена идёт"
    bonus = house_bonus_pct(me.id)
    sh = row["job_shifts"] or 0
    extra = [f"стаж +{int(min(sh, PAY_GROW_CAP) / PAY_GROW_CAP * PAY_GROW_MAX * 100)}%"]
    if bonus:
        extra.append(f"дом +{bonus}%")
    if has_business(me.id):
        extra.append("бизнес +2 ч к перерыву")
    pct = t["pay_pct"] if available == "смена идёт" else work_access.terms(update.effective_chat.id, me.id)[1]
    pay = work_access.salary(job_pay(row), pct)
    next_text = "Смена уже идёт." if available == "смена идёт" else f"Следующая смена {available}."
    chat = update.effective_chat.id
    limit, current_pct = work_access.terms(chat, me.id)
    text = (f"💼 <b>{esc(name)}</b> · {career_title(sh)}\n\n"
            f"💰 Зарплата до налога · <b>{_num(pay)} славКоин</b>\n"
            f"Ставка · {pct}%\n{' · '.join(extra)}\n\n"
            f"Стаж · {sh} смен\n{_until(sh)}\nСегодня · {_worked(me.id)} из {limit} смен\n\n"
            f"⏳ {next_text}\nПерерыв · {pause}")
    if current_pct != pct:
        text += f"\n\nСтавка для новых смен · {current_pct}%."
    elif current_pct < 100:
        text += f"\n\nЗачтено для полной ставки · {work_access.count(chat, me.id)} из {work_access.REQUIRED} сообщений."
    if hired:
        text = f"✅ <b>Ты в команде!</b>\n\n{text}\n\nЧтобы выйти на смену, напиши «работать»."
    from database.state import state_get
    theme = state_get(f"work_theme:{me.id}", "dark")
    if theme != "flow":
        from services.work_pass import employee_card
        return await _personal_card(
            update.effective_message, me.id, employee_card, text, job=name, job_key=row["job"],
            person="@" + me.username if me.username else disp(me), rank=career_title(sh),
            shifts=sh, used=_worked(me.id), limit=limit, messages=work_access.count(chat, me.id),
            required=work_access.REQUIRED, pct=pct, pay=_num(pay), available=available, light=theme=="light")
    from services.flow_details import employee_card
    await _personal_card(update.effective_message, me.id, employee_card, text, job=name, rank=career_title(sh),
                         person="@" + me.username if me.username else disp(me), shifts=sh, promotion=career_next(sh),
                         pay=_num(pay) + " славКоин", pause=pause, available=available)
