"""Clan identity and admissions. Read and write on the bot's SQLite thread."""
import re
from contextlib import contextmanager

STYLES = {1:"Flow", 3:"Обложка", 4:"Вымпел", 5:"Сумерки"}
MODES = {"открытый":"Открытый", "заявки":"По заявкам", "закрытый":"Закрытый"}


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS clan_appearance(
        cid INTEGER PRIMARY KEY, style INTEGER NOT NULL DEFAULT 4, tag TEXT,
        admission TEXT NOT NULL DEFAULT 'открытый', logo BLOB, cover BLOB)""")
    db.execute("""CREATE TABLE IF NOT EXISTS clan_requests(
        cid INTEGER, uid INTEGER, PRIMARY KEY(cid,uid))""")


@contextmanager
def change(db):
    setup(db)
    db.execute("SAVEPOINT clan_change")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK TO clan_change")
        raise
    finally:
        db.execute("RELEASE clan_change")


def tag_of(db, cid):
    if not cid:
        return ""
    setup(db)
    row = db.execute("SELECT tag FROM clan_appearance WHERE cid=?", (cid,)).fetchone()
    return row[0] if row and row[0] else ""


def get(db, uid):
    return db.execute("SELECT c.id,c.name,c.owner,c.xp FROM clans c JOIN users u ON u.clan_id=c.id WHERE u.user_id=?", (uid,)).fetchone()


def settings(db,cid):
    setup(db)
    row = db.execute("SELECT style,tag,admission,logo,cover FROM clan_appearance WHERE cid=?", (cid,)).fetchone()
    return dict(zip(("style","tag","admission","logo","cover"),row or (4,None,"открытый",None,None)))


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def configure(db,uid,cid,key,value):
    from services.clan_hq import ready
    ready(db)
    with change(db):
        c = get(db,uid)
        from services.clan_hq import allowed
        require(c and c[0]==cid and (c[2]==uid or (key!="admission" and allowed(db,cid,uid,"дизайн"))),"Нет прав на настройку клана.")
        if key=="style":
            require(value in STYLES,"Дизайны · 1, 3, 4 и 5.")
        elif key=="tag":
            value=value.upper()
            require(re.fullmatch(r"[A-ZА-ЯЁ0-9]{2,5}",value),"Тег от 2 до 5 букв или цифр.")
            require(not db.execute("SELECT 1 FROM clan_appearance a JOIN clans c ON c.id=a.cid WHERE a.tag=? AND cid<>?",(value,cid)).fetchone(),"Тег занят.")
        elif key=="admission":
            require(value in MODES,"Приём · открытый, заявки или закрытый.")
            if value!="заявки":
                db.execute("DELETE FROM clan_requests WHERE cid=?",(cid,))
        else:
            require(key in ("cover","logo") and (value is None or isinstance(value,bytes) and len(value)<=512000),"Проверь изображение.")
        db.execute("INSERT OR IGNORE INTO clan_appearance(cid) VALUES(?)",(cid,))
        db.execute(f"UPDATE clan_appearance SET {key}=? WHERE cid=?",(value,cid))


def capacity(xp):
    return min(50,25+5*(max(0,xp or 0)//1000))


def admit(db,uid,cid,reviewer=None,accept=True):
    from services.clan_hq import ready
    ready(db)
    with change(db):
        c=db.execute("SELECT name,owner,xp FROM clans WHERE id=?",(cid,)).fetchone()
        require(c,"Клан не найден.")
        mode=settings(db,cid)["admission"]
        if reviewer is not None:
            from services.clan_hq import allowed
            require(allowed(db,cid,reviewer,"приём"),"Нет права принимать заявки.")
            require(mode=="заявки" and db.execute("DELETE FROM clan_requests WHERE cid=? AND uid=?",(cid,uid)).rowcount,"Заявка уже закрыта.")
            if not accept:
                return "Заявка отклонена."
        require(mode!="закрытый","Приём в этот клан закрыт.")
        user=db.execute("SELECT clan_id FROM users WHERE user_id=?",(uid,)).fetchone()
        if not user or user[0]:
            db.execute("DELETE FROM clan_requests WHERE uid=?",(uid,))
            return "Участник уже в клане или профиль недоступен."
        size=db.execute("SELECT count(*) FROM users WHERE clan_id=?",(cid,)).fetchone()[0]
        require(size<capacity(c[2]),"В клане нет свободных мест.")
        if mode=="заявки" and reviewer is None:
            added=db.execute("INSERT OR IGNORE INTO clan_requests VALUES(?,?)",(cid,uid)).rowcount
            return "Заявка отправлена." if added else "Заявка уже на рассмотрении."
        db.execute("UPDATE users SET clan_id=? WHERE user_id=?",(cid,uid))
        db.execute("DELETE FROM clan_requests WHERE uid=?",(uid,))
        return f"Готово! Игрок принят в клан «{c[0]}»."


def model(db,c):
    cid,name,owner,xp=c
    xp=max(0,xp or 0)
    owner_row=db.execute("SELECT username,name FROM users WHERE user_id=?",(owner,)).fetchone()
    leader=("@"+owner_row[0] if owner_row[0] else owner_row[1]) if owner_row else "Глава"
    size=db.execute("SELECT count(*) FROM users WHERE clan_id=?",(cid,)).fetchone()[0]
    from services.clan_hq import dates, ready
    ready(db)
    scores=db.execute("""SELECT cid,count(*)+sum(reply) FROM clan_talk JOIN clans ON clans.id=cid
                         WHERE week=? GROUP BY cid""",(dates()[1],)).fetchall()
    points=dict(scores).get(cid,0)
    rank=1+sum(n>points for _,n in scores) if points else None
    return dict(settings(db,cid),name=name,xp=xp,leader=leader or "Глава",level=min(10,1+xp//1000),
                progress=xp%1000 if xp<9000 else 1000,size=size,limit=capacity(xp),rank=rank)
