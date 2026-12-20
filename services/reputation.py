"""Общий лимит оценок для кнопок и команд."""
from config import FMT
from core.utils import now
from database.db import db
from services.community import record_vote

LIMIT = 5
MAX_NOTE = 100


def setup():
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS profile_rep_notes (
            day TEXT, giver INTEGER, target INTEGER, ts REAL NOT NULL, note TEXT NOT NULL,
            PRIMARY KEY(day,giver,target))""")


def rate(giver, target, sign, note=""):
    if giver == target:
        return "Нельзя менять собственную репутацию.", None
    if sign not in (-1, 1) or len(note) > MAX_NOTE:
        return "Сократи комментарий до 100 символов.", None
    stamp = now()
    day = stamp.strftime(FMT)
    # Проверки и запись идут без ожидания Telegram, в одном обработчике.
    with db:
        if not db.execute("SELECT 1 FROM users WHERE user_id=?", (target,)).fetchone():
            return "Не нашёл участника.", None
        if db.execute("SELECT 1 FROM rep_log WHERE day=? AND giver=? AND target=?",
                      (day, giver, target)).fetchone():
            return "Сегодня ты уже оценил этого участника.\n\nСледующая оценка доступна с 00:00 МСК.", None
        used = db.execute("SELECT COUNT(*) FROM rep_log WHERE day=? AND giver=?",
                          (day, giver)).fetchone()[0]
        if used >= LIMIT:
            return "⏳ Дневной лимит\n\nТы использовал все 5 оценок.\nЛимит обновится в 00:00 МСК.", None
        db.execute("INSERT INTO rep_log(day,giver,target) VALUES(?,?,?)",(day,giver,target))
        record_vote(day, giver, target, sign)
        db.execute("INSERT INTO profile_rep_notes VALUES(?,?,?,?,?)",
                   (day, giver, target, stamp.timestamp(), note))
        db.execute("UPDATE users SET rep=COALESCE(rep,0)+? WHERE user_id=?", (sign,target))
        # Сохраняем прежний смысл счётчика. Минусы не влияют на публичную статистику автора.
        if sign == 1:
            db.execute("UPDATE users SET rep_given=COALESCE(rep_given,0)+1 WHERE user_id=?", (giver,))
    return None, LIMIT-used-1


def recent(uid, offset=0, size=3):
    return db.execute("""SELECT v.day, v.sign, n.ts, n.note,
          CASE WHEN v.sign=1 THEN COALESCE(NULLIF(u.username,''),u.name) END AS author,
          CASE WHEN v.sign=1 THEN u.username END AS username
        FROM flow_rep_votes v
        LEFT JOIN profile_rep_notes n USING(day,giver,target)
        LEFT JOIN users u ON v.sign=1 AND u.user_id=v.giver
        WHERE v.target=? ORDER BY v.day DESC, n.ts DESC, v.rowid DESC LIMIT ? OFFSET ?""",
        (uid,size,offset)).fetchall()
