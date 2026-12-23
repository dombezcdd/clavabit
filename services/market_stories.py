"""Вымышленные новости. Сюжет общий для чата, без личных коэффициентов."""
import base64
import struct
from typing import NamedTuple

# Первая компания, вторая, завязка, два варианта продолжения.
STORIES = (
    ("SVD", "SLM", "Svidia получила заказ на чипы для новых ноутбуков. Slamsung осталась в запасе.", "Первые чипы прошли тесты. Завод заказал у Svidia ещё две партии.", "Ноутбуки перегреваются. Завод передал часть заказа Slamsung."),
    ("SOZ", "SLB", "SOzon открыл ночную доставку в районах, где раньше работал только Slavbrries.", "Курьеры успели развезти все заказы до утра. SOzon добавляет ещё два района.", "Склад SOzon не справился. Часть продавцов вернулась на Slavbrries."),
    ("SPP", "SDG", "PepeSlav выиграл голосование за талисман фестиваля. DogeSlav занял второе место.", "Первый тираж значков с лягушкой разобрали за час. Организаторы заказали второй.", "Фестиваль открыл вторую сцену. Её оформление целиком отдали DogeSlav."),
    ("STS", "SYX", "Stesla запустила собственный навигатор вместо карт Syandex.", "Таксопарк оставил карты Stesla после пробной смены. Маршруты стали короче.", "Новый навигатор не видит ремонт моста. Водители вернулись к Syandex."),
    ("SBN", "SLC", "Город выбрал Sberbarn для оплаты проезда. SlavCoin пока работает лишь на одной линии.", "Турникеты прошли проверку в час пик. Sberbarn подключит и автобусы.", "На пересадках списывалась двойная плата. Часть турникетов перевели на SlavCoin."),
    ("SBX", "SOZ", "Starbax открыл окна выдачи у метро. Доставке завтраков SOzon появился конкурент.", "Очереди у метро идут быстро. Starbax продлевает работу окон до обеда.", "У метро скопились очереди. Starbax подключил курьеров SOzon."),
    ("SPL", "SVD", "Sapple показала планшет с собственным чипом. Поставки Svidia могут сократиться.", "Испытания прошли без сбоев. Sapple переводит на новый чип вторую модель.", "Для старшей модели мощности не хватило. Sapple вернула чипы Svidia."),
    ("SGM", "SPP", "На главной странице чата вместо подборки PepeSlav появилась головоломка SigmaCoin.", "Первую задачу решили за минуту. SigmaCoin готовит целую серию.", "В условии нашли ошибку. Пока задачу чинят, на главную вернули PepeSlav."),
    ("SLB", "SYX", "Slavbrries запустил свой поиск товаров и сократил закупки рекламы у Syandex.", "Поиск научился сравнивать похожие товары. К нему подключились новые магазины.", "Покупатели не находят товары с опечатками. Slavbrries снова подключил Syandex."),
    ("SLM", "SPL", "Slamsung первой показала складной экран. Sapple перенесла презентацию телефона.", "Экран выдержал испытания на морозе. Slamsung начинает поставки в магазины.", "У тестовых экранов треснул сгиб. Sapple показала свой прототип раньше срока."),
    ("SLC", "SGM", "SlavCoin занял место SigmaCoin в городском приложении для коллекционеров.", "Обмен коллекционными значками работает без задержек. SlavCoin остаётся в приложении.", "Синхронизация коллекций задержалась. Старый раздел SigmaCoin снова доступен."),
    ("SDG", "SBX", "DogeSlav открыл уличные кафе для прогулок с собаками рядом с точками Starbax.", "У кафе появились площадки для собак. К проекту DogeSlav присоединились ещё три парка.", "Начался дождь. Starbax открыл крытые залы для посетителей с питомцами."),
    ("SYX", "STS", "Syandex выиграл городской конкурс на сервис такси. Stesla осталась без пилотного района.", "Сервис справился с вечерней нагрузкой. Syandex расширяет зону поездок.", "В центре не хватило машин. К поездкам подключили парк Stesla."),
    ("SVD", "SBN", "Svidia открыла вычислительный центр на площадке, которую хотел занять Sberbarn.", "Уже заняты все серверные стойки. Svidia арендует соседний корпус.", "Для серверов не хватило электричества. Часть здания арендует Sberbarn."),
    ("SOZ", "SLB", "SOzon договорился об эксклюзивной продаже новой консоли. На Slavbrries старт отложен.", "Первые консоли закончились за вечер. Вторую партию снова получит SOzon.", "Производитель отменил эксклюзивность. Консоль появилась на Slavbrries."),
    ("SPP", "SGM", "PepeSlav выпустил набор стикеров с загадками в день премьеры новой игры SigmaCoin.", "Художники добавили ещё десять загадок. Набор PepeSlav вышел в главную подборку.", "Часть загадок оказалась знакомой. Игроки переключились на новую игру SigmaCoin."),
    ("SBX", "SLC", "Starbax представил собственную карту лояльности и приостановил интеграцию со SlavCoin.", "Новую карту приняли все кофейни сети. Starbax добавил семейные профили.", "Покупатели попросили вернуть единый кошелёк. Starbax снова подключил SlavCoin."),
    ("STS", "SPL", "Stesla заменила мультимедиа Sapple своей системой в новой серии машин.", "Прошивка работает без телефона. Stesla начала обновлять прошлогодние модели.", "Водители пожаловались на голосовой поиск. Stesla вернула поддержку Sapple."),
    ("SLB", "SDG", "Slavbrries открывает свой магазин для питомцев вместо витрины DogeSlav.", "Магазин расширил ассортимент. В пунктах выдачи Slavbrries появились полки для питомцев.", "Зоомагазины не успели перенести каталоги. Витрина DogeSlav вернулась."),
)


class Story(NamedTuple):
    number: int
    episode: int
    phase: int
    branch: int
    started: int
    updated: int
    a0: int
    b0: int
    a: int
    b: int

    @property
    def symbols(self):
        return STORIES[self.episode][:2]

    @property
    def title(self):
        return STORIES[self.episode][2 + self.branch]

    def effect(self, symbol):
        if symbol not in self.symbols:
            return 0.
        direction = 1 if symbol == self.symbols[0] else -1
        if self.branch == 2:
            direction *= -1
        return direction * (.004, .002, .0045, .0015)[self.phase]


def recent(db, limit=3):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='market_stories'").fetchone():
        return []
    rows = db.execute("SELECT number,episode,phase,branch,started,updated,a0,b0,a,b "
                      "FROM market_stories ORDER BY number DESC LIMIT ?", (limit,))
    return [Story(*r) for r in rows]


def begin(db, ts, prices):
    """Advance only on a confirmed price update. A long outage starts a new story."""
    db.execute("""CREATE TABLE IF NOT EXISTS market_stories(
        number INTEGER PRIMARY KEY, episode INTEGER, phase INTEGER, branch INTEGER,
        started INTEGER, updated INTEGER, a0 INTEGER, b0 INTEGER, a INTEGER, b INTEGER)""")
    last = next(iter(recent(db, 1)), None)
    if last and last.phase < 3 and 0 <= ts-last.started < 4*2700+300 and all(s in prices for s in last.symbols):
        branch = last.branch
        if last.phase == 1:
            # At the midpoint, compare the companies' relative changes since the opening.
            branch = 1 if last.a * last.b0 >= last.b * last.a0 else 2
        return last._replace(phase=last.phase+1, branch=branch, updated=int(ts))
    number = last.number+1 if last else 1
    for offset in range(len(STORIES)):
        episode = ((last.episode+1 if last else 0)+offset) % len(STORIES)
        a,b = STORIES[episode][:2]
        if a in prices and b in prices:
            ca,cb = round(100*prices[a]),round(100*prices[b])
            if ca > 0 and cb > 0:
                return Story(number, episode, 0, 0, int(ts), int(ts), ca, cb, ca, cb)
    return None


def finish(db, story, prices):
    if story is None:
        return
    a,b = story.symbols
    row = story._replace(a=round(prices[a]*100), b=round(prices[b]*100))
    db.execute("INSERT OR REPLACE INTO market_stories VALUES(?,?,?,?,?,?,?,?,?,?)", row)
    db.execute("DELETE FROM market_stories WHERE number<=?", (row.number-56,))


def fragment(db):
    """The ordinary snapshot remains readable by existing Mini App clients."""
    rows = recent(db)
    if not rows:
        return ""
    packed = b"".join(struct.pack(">BBBI4I", r.episode, r.phase, r.branch, r.updated, r.a0, r.b0, r.a, r.b)
                      for r in rows)
    return "&b=" + base64.urlsafe_b64encode(packed).decode().rstrip("=")
