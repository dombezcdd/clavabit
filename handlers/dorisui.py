"""Совместный холст. Партии живут до перезапуска, рейтинг хранится в SQLite."""
import asyncio
import logging
import os
import random
import secrets
import time
from pathlib import Path

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as KB, WebAppInfo
from config import ALLOWED
from core.utils import disp
from database.db import db

log = logging.getLogger(__name__)
URL = os.getenv("DORISUI_URL", "https://bot-1794125288-7371-bloya.bothost.tech").rstrip("/")
MODES = ["Лёгкая", "Обычная", "Сложная"]
CATS = ["Животные", "Еда", "Предметы", "Космос"]
WORDS = [
    [
        "Кот Панда Кит Лиса Заяц Слон Тигр Жираф Собака",
        "Енот Павлин Верблюд Дельфин Пингвин Барсук Бобёр Медуза Кенгуру",
        "Броненосец Хамелеон Утконос Муравьед Лемур Капибара Саламандра Дикобраз Богомол"
    ],
    [
        "Торт Груша Пицца Сыр Яблоко Банан Арбуз Хлеб Гриб",
        "Пельмени Авокадо Круассан Бургер Оладьи Попкорн Конфета Омлет Картошка",
        "Рататуй Тирамису Артишок Гуакамоле Пахлава Лазанья Брускетта Эклер Сырники"
    ],
    [
        "Зонт Мяч Ключ Кружка Стул Часы Дом Книга Лампа",
        "Чемодан Будильник Гитара Чайник Велосипед Компас Рюкзак Телефон Корабль",
        "Метроном Калейдоскоп Секундомер Микроскоп Штопор Проектор Бумеранг Камертон Клавесин"
    ],
    [
        "Луна Ракета Звезда Солнце Земля Марс Планета НЛО Сатурн",
        "Комета Спутник Космонавт Астероид Телескоп Метеорит Шлем Скафандр Луноход",
        "Созвездие Обсерватория Невесомость Галактика Затмение Туманность Орбита Сверхновая Планетарий"
    ]
]
games = {}
ready = False


def token():
    return secrets.token_urlsafe(24)


def roll(g):
    pool = WORDS[g["cat"]][g["mode"]].split()
    g["choices"] = random.sample([w for w in pool if w not in g["choices"]], 1 if g["mode"] else 3)
    g["word"] = g["choices"][0]


def lobby(g):
    def btn(label, key):
        return B(label, callback_data=f"doi:{g['id']}:{key}")
    names = ", ".join(g["players"].values())
    text = (f"🎨 Дорисуй · {len(g['players'])}/15\n\n{names}\n\n"
            "Один холст на всех. Первый художник знает слово, остальные продолжают рисунок вслепую. "
            "Пишите догадки в чат. На ход 60 секунд.\n\n"
            "Ведущий меняет сложность и тему кнопками. Для старта нужно минимум двое.")
    return text, KB([[btn(MODES[g["mode"]], "mode"), btn(CATS[g["cat"]], "cat")],
                     [btn("Участвовать", "join"), btn("Выйти", "leave")],
                     [btn("Начать", "go"), btn("Отменить", "stop")]])


def find(gid):
    return next((g for g in games.values() if g["id"] == gid), None)


def artist(g):
    return list(g["players"])[g["i"]]


def advance(g):
    g.update(i=g["i"]+1, key=token(), until=time.monotonic()+60, pending=False,
             lines=[], seq=0, size=0, locked=False)
    g["rev"] += 1


async def announce(bot, g):
    if games.get(g["chat"]) is not g:
        return
    kb = KB([[B("🎨 Рисовать", url=f"https://t.me/{bot.username}?start=doi_{g['id']}"),
              B("Смотреть", url=f"{URL}/dorisui#{g['view']}")]])
    await bot.send_message(g["chat"], f"✏️ Ход {g['i']+1}/{len(g['players'])} · {g['players'][artist(g)]}\n"
                           f"{CATS[g['cat']]} · {MODES[g['mode']]} · 60 сек.\n"
                           "Смотри холст и пиши ответ сюда. Художник открывает холст через ЛС бота.",
                           reply_markup=kb)


async def button(update, context):
    q = update.callback_query
    uid = q.from_user.id
    _, gid, op = q.data.split(":")
    g = find(gid)
    if not g or g["i"] >= 0 or update.effective_chat.id != g["chat"]:
        return await q.answer("Набор уже закрыт")
    host = next(iter(g["players"]))
    if op == "join":
        if uid not in g["players"] and len(g["players"]) >= 15:
            return await q.answer("Все места заняты")
        if uid in g["players"]:
            return await q.answer("Ты уже в игре")
        g["players"][uid] = disp(q.from_user)[:32]
    elif op == "leave":
        if uid == host:
            return await q.answer("Ведущий может отменить игру")
        if not g["players"].pop(uid, None):
            return await q.answer("Ты не в игре")
    elif uid != host:
        return await q.answer("Только для ведущего")
    elif op == "stop":
        games.pop(g["chat"])
        await q.answer()
        return await q.edit_message_text("Игра отменена")
    elif op == "go":
        if len(g["players"]) < 2:
            return await q.answer("Нужно минимум двое")
        roll(g)
        advance(g)
        await q.answer()
        await announce(context.bot, g)
        return await q.edit_message_text("🎨 Дорисуй · игра началась")
    elif op in ("cat", "mode"):
        g[op] = (g[op]+1) % (4 if op == "cat" else 3)
    else:
        return await q.answer()
    await q.answer()
    text, kb = lobby(g)
    await q.edit_message_text(text, reply_markup=kb)


async def private(update, gid):
    g = find(gid)
    msg = update.effective_message
    if not g or g["i"] < 0 or artist(g) != update.effective_user.id or g["pending"] or time.monotonic() >= g["until"]:
        return await msg.reply_text("Сейчас не твой ход. Открой «Смотреть» в группе.")
    kb = KB([[B("Открыть холст", web_app=WebAppInfo(url=f"{URL}/dorisui#{g['key']}"))]])
    await msg.reply_text("Твой ход! Эта кнопка действует до конца хода.", reply_markup=kb, protect_content=True)


def ranking(chat):
    return db.execute("SELECT name,points FROM dorisui_scores WHERE chat=? ORDER BY points DESC,uid LIMIT 10",
                      (chat,)).fetchall()


async def handle(update, context, low):
    chat, user, msg = update.effective_chat.id, update.effective_user, update.effective_message
    if chat not in ALLOWED or msg.sender_chat:
        return False
    g = games.get(chat)
    if low in ("дорисуй", "дорисуй стоп", "топ художников") and not ready:
        await msg.reply_text("Холст недоступен. Проверь запуск «Дорисуй» в логах.")
    elif low == "топ художников":
        rows = ranking(chat)
        await msg.reply_text("🎨 Топ художников\n\n" + ("\n".join(f"{i}. {name} · {pts}" for i, (name, pts)
                             in enumerate(rows, 1)) or "Пока нет результатов"))
    elif low == "дорисуй стоп" and g:
        if user.id != next(iter(g["players"])):
            await msg.reply_text("Остановить игру может ведущий.")
        else:
            games.pop(chat)
            await msg.reply_text("Игра остановлена.")
    elif low == "дорисуй":
        if g:
            await msg.reply_text("Игра уже идёт. Ведущий может написать «дорисуй стоп».")
        else:
            g = dict(id=token(), view=token(), chat=chat, players={user.id: disp(user)[:32]},
                     i=-1, cat=0, mode=0, choices=[], rev=0, base=[], drawn=set(), until=time.monotonic()+300)
            text, kb = lobby(g)
            games[chat] = g
            try:
                await msg.reply_text(text, reply_markup=kb)
            except Exception:
                games.pop(chat, None)
                raise
    elif (g and g["i"] >= 0 and user.id != next(iter(g["players"])) and
          (g["base"] or g["lines"]) and low.replace("ё","е") == g["word"].lower().replace("ё","е")
          and not msg.forward_origin and not msg.via_bot and time.monotonic() < g["until"]):
        games.pop(chat)
        if g["lines"]:
            g["drawn"].add(artist(g))
        with db:
            for uid in g["drawn"]:
                db.execute("INSERT INTO dorisui_scores VALUES(?,?,?,10) ON CONFLICT(chat,uid) DO UPDATE "
                           "SET name=excluded.name,points=points+10", (chat, uid, g["players"][uid]))
        await msg.reply_text(f"🎉 {disp(user)} угадал(а)! Ответ · {g['word']}\n"
                             "Каждому художнику по 10 очков. Рейтинг · топ художников")
    else:
        return False
    return True

def apply_action(g, data):
    op = data.get("op")
    if op in ("roll", "choose"):
        if g["i"] or g["locked"]:
            return False
        if op == "roll":
            roll(g)
        elif data.get("word") in g["choices"]:
            g["word"] = data["word"]
        else:
            return False
    elif op == "save":
        lines = data.get("lines")
        if not isinstance(lines, list) or len(lines) > 400:
            return False
        size = 0
        for line in lines:
            if not isinstance(line, list) or len(line) < 4 or len(line)%2:
                return False
            size += len(line)
            if (size > 16000 or not all(type(v) is int and 0 <= v <= 1200 for v in line)
                    or line[0] > 8 or not 3 <= line[1] <= 48):
                return False
        g["lines"] = lines
        g["locked"] |= bool(lines)
    elif op == "pass":
        g["pending"] = True
    else:
        return False
    g["rev"] += 1
    return True


async def serve(app):
    from aiohttp import web
    page = Path(__file__).resolve().parents[1].joinpath("dorisui.html").read_text("utf8")

    async def html(request):
        return web.Response(text=page, content_type="text/html", headers={"Referrer-Policy":"no-referrer"})

    async def api(request):
        key = request.headers.get("X-Game")
        g = next((v for v in games.values() if v["i"] >= 0 and key in (v["view"], v["key"])), None)
        if not g:
            raise web.HTTPGone()
        edit = key == g["key"]
        if request.method == "POST":
            if not edit or g["pending"] or time.monotonic() >= g["until"]:
                raise web.HTTPForbidden()
            try:
                data = await request.json()
            except ValueError:
                raise web.HTTPBadRequest()
            if not isinstance(data, dict) or data.get("rev") != g["rev"] or not apply_action(g, data):
                raise web.HTTPConflict()
        state = dict(rev=g["rev"], left=max(0, round(g["until"]-time.monotonic())),
                     i=g["i"], players=list(g["players"].values()), edit=edit, pending=g["pending"],
                     theme=CATS[g["cat"]], mode=MODES[g["mode"]])
        if edit and not g["i"]:
            state.update(word=g["word"], choices=g["choices"], locked=g["locked"])
        if request.query.get("rev") != str(g["rev"]) and request.method == "GET":
            state.update(base=g["base"], lines=g["lines"])
        return web.json_response(state, headers={"Cache-Control":"no-store"})

    server = web.Application(client_max_size=100000)
    server.router.add_get("/dorisui", html)
    server.router.add_get("/dorisui/state", api)
    server.router.add_post("/dorisui/state", api)
    runner = web.AppRunner(server, access_log=None)
    await runner.setup()
    try:
        port = int(os.getenv("DORISUI_PORT") or os.getenv("PORT") or 3000)
        await web.TCPSite(runner, "0.0.0.0", port).start()
        print(f"Дорисуй · порт {port}", flush=True)
        return runner
    except Exception:
        await runner.cleanup()
        raise


async def tick(bot):
    for chat, g in list(games.items()):
        if games.get(chat) is not g or (not g.get("pending") and time.monotonic() < g["until"]):
            continue
        if g["i"] < 0:
            games.pop(chat)
            await bot.send_message(chat, "Набор в «Дорисуй» закрыт. Начать заново · дорисуй")
            continue
        if g["lines"]:
            g["drawn"].add(artist(g))
            g["base"].extend(g["lines"])
        if g["i"]+1 == len(g["players"]):
            games.pop(chat)
            await bot.send_message(chat, f"Время вышло! Слово · {g['word']}")
        else:
            advance(g)
            await announce(bot, g)


async def watch(app):
    global ready
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS dorisui_scores(chat INTEGER, uid INTEGER, name TEXT, "
                       "points INTEGER, PRIMARY KEY(chat,uid))")
        runner = await serve(app)
    except Exception:
        log.exception("Дорисуй: не удалось запустить холст")
        return
    ready = True
    try:
        while True:
            await asyncio.sleep(.5)
            try:
                await tick(app.bot)
            except Exception:
                log.exception("Дорисуй: переход хода")
    finally:
        ready = False
        await runner.cleanup()
