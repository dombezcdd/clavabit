"""Общие счётчики РП внутри пары. Искры и дневной лимит не меняются."""
from database.db import db

ACTIONS = {
    "обнять": "Обнимашки", "обнять крепко": "Обнимашки",
    "поцеловать": "Поцелуи", "укусить": "Укусы", "дать пять": "Дали пять",
    "погладить": "Поглаживания", "похвалить": "Комплименты",
    "покормить": "Угощения", "пощекотать": "Щекотка",
    "взять за руку": "Держались за руки", "помахать": "Приветствия",
    "ударить": "Удары",
}


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS pair_rp_counts(
            pair_id INTEGER NOT NULL, action TEXT NOT NULL, n INTEGER NOT NULL,
            PRIMARY KEY(pair_id,action))""")
        if not db.execute("SELECT 1 FROM state WHERE key='pair_rp_import_v1'").fetchone():
            marks = ",".join("?" for _ in ACTIONS)
            db.execute(f"""INSERT OR IGNORE INTO pair_rp_counts
                SELECT l.pair_id,l.reason,COUNT(*) FROM spark_log l JOIN pairs p ON p.id=l.pair_id
                WHERE l.ts>=p.since AND l.reason IN ({marks}) GROUP BY l.pair_id,l.reason""", tuple(ACTIONS))
            db.execute("INSERT INTO state(key,value) VALUES('pair_rp_import_v1','1')")


def record(actor, target, action):
    if action not in ACTIONS or actor == target:
        return
    with db:
        db.execute("""INSERT INTO pair_rp_counts(pair_id,action,n)
            SELECT id,?,1 FROM pairs WHERE (a=? AND b=?) OR (a=? AND b=?)
            ON CONFLICT(pair_id,action) DO UPDATE SET n=n+1""",
            (action, actor, target, target, actor))


def counts(pid):
    result = dict.fromkeys(ACTIONS.values(), 0)
    for action, n in db.execute("SELECT action,n FROM pair_rp_counts WHERE pair_id=?", (pid,)):
        if action in ACTIONS:
            result[ACTIONS[action]] += n
    return result
