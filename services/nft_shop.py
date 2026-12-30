"""Отдельный каталог номерных подарков владельца."""
import re
import time
from database.db import db
from services.finance import mark_gift_bought

URL = re.compile(r"(?:https://)?t\.me/nft/([a-z][a-z0-9]{0,62})-([1-9][0-9]{0,11})/?",re.I|re.ASCII)


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS nft_store_items(
          id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT COLLATE NOCASE UNIQUE NOT NULL,
          price INTEGER NOT NULL CHECK(price>0), active INTEGER NOT NULL DEFAULT 1,
          order_id INTEGER UNIQUE)""")


def add(url, price):
    m = URL.fullmatch(url)
    if not m or not re.fullmatch("[1-9][0-9]{0,14}", price):
        raise ValueError("Формат · добавить нфт https://t.me/nft/Название-123 5000")
    slug = "-".join(m.groups())
    with db:
        saved = db.execute("INSERT OR IGNORE INTO nft_store_items(slug,price) VALUES(?,?)",
                           (slug,int(price)))
        if not saved.rowcount:
            raise ValueError("Этот NFT уже выставлен или продан.")
        return saved.lastrowid


def remove(num):
    with db:
        # Не используем id повторно. Старые кнопки останутся недействительными.
        return db.execute("DELETE FROM nft_store_items WHERE id=? AND active=1 AND order_id IS NULL",
                          (num,)).rowcount


def items(page=0):
    return db.execute("""SELECT * FROM nft_store_items WHERE active=1 AND order_id IS NULL
                         ORDER BY id DESC LIMIT 5 OFFSET ?""",(page*4,)).fetchall()


def find(num):
    return db.execute("SELECT * FROM nft_store_items WHERE id=? AND active=1 AND order_id IS NULL",
                      (num,)).fetchone()


def label(row):
    return re.sub(r"(?<=[a-z])(?=[A-Z])"," ",row["slug"]).replace("-", " #")


def reserve(uid, name, num, expected):
    nested = db.in_transaction
    db.execute("SAVEPOINT nft_purchase" if nested else "BEGIN IMMEDIATE")
    try:
        row = find(num)
        if not row:
            raise ValueError("Этот NFT уже купили или сняли с продажи.")
        if row["price"] != expected:
            raise ValueError("Цена изменилась. Открой магазин заново.")
        now = time.time()
        buyer = db.execute("SELECT coins,gift_until FROM users WHERE user_id=?", (uid,)).fetchone()
        if not buyer:
            raise ValueError("Сначала напиши «баланс».")
        if (buyer["gift_until"] or 0) > now:
            left = int((buyer["gift_until"]-now)//60)+1
            raise ValueError(f"До следующего подарка ещё {left} мин.")
        if not db.execute("UPDATE users SET coins=coins-? WHERE user_id=? AND coins>=?",
                          (expected,uid,expected)).rowcount:
            raise ValueError("Не хватает славКоинов.")
        oid = db.execute("""INSERT INTO orders(user_id,name,item,price,created,status)
                            VALUES(?,?,?,?,?,'new')""",
                         (uid,name,"NFT · https://t.me/nft/"+row["slug"],expected,now)).lastrowid
        if not db.execute("""UPDATE nft_store_items SET active=0,order_id=?
                             WHERE id=? AND active=1 AND order_id IS NULL""",(oid,num)).rowcount:
            raise ValueError("Этот NFT уже купили.")
        mark_gift_bought(uid)
        if nested:
            db.execute("RELEASE nft_purchase")
        else:
            db.commit()
        return oid, row
    except BaseException:
        if nested:
            db.execute("ROLLBACK TO nft_purchase")
            db.execute("RELEASE nft_purchase")
        else:
            db.rollback()
        raise
