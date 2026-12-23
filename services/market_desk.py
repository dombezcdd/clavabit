"""Two optional story angles. Votes affect the chat report only."""
from datetime import datetime
from html import escape
import re

from telegram import InlineKeyboardButton
from services.market_stories import recent

ANGLES = {
    0: (  # SVD / SLM
        "Куда отправим корреспондента?", "В лабораторию", "На склад",
        "На стенде чипы грели игрой про кота. Рекорд в 12 часов поставил стажёр, который забыл её выключить.",
        "На складе нашли коробки с логотипами обеих фирм. У них один поставщик упаковки."),
    1: (  # SOZ / SLB
        "Как проверим ночную доставку?", "Закажем лёд", "Поедем с курьером",
        "Лёд доехал целым. А вот бумажный пакет пришлось нести в миске.",
        "Больше всего времени курьер потратил на поиск подъезда. На доме было три таблички с разными номерами."),
    2: (  # SPP / SDG
        "Что покажем с фестиваля?", "За кулисами", "Что в пакетах",
        "В костюме лягушки дежурят по двое. Один танцует, второй подсказывает, где край сцены.",
        "На обратной стороне значка нашли крошечную собаку. Художник оставил привет второму финалисту."),
    3: (  # STS / SYX
        "Куда проложим маршрут?", "До дома", "За город",
        "Навигатор подвёл нас к дому с точностью до метра. Только с другой стороны забора.",
        "На объездной обе карты поспорили о названии деревни. Местные называют её третьим именем."),
    4: (  # SBN / SLC
        "Что проверим в метро?", "Пересадку", "Забытые вещи",
        "За пять минут между поездами мы успели сменить линию. Редактор с чемоданом всё ещё ищет лифт.",
        "В бюро находок лежат 14 одинаковых чёрных зонтов. На одном подписано «точно мой»."),
    5: (  # SBX / SOZ
        "Какой эксперимент устроим у метро?", "Гонка за кофе", "Тест вслепую",
        "Пешеход обогнал коллегу на самокате. Всё решил светофор у кофейни.",
        "Из шести человек только один узнал свой кофе. Он единственный заказал чай."),
    6: (  # SPL / SVD
        "Что включим на новом планшете?", "Тяжёлую игру", "Рисовалку",
        "Игра загрузилась за восемь секунд. Выбор причёски для героя занял ещё 40 минут.",
        "Перо различает даже лёгкий нажим. Художник нарисовал муху, которую потом пытались согнать с экрана."),
    7: (  # SGM / SPP
        "Как будем решать головоломку?", "Всем офисом", "Спросим новичка",
        "Семь человек заполнили доску формулами. Ответ прятался в первых буквах условия.",
        "Новичок повернул картинку вверх ногами. Именно так на ней читалось спрятанное слово."),
    8: (  # SLB / SYX
        "Что введём в поиск магазина?", "С опечаткой", "Очень странное",
        "По запросу «наушнки» поиск узнал товар. А «наушники для тишины» привели нас к берушам.",
        "На запрос «подарок тому, у кого всё есть» магазин показал пустую полку. Теперь она в избранном."),
    9: (  # SLM / SPL
        "Что хотим узнать о складном экране?", "Сгиб видно?", "Влезет в карман?",
        "Сгиб почти не виден на видео. Под лампой он делит фотографию кота ровно пополам.",
        "В карман телефон поместился. Сесть с ним получилось только со второй попытки."),
    10: (  # SLC / SGM
        "Что посмотрим у коллекционеров?", "Первый значок", "Секретный набор",
        "Самым первым значком была кнопка «ОК». Дизайнер забыл убрать её перед запуском.",
        "Если поставить рядом четыре значка с видами города, получится карта старой трамвайной линии."),
    11: (  # SDG / SBX
        "Кого возьмём на открытие кафе?", "Корги", "Трёх такс",
        "Корги выбрал место у двери и за час встретил всех посетителей. Ему уже сделали бейдж.",
        "Три таксы не поделили одну подушку. Владелец сдвинул кресла и объявил это диваном."),
    12: (  # SYX / STS
        "Что проверим в городском такси?", "Время подачи", "Плейлист",
        "Машина приехала раньше, чем мы спустились с пятого этажа. Водителем оказался наш сосед.",
        "За 20 минут водитель трижды сменил жанр. Во всех трёх песнях пел один и тот же человек."),
    13: (  # SVD / SBN
        "Что узнаем о новом дата-центре?", "Куда идёт тепло", "Насколько шумно",
        "Тёплый воздух отвели в соседнюю теплицу. На первом ящике помидоров написали «Облачный урожай».",
        "Из гула вентиляторов звукорежиссёр собрал бит. Теперь его слышно на линии ожидания техподдержки."),
    14: (  # SOZ / SLB
        "Что проверить на старте продаж?", "Очередь", "Комплектацию",
        "Первый в очереди пришёл за телефоном. К обеду он уже вёл список желающих купить консоль.",
        "В коробке нашлась бумажная карта игрового мира. За час её успели повесить на стену в магазине."),
    15: (  # SPP / SGM
        "Что спрятано в наборе стикеров?", "Мелкие детали", "Тайная фраза",
        "На каждом стикере часы показывают разное время. По ним можно собрать один день персонажа.",
        "Первые буквы подписей сложились в «ПОРА СПАТЬ». Разгадали это в три часа ночи."),
    16: (  # SBX / SLC
        "Как испытаем карту кофейни?", "Офлайн", "Семьёй",
        "Без интернета заказ сохранился на кассе. Чек пришёл вместе с остальными уведомлениями в лифте.",
        "В семейном профиле все четверо назвали себя «Папа». Кофе пришлось распределять по почерку на стаканах."),
    17: (  # STS / SPL
        "Что испытаем в салоне Stesla?", "Голосовой поиск", "Связь с музыкой",
        "На просьбу «включи что-нибудь тихое» система нашла двухчасовую запись дождя по крыше.",
        "В машине сохранился плейлист инженеров. Первая композиция называется «Проверка левой колонки»."),
    18: (  # SLB / SDG
        "Что ищем в зоомагазине?", "Выбор кота", "Самую тихую игрушку",
        "Коту предложили три лежанки. Он выбрал коробку, в которой их привезли.",
        "Тихую игрушку нашли быстро. Громче всех оказалась упаковка с надписью «открывать бесшумно»."),
}

DURATION = 90 * 60


def cutoff(story, tz):
    # Display and enforce the same minute, including a date rollover.
    return datetime.fromtimestamp(story.started + DURATION, tz).replace(second=0, microsecond=0)


def prompt(story, tz):
    question, left, right, *_ = ANGLES[story.episode]
    deadline = cutoff(story, tz)
    text = f"<b>{escape(question)}</b>\nДо {deadline:%H:%M} МСК · выбор можно изменить"
    prefix = f"stk:desk:{story.number}:"
    rows = [[InlineKeyboardButton(left, callback_data=prefix+"0"),
             InlineKeyboardButton(right, callback_data=prefix+"1")],
            [InlineKeyboardButton("Как голосует чат?", callback_data=prefix+"stats")]]
    return text, rows


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS market_desk(
        chat INTEGER PRIMARY KEY, story INTEGER NOT NULL, mid INTEGER NOT NULL,
        deadline INTEGER NOT NULL, closed INTEGER DEFAULT 0,
        left_votes INTEGER DEFAULT 0, right_votes INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS market_desk_votes(
        chat INTEGER NOT NULL, uid INTEGER NOT NULL, choice INTEGER NOT NULL CHECK(choice IN(0,1)),
        PRIMARY KEY(chat,uid))""")


def register(db, key, mid, deadline):
    """Called inside the same transaction that records the root message."""
    chat, number, _ = key
    setup(db)
    db.execute("DELETE FROM market_desk_votes WHERE chat=?", (chat,))
    db.execute("INSERT OR REPLACE INTO market_desk(chat,story,mid,deadline) VALUES(?,?,?,?)",
               (chat, number, mid, deadline))


def counts(db, chat):
    n, b = db.execute("SELECT COUNT(*),COALESCE(SUM(choice),0) FROM market_desk_votes WHERE chat=?",
                      (chat,)).fetchone()
    return n-b, b


def poll(db, chat):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_desk'").fetchone():
        return None
    return db.execute("SELECT story,mid,deadline,closed,left_votes,right_votes FROM market_desk WHERE chat=?",
                      (chat,)).fetchone()


def close_due(db, chat, current, story):
    """Keep only two totals once voting is over, including after an outage."""
    row = poll(db, chat)
    if not row or row[3]:
        return
    if (story and story.number == row[0] and story.phase < 2 and
            current.timestamp() < row[2]):
        return
    with db:
        a, b = counts(db, chat)
        updated = db.execute("UPDATE market_desk SET closed=1,left_votes=?,right_votes=? "
                             "WHERE chat=? AND story=? AND closed=0", (a,b,chat,row[0]))
        if updated.rowcount:
            db.execute("DELETE FROM market_desk_votes WHERE chat=?", (chat,))
            return row[0], row[1]


def result(db, chat, story):
    row = poll(db, chat)
    if not row or row[0] != story.number or not row[3] or not (row[4]+row[5]):
        return ""
    a, b = row[4], row[5]
    _, first, second, left, right = ANGLES[story.episode]
    parts = ["<b>🎙 Выбор чата</b>", f"{escape(first)} · {a}\n{escape(second)} · {b}"]
    if a == b:
        parts.append("Поровну! Проверили оба варианта.")
    if a >= b:
        parts.append(escape(left))
    if b >= a:
        parts.append(escape(right))
    return "\n\n".join(parts)


async def answer(q, db, chat, current):
    match = re.fullmatch(r"stk:desk:([1-9][0-9]{0,17}):(0|1|stats)", q.data or "")
    if (not match or not q.message or q.message.chat_id != chat
            or not q.from_user or q.from_user.is_bot):
        return await q.answer("Голосование доступно в основном чате.")
    number, action = int(match[1]), match[2]
    row = poll(db, chat)
    story = next(iter(recent(db,1)), None)
    if (not row or row[0] != number or row[1] != q.message.message_id or row[3]
            or current.timestamp() >= row[2] or not story or story.number != number
            or story.phase >= 2 or story.episode not in ANGLES):
        return await q.answer("Голосование закрыто.")
    choices = ANGLES[story.episode][1:3]
    uid = q.from_user.id
    mine = db.execute("SELECT choice FROM market_desk_votes WHERE chat=? AND uid=?", (chat,uid)).fetchone()
    if action == "stats":
        a, b = counts(db, chat)
        label = f"{choices[0]} · {a}\n{choices[1]} · {b}"
        if mine:
            label += "\n\nТвой выбор · " + choices[mine[0]]
        return await q.answer(label, show_alert=True, cache_time=0)
    choice = int(action)
    if mine and mine[0] == choice:
        return await q.answer("Ты уже выбрал этот вариант.")
    with db:
        db.execute("INSERT INTO market_desk_votes VALUES(?,?,?) ON CONFLICT(chat,uid) "
                   "DO UPDATE SET choice=excluded.choice", (chat,uid,choice))
    return await q.answer(("Выбор изменён" if mine else "Голос учтён") + " · " + choices[choice], cache_time=0)
