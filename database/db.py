# -*- coding: utf-8 -*-
"""SQLite connection and initial schema. Existing DB file and tables are preserved."""
import os
import sqlite3
import time

from config import BASE, DB_FILE

DATA_DIR = os.environ.get("DATA_DIR", BASE)
os.makedirs(DATA_DIR, exist_ok=True)
db = sqlite3.connect(os.path.join(DATA_DIR, DB_FILE), check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
CREATE TABLE IF NOT EXISTS users(
  user_id INTEGER PRIMARY KEY, name TEXT, username TEXT DEFAULT '',
  total INTEGER DEFAULT 0, xp INTEGER DEFAULT 0,
  streak INTEGER DEFAULT 0, best_streak INTEGER DEFAULT 0, last_day TEXT,
  first_seen REAL, last_seen REAL,
  quiz_pts INTEGER DEFAULT 0, game_pts INTEGER DEFAULT 0, quest_pts INTEGER DEFAULT 0,
  rep INTEGER DEFAULT 0, rep_given INTEGER DEFAULT 0,
  tag TEXT DEFAULT '', registered INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS daily(
  day TEXT, user_id INTEGER, cnt INTEGER DEFAULT 0, replies INTEGER DEFAULT 0,
  plays INTEGER DEFAULT 0, repgiven INTEGER DEFAULT 0,
  PRIMARY KEY(day, user_id));
CREATE TABLE IF NOT EXISTS msgs(
  message_id INTEGER PRIMARY KEY, user_id INTEGER, day TEXT, reactions INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS quest_done(
  day TEXT, user_id INTEGER, qid TEXT, PRIMARY KEY(day, user_id, qid));
CREATE TABLE IF NOT EXISTS flow_backgrounds(
  user_id INTEGER PRIMARY KEY, color TEXT NOT NULL, photo BLOB);
CREATE TABLE IF NOT EXISTS rep_log(
  day TEXT, giver INTEGER, target INTEGER, PRIMARY KEY(day, giver, target));
CREATE INDEX IF NOT EXISTS flow_votes ON rep_log(target,giver);
CREATE TABLE IF NOT EXISTS words(
  day TEXT, word TEXT, cnt INTEGER DEFAULT 0, PRIMARY KEY(day, word));
-- Старые mutes и warns без chat_id оставляем в архиве. Их чат неизвестен.
CREATE TABLE IF NOT EXISTS chat_mutes(
  chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, name TEXT, until REAL,
  reason TEXT, by_name TEXT, created REAL, PRIMARY KEY(chat_id,user_id));
CREATE TABLE IF NOT EXISTS chat_warns(
  id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
  reason TEXT, by_name TEXT, ts REAL, until REAL NOT NULL);
CREATE INDEX IF NOT EXISTS chat_warns_member ON chat_warns(chat_id,user_id);
CREATE TABLE IF NOT EXISTS cmd_access(cmd TEXT PRIMARY KEY, rank INTEGER);
CREATE TABLE IF NOT EXISTS rp_media(
  id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT, kind TEXT, file_id TEXT,
  file_unique TEXT, added_by TEXT, created REAL);
CREATE TABLE IF NOT EXISTS pairs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, a INTEGER, b INTEGER, love INTEGER DEFAULT 30,
  since REAL, last_action REAL, gain_day TEXT, gain INTEGER DEFAULT 0, date_day TEXT);
CREATE TABLE IF NOT EXISTS proposals(
  to_id INTEGER PRIMARY KEY, from_id INTEGER, created REAL, msg_id INTEGER);
CREATE TABLE IF NOT EXISTS kids(
  id INTEGER PRIMARY KEY AUTOINCREMENT, pair_id INTEGER, name TEXT, gender TEXT, born REAL);
CREATE TABLE IF NOT EXISTS spark_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, pair_id INTEGER, delta INTEGER, reason TEXT, who TEXT,
  ts REAL, bal INTEGER);
CREATE TABLE IF NOT EXISTS job_tasks(
  user_id INTEGER PRIMARY KEY, job TEXT, kind TEXT, answer TEXT, target_id INTEGER,
  created REAL, expires REAL);
CREATE TABLE IF NOT EXISTS marry_proposals(
  to_id INTEGER PRIMARY KEY, from_id INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS pets(
  id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER, kind TEXT, name TEXT, fed_day TEXT, bought REAL);
CREATE TABLE IF NOT EXISTS shop_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, price INTEGER, stock INTEGER DEFAULT -1,
  active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT, item TEXT, price INTEGER,
  created REAL, status TEXT);
CREATE TABLE IF NOT EXISTS market(
  id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, seller INTEGER, seller_name TEXT, item TEXT,
  price INTEGER, prev_status TEXT, created REAL, status TEXT DEFAULT 'active', buyer INTEGER);
CREATE TABLE IF NOT EXISTS clans(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, owner INTEGER, treasury INTEGER DEFAULT 0,
  xp INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS wars(
  id INTEGER PRIMARY KEY AUTOINCREMENT, a INTEGER, b INTEGER, stake INTEGER, chat_id INTEGER,
  created REAL, start REAL, end REAL, sa INTEGER DEFAULT 0, sb INTEGER DEFAULT 0, status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS business(
  user_id INTEGER PRIMARY KEY, level INTEGER DEFAULT 1, last_collect REAL, bought REAL);
CREATE TABLE IF NOT EXISTS stocks(
  sym TEXT PRIMARY KEY, name TEXT, price REAL, prev REAL, base REAL, vol REAL, sens REAL, updated REAL);
CREATE TABLE IF NOT EXISTS stock_hist(sym TEXT, ts REAL, price REAL);
CREATE TABLE IF NOT EXISTS holdings(
  user_id INTEGER, sym TEXT, qty INTEGER DEFAULT 0, cost INTEGER DEFAULT 0, PRIMARY KEY(user_id, sym));
CREATE TABLE IF NOT EXISTS stock_day(user_id INTEGER, day TEXT, spent INTEGER DEFAULT 0, PRIMARY KEY(user_id, day));
CREATE TABLE IF NOT EXISTS investors(user_id INTEGER PRIMARY KEY, profit INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS crimes(
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, criminal INTEGER, victim INTEGER, amount INTEGER, ts REAL, status TEXT);
CREATE TABLE IF NOT EXISTS court_cases(
  id INTEGER PRIMARY KEY AUTOINCREMENT, crime_id INTEGER, plaintiff INTEGER, defendant INTEGER, amount INTEGER,
  chat_id INTEGER, created REAL, end REAL, status TEXT, lawyer_p INTEGER DEFAULT 0, lawyer_d INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS casino(
  user_id INTEGER PRIMARY KEY, name TEXT DEFAULT '', chips INTEGER DEFAULT 1000, bonus_day TEXT DEFAULT '',
  best INTEGER DEFAULT 1000);
CREATE TABLE IF NOT EXISTS court_votes(case_id INTEGER, user_id INTEGER, vote TEXT, PRIMARY KEY(case_id, user_id));
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT, target_id INTEGER, target_name TEXT, msg_id INTEGER,
  reporter TEXT, reason TEXT, created REAL, status TEXT);
""")
for _col in ("arank INTEGER DEFAULT 0", "coins INTEGER DEFAULT 0", "duel_w INTEGER DEFAULT 0",
             "duel_l INTEGER DEFAULT 0", "bonus_day TEXT DEFAULT ''",
             "job TEXT DEFAULT ''", "job_shifts INTEGER DEFAULT 0", "last_work REAL DEFAULT 0",
             "house TEXT DEFAULT ''", "gender TEXT DEFAULT ''", "clan_id INTEGER DEFAULT 0",
             "ztitle TEXT DEFAULT ''", "nick TEXT DEFAULT ''", "city TEXT DEFAULT ''", "bday TEXT DEFAULT ''",
             "gift_until REAL DEFAULT 0", "jail_until REAL DEFAULT 0", "rob_at REAL DEFAULT 0", "boost_until REAL DEFAULT 0", "sick_until REAL DEFAULT 0", "immune_until REAL DEFAULT 0", "infect_at REAL DEFAULT 0", "coin_msgs INTEGER DEFAULT 0", "stars INTEGER DEFAULT 0", "vip_until REAL DEFAULT 0"):
    try:
        db.execute("ALTER TABLE users ADD COLUMN " + _col)
    except sqlite3.OperationalError:
        pass
for _col in ("married_at REAL DEFAULT 0", "anniv_day TEXT DEFAULT ''", "actions INTEGER DEFAULT 0",
             "offended INTEGER DEFAULT 0"):
    try:
        db.execute("ALTER TABLE pairs ADD COLUMN " + _col)
    except sqlite3.OperationalError:
        pass
try:
    db.execute("ALTER TABLE daily ADD COLUMN msgs_all INTEGER DEFAULT 0")   # все сообщения для «топ дня» (как в Ирисе)
except sqlite3.OperationalError:
    pass
for _c in ("shifts", "biz", "casino", "duelw", "feed", "longmsg", "stock", "mafia"):
    try:
        db.execute(f"ALTER TABLE daily ADD COLUMN {_c} INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
db.commit()


# ---- таблицы и миграции, добавленные в более поздних версиях ----
ADMIN_LOG_COLS = {"id", "ts", "actor", "actor_name", "cmd", "text"}


def ensure_admin_log():
    """Журнал админов: если таблица осталась со старой схемой, архивируем её и создаём новую."""
    have = {r["name"] for r in db.execute("PRAGMA table_info(admin_log)").fetchall()}
    if have and not ADMIN_LOG_COLS <= have:
        db.execute(f"ALTER TABLE admin_log RENAME TO admin_log_old_{time.time_ns()}")
    db.execute("CREATE TABLE IF NOT EXISTS admin_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, "
               "actor INTEGER, actor_name TEXT, cmd TEXT, text TEXT)")
    db.commit()


ensure_admin_log()

# NULL у старых строк: не показывать их ни в одном чате.
for _table in ("reports", "admin_log"):
    if not any(r["name"] == "chat_id" for r in db.execute(f"PRAGMA table_info({_table})")):
        db.execute(f"ALTER TABLE {_table} ADD COLUMN chat_id INTEGER")
db.commit()

db.executescript("""
CREATE TABLE IF NOT EXISTS challenge_done(
  chat_id INTEGER, message_id INTEGER, ts REAL, PRIMARY KEY(chat_id, message_id));
CREATE TABLE IF NOT EXISTS game_wins(user_id INTEGER PRIMARY KEY, wins INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS custom_jobs(key TEXT PRIMARY KEY, name TEXT, pay INTEGER, cd INTEGER, req TEXT);
CREATE TABLE IF NOT EXISTS mini_sessions(
  sid TEXT PRIMARY KEY, user_id INTEGER, chat_id INTEGER, reply_to INTEGER, job TEXT,
  task_created REAL, created REAL, used INTEGER DEFAULT 0);
""")

for _table, _col in (("marry_proposals", "pair_id INTEGER"),
                     ("pairs", "maint_day TEXT"),
                     ("pairs", "bank INTEGER DEFAULT 0")):
    try:
        db.execute(f"ALTER TABLE {_table} ADD COLUMN {_col}")
    except sqlite3.OperationalError:
        pass
db.commit()
