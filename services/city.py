"""Вымышленный город Clavabit. Публичный выпуск не содержит данных подписчиков."""
import base64
import json
import re
from datetime import datetime, timedelta
from html import escape
from urllib.parse import urljoin

from services.market_stories import recent

# Тикер, компания, район, здание, директор, описание, команда, достижение, штат, цвет.
COMPANIES = {
    "SVD": ("Svidia", "Технопарк", "Лаборатория чипов", "Марк Лин", "Проверяет процессоры на перегрев, прежде чем отправить их на сборку ноутбуков.", "инженеры и испытатели", "Первый чип для карманного проектора", 86, "#98ce95"),
    "SPL": ("Sapple", "Технопарк", "Студия устройств", "Лиза Ким", "Здесь собирают первые версии телефонов и решают, какие кнопки переживут следующий выпуск.", "дизайнеры и инженеры", "Планшет, который работает целый учебный день", 64, "#c6b5fb"),
    "SLM": ("Slamsung", "Технопарк", "Фабрика экранов", "Илья Ветров", "В лаборатории складывают один экран тысячи раз, чтобы найти слабое место на сгибе.", "технологи и испытатели", "Гибкая панель для городских остановок", 112, "#8cb9f0"),
    "SLC": ("SlavCoin", "Центр", "Бюро городских сервисов", "Ника Мир", "Объединяет городские карты, значки и пропуска в одном приложении.", "разработчики и аналитики", "Единый пропуск на городские выставки", 34, "#e8c387"),
    "SLB": ("Slavbrries", "Набережная", "Главный склад", "Алёна Лист", "Каждую посылку взвешивают, фотографируют и отправляют по одной из семи лент.", "сортировщики и логисты", "Самый большой пункт выдачи у реки", 138, "#d496c8"),
    "SOZ": ("SOzon", "Набережная", "Центр доставки", "Даня Вэй", "Ночная смена проверяет маршруты, по которым завтра поедут курьеры.", "курьеры и диспетчеры", "Доставка на оба берега в одну смену", 96, "#86cfcd"),
    "STS": ("Stesla", "Набережная", "Испытательный трек", "Саша Кравц", "Здесь тестируют электромобили на мокром асфальте и в тесных дворах.", "механики и пилоты", "Первый тихий шаттл для набережной", 74, "#ef938d"),
    "SYX": ("Syandex", "Центр", "Дом картографии", "Мира Рай", "Картографы отмечают проходы через дворы, новые мосты и перекрытые улицы.", "картографы и редакторы", "Пешеходная карта всех четырёх районов", 57, "#e9ad77"),
    "SBX": ("Starbax", "Центр", "Первая кофейня", "Яна Фокс", "Пробные партии кофе дегустируют утром. Любимый сорт гостей попадает в меню всей сети.", "бариста и обжарщики", "Первая кофейня с библиотекой", 42, "#83c6a9"),
    "SBN": ("Sberbarn", "Центр", "Расчётное бюро", "Тим Ян", "Проверяет работу проездных и терминалов на городских маршрутах.", "инженеры и операторы", "Оплата пересадки одним касанием", 81, "#93ccb4"),
    "SDG": ("DogeSlav", "Парк", "Клуб собаководов", "Соня Барк", "Делает значки с городскими питомцами и устраивает прогулки для друзей клуба.", "волонтёры и иллюстраторы", "Открытая площадка для собак у пруда", 21, "#efc581"),
    "SPP": ("PepeSlav", "Парк", "Дом стикеров", "Лёва Пикс", "Авторы собирают шутки из чата и превращают их в стикеры для фестиваля.", "иллюстраторы и редакторы", "Первая выставка мемов на открытом воздухе", 28, "#a3d08e"),
    "SGM": ("SigmaCoin", "Парк", "Клуб головоломок", "Ева Норд", "Здесь сочиняют загадки и прячут подсказки в городских вывесках.", "авторы и тестировщики", "Квест, который проходит через весь город", 17, "#b7b2e8"),
}
INCIDENTS = (
    ("SOZ", "На набережной развели мост", "Ночные курьеры меняют маршрут. В центре доставки собирают посылки для первого рейса после открытия.", "Мост снова открыт. Курьеры разобрали скопившиеся посылки."),
    ("SVD", "В технопарке отключился свет", "Лаборатория перешла на резервное питание. Испытания новой партии перенесли.", "Свет вернули. Испытательные стенды снова работают."),
    ("SPP", "Фестиваль переехал под крышу", "Ливень сорвал показ на открытой площадке. Художники переносят работы в Дом стикеров.", "Гости нашли новый зал. Выставка открылась в Доме стикеров."),
    ("SYX", "На картах исчезла улица", "После обновления навигатор перестал видеть короткий путь к парку. Картографы сверяют адреса.", "Улица вернулась на карту. Маршрут снова проходит через сквер."),
    ("SLM", "На заводе остановили одну линию", "Камера заметила на экранах странные полосы. Технологи проверяют оборудование.", "Полосы оказались отражением лампы. Линию запустили."),
    ("SBX", "Кофейня без кофемашины", "В главной кофейне сломалась помпа. Бариста готовят всё вручную.", "Запасная помпа подошла. Очередь в кофейне разошлась."),
    ("STS", "На треке заметили незваного гостя", "Заезд отложили, пока механики ищут на трассе маленького ежа.", "Ежа вернули в парк. Испытания продолжились."),
    ("SGM", "У финальной загадки два ответа", "Участники квеста нашли второй путь к финишу. Организаторы проверяют оба маршрута.", "Засчитали оба ответа. Второй маршрут останется в следующем квесте."),
)
PAPER_HOUR = 10
INCIDENT_HOUR = 17
PRESS_MINUTES = 30


def setup(db):
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS city_follow(
            uid INTEGER, sym TEXT, since INTEGER, PRIMARY KEY(uid,sym))""")
        db.execute("CREATE INDEX IF NOT EXISTS city_follow_sym ON city_follow(sym,uid)")
        db.execute("""CREATE TABLE IF NOT EXISTS city_press(
            id INTEGER PRIMARY KEY AUTOINCREMENT, sym TEXT NOT NULL, topic TEXT NOT NULL,
            starts INTEGER NOT NULL, owner INTEGER NOT NULL, canceled INTEGER DEFAULT 0)""")
        db.execute("CREATE INDEX IF NOT EXISTS city_press_at ON city_press(starts)")
        db.execute("""CREATE TABLE IF NOT EXISTS city_delivery(
            dest INTEGER, item TEXT, ts INTEGER, status TEXT, due INTEGER DEFAULT 0,
            mid INTEGER, PRIMARY KEY(dest,item))""")
        db.execute("CREATE INDEX IF NOT EXISTS city_delivery_ts ON city_delivery(ts)")


def following(db, uid):
    return {row[0] for row in db.execute("SELECT sym FROM city_follow WHERE uid=?", (uid,))}


def follow(db, uid, sym, on, ts):
    if sym not in COMPANIES:
        raise ValueError("Такой компании нет.")
    with db:
        if on:
            db.execute("INSERT OR IGNORE INTO city_follow VALUES(?,?,?)",(uid,sym,ts))
        else:
            db.execute("DELETE FROM city_follow WHERE uid=? AND sym=?",(uid,sym))


def agenda(db, ts, limit=8):
    return db.execute("""SELECT id,sym,topic,starts,owner FROM city_press
        WHERE starts>? AND canceled=0 ORDER BY starts LIMIT ?""",
        (ts-PRESS_MINUTES*60,limit)).fetchall()


def schedule(db, sym, topic, starts, owner, ts):
    if sym not in COMPANIES or not 1<=len(topic)<=72 or not topic.strip():
        raise ValueError("Проверь компанию и тему, до 72 символов.")
    if not ts+30 <= starts <= ts+366*86400:
        raise ValueError("Выбери время в будущем, не дальше года.")
    with db:
        saved = db.execute("""INSERT OR IGNORE INTO city_press(sym,topic,starts,owner)
            SELECT ?,?,?,? WHERE NOT EXISTS(
                SELECT 1 FROM city_press WHERE canceled=0 AND starts>? AND starts<?)""",
            (sym,topic,starts,owner,starts-PRESS_MINUTES*60,starts+PRESS_MINUTES*60))
        if not saved.rowcount:
            raise ValueError("На это время уже есть встреча или подтверждение устарело.")
        return saved.lastrowid


def cancel(db, number, ts):
    with db:
        return bool(db.execute("""UPDATE city_press SET canceled=1
            WHERE id=? AND starts>? AND canceled=0""",(number,ts)).rowcount)


def incident(current):
    start = current.replace(hour=INCIDENT_HOUR,minute=0,second=0,microsecond=0)
    if current < start:
        start -= timedelta(days=1)
    return (start.date().toordinal() % len(INCIDENTS), int(start.timestamp()))


def issue(db, chat, current):
    yesterday = (current.date()-timedelta(days=1)).isoformat()
    counts = None
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chat_messages'").fetchone():
        counts = list(db.execute("SELECT COUNT(*),COUNT(DISTINCT uid) FROM chat_messages WHERE chat=? AND day=?",
                                 (chat,yesterday)).fetchone())
    ts = int(current.timestamp())
    items = [[s.episode,s.branch,s.updated] for s in recent(db,3) if ts-86400<s.updated<=ts]
    press = [[sym,topic,at] for _,sym,topic,at,_ in agenda(db,ts,2)]
    data = dict(t=ts, counts=counts, news=items, press=press, event=incident(current))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='social_talk'").fetchone():
        row = db.execute("""SELECT id FROM social_talk WHERE chat=? AND phase='published' AND closed>?
                            ORDER BY closed DESC,id DESC LIMIT 1""",(chat,ts-86400)).fetchone()
        if row:
            data["interview"] = row[0]
    return data


def link(exchange_url, username, snapshot, page):
    if not re.fullmatch(r"[A-Za-z0-9_]{3,32}", username or ""):
        raise ValueError("Имя бота недоступно")
    info = dict(snapshot, user=username, page=page)
    data = json.dumps(info,ensure_ascii=False,separators=(",",":")).encode()
    return urljoin(exchange_url, "city.html")+"#c="+base64.urlsafe_b64encode(data).decode().rstrip("=")


def newspaper(snapshot, zone):
    from services.market_stories import STORIES
    n = datetime.fromtimestamp(snapshot["t"],zone)
    lines = [f"🗞 <b>Городская газета</b> · {n:%d.%m}"]
    for episode,branch,stamp in snapshot["news"]:
        a,b,*_ = STORIES[episode]
        lines.append(f"<b>{a} и {b}</b>\n"+escape(STORIES[episode][2+branch]))
    if not snapshot["news"]:
        lines.append("Пока готовится первая новость, загляни на карту. В городе четыре района и 13 компаний.")
    if snapshot["counts"] is not None:
        count, people = snapshot["counts"]
        lines.append(f"<b>Вчера в чате</b>\nСообщений · {count}   Участников · {people}")
    if snapshot.get("interview"):
        lines.append("🎙 <b>Интервью дня</b>\nБеседа с участником чата доступна по команде «интервью дня».")
    if snapshot["press"]:
        sym, topic, at = snapshot["press"][0]
        lines.append(f"🎙 <b>Пресс-конференция · {sym}</b>\n{datetime.fromtimestamp(at,zone):%d.%m %H:%M} МСК · {escape(topic)}")
    return "\n\n".join(lines)


def claim(db, dest, item, ts):
    with db:
        return bool(db.execute("""INSERT INTO city_delivery(dest,item,ts,status) VALUES(?,?,?,'sending')
            ON CONFLICT(dest,item) DO UPDATE SET status='sending',ts=excluded.ts
            WHERE status='retry' AND due<=?""",(dest,item,ts,ts)).rowcount)


def record(db, dest, item, status, mid=None, due=0):
    with db:
        db.execute("UPDATE city_delivery SET status=?,mid=?,due=? WHERE dest=? AND item=?",
                   (status,mid,due,dest,item))
