"""Read-only, versioned Telegram view. Only numeric data, no identity or credentials."""
import base64
import struct
import time
from database.db import db
from core.utils import today

HOURS = (3, 24, 168)


def setup():
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_turnover(
        uid INTEGER PRIMARY KEY, day TEXT NOT NULL, cents INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_demand(
        sym TEXT PRIMARY KEY, pressure REAL NOT NULL, last_id INTEGER NOT NULL)""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_exchange_hist_ts ON stock_hist(sym,ts)")
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_explore(
        uid INTEGER, kind TEXT, item TEXT, PRIMARY KEY(uid,kind,item))""")
    db.execute("""CREATE TABLE IF NOT EXISTS exchange_trades(
        id INTEGER PRIMARY KEY, uid INTEGER, ts INTEGER, sym TEXT, qty INTEGER,
        cents INTEGER, amount INTEGER, fee INTEGER, profit INTEGER)""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_exchange_uid_id ON exchange_trades(uid,id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_exchange_sym_id ON exchange_trades(sym,id)")
    db.execute("CREATE TABLE IF NOT EXISTS exchange_reports(ts INTEGER PRIMARY KEY,sym TEXT,before INTEGER,after INTEGER)")


ABOUT = {
    "SVD": "Микрочипы · Svidia проектирует процессоры для графики и серверов. Новые чипы сначала проходят испытания на перегрев.",
    "SPL": "Электроника · Sapple выпускает телефоны и наушники. Студия компании разрабатывает собственную систему для устройств.",
    "SLM": "Дисплеи · Slamsung производит экраны для телефонов и телевизоров. В лаборатории панели проверяют на яркость и износ.",
    "SLC": "Игровой токен · SlavCoin представляет цифровые сервисы города Clavabit.",
    "SLB": "Торговля · Slavbrries объединяет магазины и пункты выдачи. Заказы сортируют на городских складах.",
    "SOZ": "Доставка · SOzon развозит посылки между районами. Система собирает близкие адреса в один маршрут.",
    "STS": "Транспорт · Stesla выпускает электромобили и строит станции быстрой зарядки.",
    "SYX": "Технологии · Syandex развивает поиск и городские карты. Команда обновляет маршруты по данным о пробках.",
    "SBX": "Кофейни · Starbax обжаривает зёрна и открывает небольшие кафе рядом с офисами.",
    "SBN": "Банковские сервисы · Sberbarn создаёт приложения для учёта расходов и переводов в игровом городе.",
    "SDG": "Игровой токен · DogeSlav посвящён сообществу любителей собак. Его символом стал городской пёс.",
    "SPP": "Игровой токен · PepeSlav появился в клубе авторов мемов. Его знак придумали для серии стикеров.",
    "SGM": "Игровой токен · SigmaCoin представляет клуб любителей головоломок. На логотипе греческая буква сигма."
}


def visit(uid, kind, item):
    with db:
        db.execute("INSERT OR IGNORE INTO exchange_explore VALUES(?,?,?)", (uid, kind, item))


def logos(uid):
    return [r[0] for r in db.execute("SELECT item FROM exchange_explore WHERE uid=? AND kind='logo' ORDER BY rowid LIMIT 3", (uid,))]


def toggle(uid, sym):
    if sym not in ABOUT:
        return "Неизвестный логотип"
    with db:
        selected = logos(uid)
        if sym in selected:
            db.execute("DELETE FROM exchange_explore WHERE uid=? AND kind='logo' AND item=?", (uid,sym))
            return f"{sym} убран из профиля"
        if len(selected) >= 3:
            return "В профиле уже три логотипа. Нажми на один из них в разделе «О компании», чтобы убрать."
        db.execute("INSERT INTO exchange_explore VALUES(?, 'logo', ?)", (uid,sym))
        return f"{sym} добавлен в профиль"


def awards(uid):
    counts = dict(db.execute("SELECT kind,COUNT(*) FROM exchange_explore WHERE uid=? GROUP BY kind", (uid,)))
    items = [("Знакомство", "info", 1, "открыть описание компании"),
             ("Три масштаба", "period", 3, "выбрать все периоды графика"),
             ("Обозреватель", "week", 1, "открыть обзор недели"),
             ("Энциклопедия", "info", len(ABOUT), "прочитать все описания")]
    return "\n\n".join(f"{'✓' if counts.get(key,0)>=n else '○'} {label} · {min(n, counts.get(key,0))}/{n}\n{desc}"
                        for label,key,n,desc in items)


def weekly():
    ts = time.time()
    changes = []
    for s in db.execute("SELECT sym,price FROM stocks"):
        first = db.execute("SELECT price FROM stock_hist WHERE sym=? AND ts BETWEEN ? AND ? ORDER BY ts LIMIT 1",
                           (s["sym"], ts-604800, ts)).fetchone()
        if first and first[0]:
            changes.append(((s["price"]/first[0]-1)*100, s["sym"]))
    if not changes:
        return "Для обзора пока мало данных."
    changes.sort(reverse=True)
    up = sum(c>0 for c,_ in changes)
    down = sum(c<0 for c,_ in changes)
    return (f"<b>Обзор за 7 дней</b> · по доступным данным\n"
            f"Выросли {up} · снизились {down} · без изменений {len(changes)-up-down}\n\n"
            + "\n".join(f"{sym}   {c:+.2f}%" for c,sym in changes))


FEE_TEXT = "До 1 000 сК в день 4%, с части сверх 1 000 до 3 000 сК 6%, выше 3 000 сК 8%."


def turnover(uid, day=None):
    row = db.execute("SELECT cents FROM exchange_turnover WHERE uid=? AND day=?",
                     (uid, day or today())).fetchone()
    return row[0] if row else 0


def fee_due(total, rate):
    # Round once for the whole day, including the fractional remainder of each tier.
    return (min(total, 1000) * round(rate*100)
            + min(max(total-1000, 0), 2000) * 6
            + max(total-3000, 0) * 8) // 100


def quote(cents, rate, prior=0):
    before, after = prior // 100, (prior + cents) // 100
    fee = fee_due(after, rate) - fee_due(before, rate)
    return after - before - fee, fee


def sale(price, qty, rate, prior=0):
    return quote(round(price * 100) * qty, rate, prior)


def settle(uid, price, qty, rate):
    day = today()
    prior = turnover(uid, day)
    value = round(price * 100) * qty
    db.execute("INSERT INTO exchange_turnover(uid,day,cents) VALUES(?,?,?) "
               "ON CONFLICT(uid) DO UPDATE SET day=excluded.day,cents=excluded.cents",
               (uid, day, prior + value))
    return quote(value, rate, prior)


def demand(sym, ts):
    """Use each trade once. Offset opposite trades and cap each user's contribution."""
    state = db.execute("SELECT pressure,last_id FROM exchange_demand WHERE sym=?", (sym,)).fetchone()
    prev, cursor = tuple(state) if state else (0.0, 0)
    rows = db.execute("SELECT SUM(qty*cents), MAX(id) FROM exchange_trades "
                      "WHERE sym=? AND id>? AND ts>=? GROUP BY uid",
                      (sym, cursor, int(ts)-2700)).fetchall()
    volume = sum(max(-25000, min(25000, row[0])) for row in rows)
    # A busy market absorbs the same order more easily than a quiet one.
    depth = 50000 + 10000 * len(rows)
    pressure = 0.6 * prev + 0.4 * volume / (depth + abs(volume))
    newest = max((row[1] for row in rows), default=cursor)
    db.execute("INSERT OR REPLACE INTO exchange_demand(sym,pressure,last_id) VALUES(?,?,?)",
               (sym, pressure, newest))
    return pressure


def record(uid, s, qty, amount, fee=0, profit=0):
    db.execute("INSERT INTO exchange_trades(uid,ts,sym,qty,cents,amount,fee,profit) VALUES(?,?,?,?,?,?,?,?)",
               (uid, int(time.time()), s["sym"], qty, round(s["price"] * 100), amount, fee, profit))


def report(changes):
    ts = int(time.time())
    last = db.execute("SELECT MAX(ts) FROM exchange_reports").fetchone()[0]
    if not changes or (last and ts - last < 8 * 3600):
        return
    s, old, new = max(changes, key=lambda x: abs(x[2] / x[1] - 1))
    if new != old:
        db.execute("INSERT INTO exchange_reports VALUES(?,?,?,?)", (ts, s["sym"], round(old*100), round(new*100)))
        db.execute("DELETE FROM exchange_reports WHERE ts<?", (ts - 604800,))


def reports():
    return db.execute("SELECT * FROM exchange_reports ORDER BY ts DESC LIMIT 4").fetchall()


def trades(uid):
    return db.execute("SELECT * FROM exchange_trades WHERE uid=? ORDER BY id DESC LIMIT 6", (uid,)).fetchall()


def points(sym, ts):
    return db.execute("SELECT ts,price FROM stock_hist WHERE sym=? AND ts>=? AND ts<=? ORDER BY ts",
                      (sym, ts - 604800, ts)).fetchall()


def window(rows, ts, period, limit):
    values = [r["price"] for r in rows if r["ts"] >= ts - HOURS[period]*3600]
    if len(values) <= limit:
        return values
    keep = {0, len(values)-1, values.index(min(values)), values.index(max(values))}
    while len(keep) < limit:
        ordered = sorted(keep)
        a, b = max(zip(ordered, ordered[1:]), key=lambda pair: pair[1]-pair[0])
        keep.add((a+b)//2)
    return [values[i] for i in sorted(keep)]


def snapshot(uid, stocks, rate, target):
    ts = int(time.time())
    keys = [x[0] for x in stocks]
    selected = keys.index(target) if target in keys else (254 if target == "history" else 255)
    news = [x for x in reports() if x["sym"] in keys]
    log = [x for x in trades(uid) if x["sym"] in keys]
    data = bytearray(struct.pack(">BIBBBBI", 2, ts, round(rate*100), selected, len(news), len(log), turnover(uid)))
    for sym in keys:
        price = db.execute("SELECT price FROM stocks WHERE sym=?", (sym,)).fetchone()[0]
        pos = db.execute("SELECT qty,cost FROM holdings WHERE sym=? AND user_id=?", (sym,uid)).fetchone()
        data.extend(sym.encode("ascii"))
        data.extend(struct.pack(">IBI", round(100*price), pos["qty"] if pos else 0, pos["cost"] if pos else 0))
        rows = points(sym, ts)
        for period, limit in enumerate((4, 9, 10)):
            vals = window(rows, ts, period, limit)
            data.append(len(vals))
            for val in vals:
                data.extend(round(val*100).to_bytes(3, "big"))
    for n in news:
        data.extend(struct.pack(">IBII", n["ts"], keys.index(n["sym"]), n["before"], n["after"]))
    for t in log:
        data.extend(struct.pack(">IBbIIIi", t["ts"], keys.index(t["sym"]), t["qty"], t["cents"],
                                t["amount"], t["fee"], t["profit"]))
    return base64.urlsafe_b64encode(data).decode().rstrip("=")
