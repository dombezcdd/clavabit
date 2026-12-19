"""История пары с переходами по идентификатору записи."""
from datetime import datetime
from html import escape

from config import TZ
from database.db import db

FILTERS = {"all": "Все", "in": "Получено", "out": "Потрачено"}
_SIZE = 5


def setup():
    db.execute("CREATE INDEX IF NOT EXISTS idx_pair_spark_id ON spark_log(pair_id,id)")


def page(row, mode="all", cursor=0):
    pid = row["id"]
    where = "pair_id=?" + {"all": "", "in": " AND delta>0", "out": " AND delta<0"}[mode]
    order = "DESC"
    args = [pid]
    clause = ""
    if cursor:
        clause = " AND id<?" if cursor > 0 else " AND id>?"
        args.append(abs(cursor))
        if cursor < 0:
            order = "ASC"
    items = db.execute(
        f"SELECT * FROM spark_log WHERE {where}{clause} ORDER BY id {order} LIMIT ?",
        (*args, _SIZE)).fetchall()
    if cursor and not items:
        return page(row, mode)
    if cursor < 0:
        items.reverse()
    lines = ["🔥 <b>История искр</b>", f"Сейчас у пары <b>{row['love']}</b> · Время МСК"]
    for item in items:
        stamp = datetime.fromtimestamp(item["ts"], TZ).strftime("%d.%m.%y в %H:%M")
        reason = escape((item["reason"] or "Изменение баланса")[:120], quote=False)
        who = " · " + escape(item["who"][:60], quote=False) if item["who"] else ""
        lines.append(f"\n<b>{item['delta']:+d}</b>  {reason}{who}\n{stamp} · Остаток {item['bal']}")
    if not items:
        lines.append("\n" + {"all": "Записей пока нет.", "in": "Начислений пока нет.",
                             "out": "Списаний пока нет."}[mode])
        return "\n".join(lines), 0, 0
    first, last = items[0]["id"], items[-1]["id"]
    newer = db.execute(f"SELECT 1 FROM spark_log WHERE {where} AND id>? LIMIT 1", (pid, first)).fetchone()
    older = db.execute(f"SELECT 1 FROM spark_log WHERE {where} AND id<? LIMIT 1", (pid, last)).fetchone()
    return "\n".join(lines), -first if newer else 0, last if older else 0
