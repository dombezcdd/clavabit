"""Покупка собственного тега. Внутренние звёздики и теги модераторов хранятся отдельно."""
import re
import secrets
import time
import unicodedata

from database.db import db

TERMS = {"7д": ("7 дней", 7, 49), "30д": ("30 дней", 30, 99),
         "навсегда": ("Навсегда", 0, 299)}
RESERVED = ("админ", "модер", "владел", "создател", "поддерж", "директор", "власть",
            "куратор", "менеджер", "основател", "admin", "owner", "moder", "support",
            "founder", "creator", "staff", "bloya", "clavabit", "саппорт")


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS member_tag_prices(
          term TEXT PRIMARY KEY, xtr INTEGER NOT NULL CHECK(xtr BETWEEN 1 AND 10000))""")
        db.execute("""CREATE TABLE IF NOT EXISTS member_tag_orders(
          token TEXT PRIMARY KEY, uid INTEGER NOT NULL, chat INTEGER NOT NULL,
          term TEXT NOT NULL, tag TEXT NOT NULL, xtr INTEGER NOT NULL,
          created INTEGER NOT NULL, status TEXT NOT NULL, charge TEXT UNIQUE,
          ends INTEGER, previous TEXT, checked INTEGER, notified INTEGER DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS member_tag_returns(
          charge TEXT PRIMARY KEY, uid INTEGER NOT NULL, status TEXT NOT NULL, created INTEGER NOT NULL)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS member_tag_one_open
          ON member_tag_orders(uid) WHERE status IN ('checkout','applying','active')""")
        db.execute("""CREATE INDEX IF NOT EXISTS member_tag_due
          ON member_tag_orders(status,ends)""")


def validate(text):
    tag = " ".join(unicodedata.normalize("NFKC", text).split())
    if not 1 <= len(tag) <= 16 or not re.fullmatch(r"[а-яёА-ЯЁa-zA-Z0-9 -]+", tag):
        raise ValueError("Введи от 1 до 16 символов. Подойдут буквы, цифры, пробел и дефис.")
    letters = re.sub("[ 0-9-]", "", tag.casefold())
    if not letters or (re.search("[a-z]", letters) and re.search("[а-яё]", letters)):
        raise ValueError("Выбери один алфавит и добавь хотя бы одну букву.")
    plain = tag.casefold().translate(str.maketrans("01345","oieas")).replace(" ","").replace("-","")
    if any(w in letters or w in plain for w in RESERVED):
        raise ValueError("Это название зарезервировано. Выбери другое.")
    return tag


def price(term):
    entry = db.execute("SELECT xtr FROM member_tag_prices WHERE term=?", (term,)).fetchone()
    return entry[0] if entry else TERMS[term][2]


def set_price(term, amount):
    if term not in TERMS or type(amount) is not int or not 1 <= amount <= 10000:
        raise ValueError("Укажи целую цену от 1 до 10 000 ⭐.")
    with db:
        db.execute("INSERT OR REPLACE INTO member_tag_prices VALUES(?,?)", (term, amount))


def current(uid):
    row = db.execute("""SELECT tag FROM member_tag_orders WHERE uid=? AND status='active'
                      AND (ends=0 OR ends>?)""", (uid, int(time.time()))).fetchone()
    return row[0] if row else ""


def get(token):
    return db.execute("SELECT * FROM member_tag_orders WHERE token=?", (token,)).fetchone()


def busy(uid):
    return bool(db.execute("""SELECT 1 FROM member_tag_orders WHERE uid=?
        AND status IN ('checkout','applying','active','review')""", (uid,)).fetchone())


def create(uid, chat, term, text, previous):
    if busy(uid):
        raise ValueError("У тебя уже есть тег или незавершённый платёж. Помощь в /paysupport.")
    tag = validate(text)
    token = secrets.token_hex(12)
    with db:
        db.execute("DELETE FROM member_tag_orders WHERE uid=? AND status='new'", (uid,))
        db.execute("""INSERT INTO member_tag_orders
          (token,uid,chat,term,tag,xtr,created,status,previous) VALUES(?,?,?,?,?,?,?,'new',?)""",
          (token, uid, chat, term, tag, price(term), int(time.time()), previous or ""))
    return get(token)


def checkout(token, uid, currency, amount, chat):
    order = get(token)
    now = int(time.time())
    if (not order or order["uid"] != uid or order["chat"] != chat or currency != "XTR"
            or order["xtr"] != amount or order["status"] != "new" or busy(uid)
            or order["xtr"] != price(order["term"]) or now-order["created"] >= 900):
        return False
    with db:
        return bool(db.execute("""UPDATE member_tag_orders SET status='checkout', checked=?
            WHERE token=? AND status='new'""", (now, token)).rowcount)


def receive(token, uid, currency, amount, charge, chat):
    if db.execute("SELECT 1 FROM member_tag_orders WHERE charge=?", (charge,)).fetchone():
        return "duplicate"
    with db:
        if db.execute("SELECT 1 FROM member_tag_returns WHERE charge=?", (charge,)).fetchone():
            return "duplicate"
        changed = db.execute("""UPDATE member_tag_orders SET status='applying',charge=?,checked=?
           WHERE token=? AND uid=? AND xtr=? AND chat=? AND status='checkout' AND ?='XTR'""",
           (charge, int(time.time()), token, uid, amount, chat, currency)).rowcount
        if not changed:
            db.execute("INSERT INTO member_tag_returns VALUES(?,?,'pending',?)",
                       (charge, uid, int(time.time())))
    return "apply" if changed else "unmatched"


def transition(token, before, after, ends=None):
    with db:
        return db.execute("""UPDATE member_tag_orders SET status=?, ends=coalesce(?,ends)
            WHERE token=? AND status=?""", (after, ends, token, before)).rowcount


def activate(order):
    days = TERMS[order["term"]][1]
    return transition(order["token"], "applying", "active",
                      int(time.time())+days*86400 if days else 0)
