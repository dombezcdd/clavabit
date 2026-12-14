# -*- coding: utf-8 -*-
"""Работа, карьера, дома и питомцы: данные и расчёты."""

import json
import random
import time

from config import JOB_PAY_MULT
from core.utils import level_of, link, urow
from database.db import db
from services.clans import clan_bonus_pct
from services.relations import is_married, pair_of, partner_of
from services.virus import BOOST_PCT, SICK_PAY_MULT, has_boost, is_sick, sick_for_shift


# ============================ ЖИЗНЬ: РАБОТЫ, БРАК, ДОМА, ПИТОМЦЫ ============================
# Все цифры тут: меняй под свой чат.
JOBS = {   # ключ: (название, награда (масштаб искр паре), пауза между сменами в часах, требования)
    "курьер":      ("Курьер", 20, 2, {}),
    "уборщик":     ("Уборщик", 25, 2, {}),
    "продавец":    ("Продавец", 35, 3, {"days": 2}),
    "официант":    ("Официант", 50, 3, {"level": 3}),
    "таксист":     ("Таксист", 70, 4, {"msgs": 300}),
    "программист": ("Программист", 100, 4, {"level": 8, "days": 7}),
    "врач":        ("Врач", 135, 6, {"level": 15, "days": 14}),
    "пилот":       ("Пилот", 185, 6, {"level": 25, "msgs": 2000}),
    "рыбак":       ("Рыбак", 45, 3, {"days": 2}),
    "повар":       ("Повар", 55, 3, {"level": 5}),
    "сварщик":     ("Сварщик", 80, 4, {"level": 10, "days": 5}),
    "машинист":    ("Машинист", 115, 5, {"level": 18, "days": 10}),
    "стюардесса":  ("Стюардесса", 125, 6, {"level": 22, "msgs": 1500}),
    "адвокат":     ("Адвокат", 115, 5, {"level": 20, "days": 10}),
    "директор":    ("Директор", 250, 8, {"level": 40, "days": 30}),
    "грузчик":     ("Грузчик", 30, 2, {}),
    "дизайнер":    ("Дизайнер", 90, 4, {"level": 7, "days": 4}),
    "стример":     ("Стример", 110, 5, {"msgs": 800, "days": 5}),
    "инженер":     ("Инженер", 150, 6, {"level": 28, "days": 20}),
    "славикклуб":  ("Сотрудник славикКлуба", 45, 1, {}),
    "бариста":     ("Бариста", 40, 2, {"days": 1}),
    "таксист":     ("Таксист", 70, 3, {"level": 4}),
    "монтажёр":    ("Видеомонтажёр", 100, 4, {"level": 10, "days": 7}),
    "тестировщик": ("Тестировщик", 130, 5, {"level": 18, "days": 12}),
}


HOUSES = {  # ключ: (название, цена, бонус к зарплате %, ссылка для кнопки «Посмотреть» или "")
    "комната":  ("Комната", 300, 2, ""),
    "квартира": ("Квартира", 1000, 4, ""),
    "дом":      ("Дом", 3000, 8, ""),
    "особняк":  ("Особняк", 10000, 14, ""),
}


PETS = {  # ключ: (название, цена, эмодзи)
    "кот": ("Кот", 150, "🐱"), "собака": ("Собака", 200, "🐶"), "хомяк": ("Хомяк", 80, "🐹"),
    "попугай": ("Попугай", 250, "🦜"), "кролик": ("Кролик", 180, "🐰"), "лиса": ("Лиса", 600, "🦊"),
}


PET_FEED_COST, PET_MAX, PET_RUNAWAY_DAYS = 3, 3, 5

# шанс сытого питомца отбить вора (у хозяина и его супруга); у нескольких питомцев шансы складываются, максимум 50%
PET_GUARD = {"собака": 0.30, "лиса": 0.20, "кот": 0.15, "попугай": 0.15, "кролик": 0.05, "хомяк": 0.05}
PET_GUARD_MAX = 0.50


def days_in_chat(row):
    return int((time.time() - (row["first_seen"] or time.time())) // 86400)


def job_missing(row, req):
    """-> список невыполненных условий (пусто, если работа доступна)"""
    out = []
    if row_level(row) < req.get("level", 0):
        out.append(f"уровень {req['level']}")
    if days_in_chat(row) < req.get("days", 0):
        out.append(f"{req['days']} дн. в чате")
    if (row["total"] or 0) < req.get("msgs", 0):
        out.append(f"{req['msgs']} сообщений")
    return out


def row_level(row):
    return level_of(row["xp"] or 0)


def house_bonus_pct(uid):
    """бонус дома: свой или дом супруга (берём лучший)"""
    best = 0
    ids = [uid]
    p = pair_of(uid)
    if p and (p["married_at"] or 0):
        ids.append(partner_of(p, uid))
    for i in ids:
        r = urow(i)
        if r and r["house"] in HOUSES:
            best = max(best, HOUSES[r["house"]][2])
    return best


SHIFT_SCALE = 0.5      # смены короче в 2 раза (пауза меньше), зарплата за смену тоже в 2 раза меньше


def _top(base):
    return 1 / TOP_DIV if base >= TOP_BASE else 1.0


def shown_pay(base):
    return max(1, int(base * JOB_PAY_MULT * SHIFT_SCALE * _top(base)))


def shown_cd(cd, base=0):
    if base >= TOP_BASE:        # у крутых профессий пауза минимальная
        return MIN_CD_H
    return max(MIN_CD_H, cd * SHIFT_SCALE)


BIZ_JOB_PAY_DIV = 1.0     # зарплата владельца бизнеса не урезается
BIZ_JOB_CD_H = 2          # и пауза между сменами больше на столько часов


def has_business(uid):
    try:
        from services.finance import biz_of
        return biz_of(uid) is not None
    except Exception:
        return False


def job_pay(row, shift_started=None):
    name, base, cd, req = JOBS[row["job"]]
    mult = 1 + min(row["job_shifts"] or 0, PAY_GROW_CAP) / PAY_GROW_CAP * PAY_GROW_MAX + house_bonus_pct(row["user_id"]) / 100 \
        + clan_bonus_pct(row["user_id"]) / 150
    if has_boost(row):
        mult += BOOST_PCT / 100
    if (sick_for_shift(row, shift_started) if shift_started is not None else is_sick(row)):
        mult *= SICK_PAY_MULT
    pay_mult = 1.0
    try:
        from services.court import WANTED_PAY_MULT, is_wanted
        if is_wanted(row["user_id"]):
            pay_mult = WANTED_PAY_MULT
    except Exception:
        pass
    try:
        from services.events import ev_on
        if ev_on("pay"):
            pay_mult *= 1.5
    except Exception:
        pass
    if has_business(row["user_id"]):
        pay_mult /= BIZ_JOB_PAY_DIV
    try:
        from services.needs import heavy_mult
        pay_mult *= heavy_mult(row["user_id"])
    except Exception:
        pass
    return max(1, int(base * mult * JOB_PAY_MULT * SHIFT_SCALE * pay_mult * _top(base)))


PAY_GROW_CAP = 200     # на стольких сменах бонус за стаж достигает максимума
PAY_GROW_MAX = 0.10    # максимум бонуса за стаж: +10%
CD_GROW_CAP = 200      # на стольких сменах пауза между сменами вырастает на CD_GROW_HOURS
CD_GROW_HOURS = 2      # «пара часов» (до масштаба смены)
XP_PER_SHIFT = 5       # опыта за смену; с ростом стажа больше (+1 за каждые 25 смен)


def job_cd_hours(row):
    """Пауза между сменами в часах: базовая + рост со стажем."""
    base = JOBS[row["job"]][2]
    sh = min(row["job_shifts"] or 0, CD_GROW_CAP)
    hours = (base + CD_GROW_HOURS * sh / CD_GROW_CAP) * SHIFT_SCALE
    if JOBS[row["job"]][1] >= TOP_BASE:
        hours = MIN_CD_H
    try:
        from services.vip import VIP_CD_MULT, is_vip
        if is_vip(row["user_id"]):
            hours *= VIP_CD_MULT
    except Exception:
        pass
    hours = max(MIN_CD_H, hours)
    if has_business(row["user_id"]):
        hours += BIZ_JOB_CD_H
    return hours


def shift_xp(shifts):
    return XP_PER_SHIFT + min(shifts, 200) // 25


JOB_GIF = {"курьер": "delivery courier", "уборщик": "cleaning mop", "продавец": "cashier store",
           "официант": "waiter serving food", "таксист": "taxi driving", "программист": "programming computer",
           "врач": "doctor hospital", "рыбак": "fishing", "повар": "chef cooking", "сварщик": "welding sparks",
           "машинист": "train driver", "адвокат": "lawyer court", "стюардесса": "flight attendant", "пилот": "airplane pilot cockpit", "директор": "boss office",
           "грузчик": "warehouse boxes", "дизайнер": "graphic design", "стример": "streamer gaming", "инженер": "engineer blueprint",
           "бариста": "barista coffee", "монтажёр": "video editing", "тестировщик": "software testing"}


TASK_MIN = 10          # минут на выполнение


DELIVER = {            # работа -> (текст задания, слово-ответ, куда/кому)
    "курьер": ("📦 <b>Заказ №{n}</b>\n\nПередай заказ клиенту {t}", "отдать заказ"),
    "официант": ("🍽 <b>Столик №{n}</b>\n\nОтнеси блюда клиенту {t}", "принести заказ"),
    "таксист": ("🚕 <b>Вызов №{n}</b>\n\nПассажир {t} ждёт такси. Адрес: {place}", "довезти"),
    "повар": ("🍳 <b>Заказ №{n}</b>\n\nПриготовь блюдо для клиента {t}", "приготовить"),
    "машинист": ("🚆 <b>Рейс №{n}</b>\n\nПассажир {t} едет до станции «{place}»", "довезти"),
    "стюардесса": ("🛎 <b>Борт №{n}</b>\n\nПассажир {t} просит: {place}", "обслужить"),
    "врач": ("🩺 <b>Приём №{n}</b>\n\nПациент · {t}\nЖалобы · {place}", "осмотреть"),
}


PLACES_TAXI = ["вокзал", "аэропорт", "торговый центр", "университет", "парк", "набережная"]


PLACES_STATION = ["Центральная", "Северная", "Речной вокзал", "Заводская", "Лесная", "Площадь Мира"]


PLACES_SERVICE = ["воду", "плед", "обед", "наушники", "сок", "подушку"]


PLACES_DOC = ["болит голова", "кашель", "температура", "болит горло", "слабость", "насморк"]


FISH = ["щука", "карась", "окунь", "лещ", "судак", "сом", "плотва", "налим"]


WORDS = ["пылесос", "швабра", "ведро", "тряпка", "веник", "мусор", "метла", "порошок", "губка"]


MATH_FLAVOR = {"адвокат": "⚖️ <b>Дело №{n}</b>\n\nПодсчитай сумму иска: {q}", "сварщик": "🔥 <b>Шов №{n}</b>\n\nРассчитай ток: {q}", "продавец": "🛒 <b>Касса</b>\n\nПосчитай сумму чека: {q}", "программист": "💻 <b>Баг №{n}</b>\n\nРеши пример: {q}",
               "пилот": "✈️ <b>Расчёт топлива</b>\n\n{q}", "директор": "📊 <b>Смета</b>\n\nПроверь расчёт и подпиши смету: {q}",
               "инженер": "🔧 <b>Чертёж №{n}</b>\n\nРассчитай нагрузку: {q}"}


# тематические задания «напиши слово» для профессий без счёта: (шаблон, слова)
THEMED = {
    "грузчик":     ("📦 <b>Склад №{n}</b>\n\nНапиши «{w}», чтобы подтвердить погрузку.", ["паллета", "ящик", "тележка", "коробка", "контейнер", "накладная"]),
    "дизайнер":    ("🎨 <b>Макет №{n}</b>\n\nНапиши «{w}», чтобы отправить макет заказчику.", ["макет", "шрифт", "палитра", "логотип", "баннер", "градиент"]),
    "стример":     ("🎥 <b>Стрим №{n}</b>\n\nПоприветствуй чат. Напиши «{w}».", ["донат", "подписчики", "эфир", "чат", "реклама", "трансляция"]),
    "бариста":     ("☕ <b>Заказ №{n}</b>\n\nНапиши «{w}», чтобы добавить напиток в чек.", ["латте", "капучино", "эспрессо", "раф", "американо", "мокко"]),
    "монтажёр":    ("🎬 <b>Монтаж №{n}</b>\n\nНапиши «{w}», чтобы завершить монтаж.", ["монтаж", "дубль", "склейка", "кадр", "титры", "переход", "таймлайн"]),
    "тестировщик": ("🐞 <b>Баг-репорт №{n}</b>\n\nНапиши «{w}», чтобы сообщить об ошибке.", ["баг", "дефект", "регресс", "релиз", "сборка", "тесткейс"]),
}


def _math_task(job):
    r = random
    if job == "продавец":
        a, b, c = r.randint(20, 200), r.randint(10, 90), r.randint(5, 60)
        return f"{a} + {b} + {c} = ?", a + b + c
    if job == "программист":
        x, y, z = r.randint(6, 19), r.randint(3, 9), r.randint(1, 30)
        return f"{x} × {y} − {z} = ?", x * y - z
    if job == "пилот":
        c, k, d = r.randint(3, 9), r.randint(10, 40), r.randint(5, 50)
        return f"{c * k} ÷ {c} + {d} = ?", k + d
    x, y, z = r.randint(12, 40), r.randint(11, 30), r.randint(100, 900)
    return f"{x} × {y} + {z} = ?", x * y + z


def tag_user(row):
    return "@" + row["username"] if row["username"] else link(row["user_id"], row["name"])


def open_task(uid):
    return db.execute("SELECT * FROM job_tasks WHERE user_id=?", (uid,)).fetchone()


# ---------- питомцы ----------
def my_pets(uid):
    ids = [uid]
    p = pair_of(uid)
    if p and is_married(p):
        ids.append(partner_of(p, uid))
    return db.execute(f"SELECT * FROM pets WHERE owner IN ({','.join('?' * len(ids))})", ids).fetchall()


BUILTIN_JOBS = set(JOBS)


def load_custom_jobs():
    for r in db.execute("SELECT * FROM custom_jobs").fetchall():
        try:
            req = json.loads(r["req"] or "{}")
        except Exception:
            req = {}
        JOBS[r["key"]] = (r["name"], r["pay"], r["cd"], req)


# ---------- карьера: должность растёт со сменами ----------
CAREER_BONUS = 12      # бонус за повышение = это число × номер звания
MAX_SHIFTS_DAY = 14     # максимум смен в сутки
MIN_CD_H = 1.3         # пауза между сменами не меньше стольких часов
TOP_BASE, TOP_DIV = 110, 1.7   # «крутые» профессии (база от 100): зарплата в 1,7 раза меньше
CAREER = [(0, "Стажёр"), (10, "Специалист"), (30, "Старший"), (70, "Эксперт"), (150, "Мастер")]


def career_title(shifts):
    t = CAREER[0][1]
    for n, name in CAREER:
        if shifts >= n:
            t = name
    return t


def career_next(shifts):
    return next(((n, nm) for n, nm in CAREER if n > shifts), None)
