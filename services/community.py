"""Настройки, метрики общения и значки. Тексты сообщений не сохраняются."""
from datetime import timedelta

from config import FMT
from core.utils import now, today
from database.db import db


def setup():
    # Имя flow_votes уже занято индексом таблицы rep_log в database/db.py.
    db.executescript("""
        CREATE TABLE IF NOT EXISTS flow_prefs(
          uid INTEGER PRIMARY KEY, compact INTEGER DEFAULT 0, period TEXT DEFAULT 'day',
          reminders INTEGER DEFAULT 0, sent TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS flow_rep_votes(
          day TEXT, giver INTEGER, target INTEGER, sign INTEGER CHECK(sign IN (-1,1)),
          PRIMARY KEY(day,giver,target));
        CREATE INDEX IF NOT EXISTS flow_rep_votes_user ON flow_rep_votes(target,day);
        CREATE TABLE IF NOT EXISTS flow_badges(
          uid INTEGER, badge TEXT, day TEXT, PRIMARY KEY(uid,badge));
        CREATE INDEX IF NOT EXISTS flow_daily_user ON daily(user_id,day);
    """)
    from services.battlepass import season_id
    season = season_id()
    with db:
        # В текущем сезоне выдаём значки и тем, кто уже забрал эти уровни до v204.
        for level in (10, 20):
            db.execute("INSERT OR IGNORE INTO flow_badges(uid,badge,day) "
                       "SELECT user_id,?,? FROM bpass WHERE season=? AND (claimed & ?)<>0",
                       (f"season_{season}_{level}", today(), season, 1 << (level-1)))


def prefs(uid):
    row = db.execute("SELECT * FROM flow_prefs WHERE uid=?", (uid,)).fetchone()
    return dict(row) if row else dict(compact=0, period="day", reminders=0, sent="")


def compact(uid):
    return bool(prefs(uid)["compact"])


def change(uid, key, value):
    choices = {"compact": (0, 1), "period": ("day", "week", "month"), "reminders": (0, 1)}
    if key not in choices or value not in choices[key]:
        raise ValueError("unknown preference")
    with db:
        db.execute("INSERT OR IGNORE INTO flow_prefs(uid) VALUES(?)", (uid,))
        db.execute(f"UPDATE flow_prefs SET {key}=? WHERE uid=?", (value, uid))


def record_vote(day, giver, target, sign):
    # Та же транзакция, что и изменение rep. Старый журнал оставляем без изменений.
    db.execute("INSERT INTO flow_rep_votes(day,giver,target,sign) VALUES(?,?,?,?)", (day,giver,target,sign))


def votes(uid):
    return tuple(db.execute("SELECT COUNT(CASE WHEN sign=1 THEN 1 END),"
                            "COUNT(CASE WHEN sign=-1 THEN 1 END), COUNT(DISTINCT giver) "
                            "FROM flow_rep_votes WHERE target=?", (uid,)).fetchone())


def ranking(uid, start, end):
    return db.execute("""
        WITH totals AS (
          SELECT user_id, SUM(MAX(COALESCE(cnt,0),COALESCE(msgs_all,0))) AS total
          FROM daily WHERE day BETWEEN ? AND ? GROUP BY user_id
        ), ranked AS (
          SELECT u.user_id,u.name,u.tag,t.total,
                 ROW_NUMBER() OVER (ORDER BY t.total DESC,u.user_id) AS place
          FROM totals t JOIN users u ON u.user_id=t.user_id WHERE t.total>0
        ) SELECT * FROM ranked WHERE place<=10 OR user_id=? ORDER BY place
    """, (start,end,uid)).fetchall()


def days_and_record(uid):
    days = [(now().date()-timedelta(days=i)).strftime(FMT) for i in range(6,-1,-1)]
    counts = dict(db.execute("SELECT day, MAX(COALESCE(cnt,0), COALESCE(msgs_all,0)) FROM daily "
                             "WHERE user_id=? AND day BETWEEN ? AND ?", (uid,days[0],days[-1])))
    best = db.execute("SELECT day, MAX(COALESCE(cnt,0), COALESCE(msgs_all,0)) AS n FROM daily "
                      "WHERE user_id=? ORDER BY n DESC,day LIMIT 1", (uid,)).fetchone()
    return [int(counts.get(day, 0)) for day in days], (tuple(best) if best else ("",0))


BADGES = (
    ("voice", "В разговоре", "Первое сообщение"),
    ("regular", "Постоянный гость", "Общение 7 дней подряд"),
    ("liked", "Признание", "Репутация от 10"),
    ("expert", "Мастер дела", "30 смен в одной профессии"),
    ("home", "Новоселье", "Собственное жильё"),
    ("day", "День общения", "50 сообщений за день"),
)


def badges(row, best):
    uid = row["user_id"]
    conditions = ((row["total"] or 0) > 0, (row["streak"] or 0) >= 7, (row["rep"] or 0) >= 10,
                  (row["job_shifts"] or 0) >= 30, bool(row["house"]), best >= 50)
    have = {r[0] for r in db.execute("SELECT badge FROM flow_badges WHERE uid=?", (uid,))}
    new = {b[0] for b, ok in zip(BADGES, conditions) if ok} - have
    if new:
        with db:
            db.executemany("INSERT OR IGNORE INTO flow_badges VALUES(?,?,?)",
                           [(uid, key, today()) for key in new])
    return (have | new) & {b[0] for b in BADGES}
