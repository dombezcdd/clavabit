"""Касса бизнеса. Время в секундах UTC, деньги в целых славКоинах."""
import time
from dataclasses import dataclass

from database.db import db
from services.economy import coins_of, give_coins
from services.finance import biz_of

PERIOD = 3 * 3600


@dataclass(frozen=True)
class Tier:
    name: str
    price: int  # открытие или стоимость перехода с предыдущего уровня
    sales: int
    wages: int
    upkeep: int
    bonus_quarters: int

    @property
    def daily(self):
        return self.profit * 8 + self.bonus_quarters * 2

    @property
    def profit(self):
        return self.sales - self.wages - self.upkeep


TIERS = (
    Tier("Ларёк", 180, 5, 1, 1, 1),
    Tier("Магазин", 300, 9, 2, 2, 2),
    Tier("Кафе", 480, 15, 4, 3, 3),
    Tier("Фабрика", 720, 24, 7, 5, 8),
    Tier("Завод", 960, 32, 10, 6, 12),
)


def init_business():
    """Один раз фиксируем старую кассу и выкупную стоимость на момент запуска."""
    with db:
        if not db.in_transaction:
            db.execute("BEGIN IMMEDIATE")
        fields = {r["name"] for r in db.execute("PRAGMA table_info(business)")}
        for column in ("cash", "period_level", "resale"):
            if column not in fields:
                db.execute(f"ALTER TABLE business ADD COLUMN {column} INTEGER")
        stamp = time.time()
        legacy = [(550, 4.5), (1600, 12.5), (4200, 32), (10000, 72), (24000, 27)]
        for row in db.execute("SELECT * FROM business WHERE cash IS NULL").fetchall():
            price, rate = legacy[row["level"] - 1]
            last = row["last_collect"] if row["last_collect"] is not None else stamp
            hours = min(24, max(0, (stamp - last) / 3600))
            db.execute("UPDATE business SET cash=?, period_level=level, resale=?, last_collect=? "
                       "WHERE user_id=? AND cash IS NULL",
                       (int(hours * rate), price // 2, stamp, row["user_id"]))

        if "remainder" not in fields:
            db.execute("ALTER TABLE business ADD COLUMN remainder INTEGER NOT NULL DEFAULT 0")
            # При обновлении закрываем прошедшие периоды по прежней ставке один раз.
            for row in db.execute("SELECT * FROM business").fetchall():
                n = max(0, int((stamp - row["last_collect"]) // PERIOD))
                if n:
                    earned = TIERS[row["period_level"] - 1].profit + (n-1)*TIERS[row["level"] - 1].profit
                    db.execute("UPDATE business SET cash=cash+?,last_collect=last_collect+?,"
                               "period_level=level WHERE user_id=?", (earned, n * PERIOD, row["user_id"]))

        # Только полные периоды до первого запуска v227 идут по ставкам v226.
        if not db.execute("SELECT 1 FROM state WHERE key='business_rates_227'").fetchone():
            previous = TIERS[:3] + (Tier("Фабрика", 720, 24, 7, 5, 4),
                                     Tier("Завод", 960, 32, 10, 6, 6))
            for row in db.execute("SELECT * FROM business WHERE level>=4 AND last_collect<=?",
                                  (stamp-PERIOD,)).fetchall():
                b = snapshot(row, stamp, tiers=previous)
                db.execute("""UPDATE business SET cash=?,last_collect=?,period_level=?,remainder=?
                              WHERE user_id=?""", (b.cash,b.start,b.period_level,b.remainder,row["user_id"]))
            db.execute("INSERT INTO state(key,value) VALUES('business_rates_227','1')")


@dataclass(frozen=True)
class Till:
    level: int
    cash: int
    resale: int
    start: float
    period_level: int
    stamp: float
    bought: float
    remainder: int = 0

    @property
    def upcoming(self):
        return self.current.profit + (self.remainder + self.current.bonus_quarters) // 4

    @property
    def tier(self):
        return TIERS[self.level - 1]

    @property
    def current(self):
        return TIERS[self.period_level - 1]

    @property
    def next_at(self):
        return self.start + PERIOD


def snapshot(row, stamp, *, tiers=TIERS):
    """Досчитываем любое число периодов за O(1), не отбрасывая остаток времени."""
    level, start = row["level"], row["last_collect"]
    cash, first = row["cash"], row["period_level"]
    count = max(0, int((stamp - start) // PERIOD))
    remainder = row["remainder"]
    if count:
        old, tier = tiers[first - 1], tiers[level - 1]
        bonus, remainder = divmod(remainder + old.bonus_quarters + (count - 1)*tier.bonus_quarters, 4)
        cash += old.profit + (count - 1) * tier.profit + bonus
        start += count * PERIOD
        first = level
    return Till(level, cash, row["resale"], start, first, stamp, row["bought"], remainder)


def status(uid):
    row = biz_of(uid)
    return snapshot(row, time.time()) if row else None


class BusinessError(Exception):
    """Сообщение для владельца."""


def _charge(uid, price):
    changed = db.execute("UPDATE users SET coins=coins-? WHERE user_id=? AND coins>=?",
                         (price, uid, price))
    if not changed.rowcount:
        raise BusinessError(f"Нужно {price} славКоин. На балансе {coins_of(uid)}.")


def open_business(uid):
    with db:
        if biz_of(uid):
            raise BusinessError("У тебя уже есть бизнес. Напиши «бизнес».")
        price = TIERS[0].price
        _charge(uid, price)
        stamp = time.time()
        db.execute("INSERT INTO business(user_id,level,last_collect,bought,cash,period_level,resale) "
                   "VALUES(?,1,?,?,0,1,?)", (uid, stamp, stamp, price // 2))


def _locked(uid, expected=None):
    # Берём блокировку записи до чтения кассы. Внутри транзакции нет await.
    db.execute("UPDATE business SET cash=cash WHERE user_id=?", (uid,))
    b = status(uid)
    if not b:
        raise BusinessError("У тебя нет бизнеса. Напиши «купить бизнес».")
    if expected is not None and (b.level, b.bought) != expected:
        raise BusinessError("Карточка устарела. Напиши «бизнес».")
    return b


def upgrade(uid, expected=None):
    with db:
        b = _locked(uid, expected)
        if b.level >= len(TIERS):
            raise BusinessError("Завод уже на максимальном уровне.")
        price = TIERS[b.level].price
        _charge(uid, price)
        # При переходе ровно на границе новый период ещё не начат.
        first = b.level + 1 if b.stamp == b.start else b.period_level
        db.execute("UPDATE business SET level=level+1, cash=?, last_collect=?, period_level=?, "
                   "resale=resale+?,remainder=? WHERE user_id=?", (b.cash, b.start, first, price // 2, b.remainder, uid))
        return price


def withdraw(uid, expected=None, *, sell=False):
    """Касса и баланс изменяются одной транзакцией. Возврат цены не является доходом."""
    with db:
        b = _locked(uid, expected)
        if not sell and not b.cash:
            raise BusinessError("Касса пока пуста. Время начисления смотри в «бизнес».")
        before = coins_of(uid)
        if b.cash:
            give_coins(uid, b.cash, commit=False)
        paid = coins_of(uid) - before  # учитывает общий штраф конкурса
        if sell:
            db.execute("UPDATE users SET coins=coins+? WHERE user_id=?", (b.resale, uid))
            db.execute("DELETE FROM business WHERE user_id=?", (uid,))
        else:
            db.execute("UPDATE business SET cash=0, last_collect=?, period_level=?, remainder=? WHERE user_id=?",
                       (b.start, b.period_level, b.remainder, uid))
        return b, paid
