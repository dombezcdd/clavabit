"""One pending, chat-bound leadership handover per clan."""
import secrets
import time
from dataclasses import dataclass

from services.clan_cards import change, get, require
from services.clan_hq import ready

TTL = 300


@dataclass(frozen=True)
class Offer:
    token: str
    cid: int
    chat: int
    leader: int
    member: int
    expires: int
    stage: str


def setup(db):
    ready(db)
    db.execute("""CREATE TABLE IF NOT EXISTS clan_handover(
        token TEXT UNIQUE NOT NULL, cid INTEGER PRIMARY KEY, chat INTEGER NOT NULL,
        leader INTEGER NOT NULL, member INTEGER NOT NULL, expires INTEGER NOT NULL,
        stage TEXT NOT NULL CHECK(stage IN ('review','waiting')))""")
    # Leaving and returning must not revive an earlier offer.
    for event, when, table, column in (
        ("UPDATE OF clan_id", "OLD.clan_id IS NOT NEW.clan_id", "users", "OLD.user_id IN (leader,member)"),
        ("DELETE", "1", "users", "OLD.user_id IN (leader,member)"),
        ("UPDATE OF owner", "OLD.owner IS NOT NEW.owner", "clans", "cid=OLD.id"),
        ("DELETE", "1", "clans", "cid=OLD.id"),
    ):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS handover_{table}_{event.split()[0]}
            AFTER {event} ON {table} WHEN {when}
            BEGIN DELETE FROM clan_handover WHERE {column}; END""")


def _members(db, offer):
    c = get(db, offer.leader)
    dest = get(db, offer.member)
    require(c and c[0] == offer.cid and c[2] == offer.leader, "Передать клан может только действующий глава.")
    require(dest and dest[0] == offer.cid and offer.leader != offer.member,
            "Ответь на сообщение другого участника своего клана.")


def start(db, chat, leader, member, *, now=None):
    setup(db)
    now = int(time.time()) if now is None else now
    with change(db):
        c = get(db, leader)
        require(c, "Сначала вступи в клан.")
        offer = Offer(secrets.token_urlsafe(12), c[0], chat, leader, member, now + TTL, "review")
        _members(db, offer)
        db.execute("DELETE FROM clan_handover WHERE expires<=? OR cid=?", (now, c[0]))
        db.execute("INSERT INTO clan_handover VALUES(?,?,?,?,?,?,?)",
                   (offer.token,offer.cid,chat,leader,member,offer.expires,offer.stage))
        return offer


def decide(db, chat, uid, token, action, *, now=None):
    setup(db)
    now = int(time.time()) if now is None else now
    with change(db):
        row = db.execute("SELECT token,cid,chat,leader,member,expires,stage FROM clan_handover WHERE token=? AND chat=?",
                         (token,chat)).fetchone()
        require(row, "Предложение уже закрыто или заменено.")
        offer = Offer(*row)
        require(now < offer.expires, "Пять минут истекли. Создай новое предложение.")
        _members(db, offer)
        if action == "cancel":
            require(uid == offer.leader, "Отменить передачу может только глава.")
        elif action == "confirm":
            require(uid == offer.leader and offer.stage == "review", "Подтверждение доступно только главе один раз.")
            db.execute("UPDATE clan_handover SET stage='waiting' WHERE token=?", (token,))
            return offer
        else:
            require(action in ("accept","decline") and offer.stage == "waiting" and uid == offer.member,
                    "Ответить может только выбранный участник после подтверждения главы.")
        db.execute("DELETE FROM clan_handover WHERE token=?", (token,))
        if action == "accept":
            changed = db.execute("UPDATE clans SET owner=? WHERE id=? AND owner=?",
                                 (offer.member,offer.cid,offer.leader)).rowcount
            require(changed == 1, "Глава уже сменился.")
            db.execute("DELETE FROM clan_office WHERE cid=? AND uid IN (?,?)",
                       (offer.cid,offer.leader,offer.member))
        return offer
