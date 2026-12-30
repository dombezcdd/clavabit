"""Non-transferable furnishing supplies and weekly dialogue goals."""
from datetime import datetime, timezone, timedelta
from functools import lru_cache
from services.clan_cards import change, get, require
from services.clan_room import ITEMS

MSK = timezone(timedelta(hours=3))
RIGHTS = ("приём","дизайн","штаб","состав","союзы")
GOALS = (("Общий разговор",60,120),("Ответы друг другу",25,100),("Три собеседника",3,150))


@lru_cache(maxsize=1)
def _schema(db):
    for sql in (
        "clan_hq(cid INTEGER PRIMARY KEY, stock INTEGER NOT NULL DEFAULT 300)",
        "clan_decor(cid INTEGER, item INTEGER, slot INTEGER, PRIMARY KEY(cid,item), UNIQUE(cid,slot))",
        "clan_office(cid INTEGER, uid INTEGER, title TEXT, rights TEXT, PRIMARY KEY(cid,uid))",
        "clan_links(src INTEGER,dest INTEGER,PRIMARY KEY(src,dest))",
        "clan_talk(chat INTEGER,mid INTEGER,cid INTEGER,uid INTEGER,day TEXT,week TEXT,reply INTEGER,PRIMARY KEY(chat,mid))",
        "clan_goals(cid INTEGER,week TEXT,goal INTEGER,PRIMARY KEY(cid,week,goal))"):
        db.execute("CREATE TABLE IF NOT EXISTS "+sql)
    db.execute("CREATE INDEX IF NOT EXISTS clan_talk_period ON clan_talk(week,cid,uid,day)")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clan_role_exit AFTER UPDATE OF clan_id ON users
        WHEN OLD.clan_id IS NOT NEW.clan_id BEGIN
        DELETE FROM clan_office WHERE uid=NEW.user_id;
        DELETE FROM clan_requests WHERE uid=NEW.user_id;
        END""")


def ready(db):
    from services.clan_cards import setup
    setup(db)
    _schema(db)


def allowed(db,cid,uid,right):
    ready(db)
    c=get(db,uid)
    if not c or c[0]!=cid:
        return False
    if c[2]==uid:
        return True
    row=db.execute("SELECT rights FROM clan_office WHERE cid=? AND uid=?",(cid,uid)).fetchone()
    return bool(row and right in row[0].split())


def role(db,uid,target,title,rights):
    ready(db)
    with change(db):
        c,other=get(db,uid),get(db,target)
        require(c and c[2]==uid,"Должности назначает глава.")
        require(other and other[0]==c[0] and uid!=target,"Ответь на сообщение другого участника своего клана.")
        db.execute("DELETE FROM clan_office WHERE cid=? AND uid=?",(c[0],target))
        if title:
            require(1<=len(title)<=20 and title.casefold()!="глава" and
                    all(x.isalpha() or x in " -" for x in title) and any(x.isalpha() for x in title),
                    "Название должности · до 20 букв.")
            require(set(rights)<=set(RIGHTS),"Права · "+", ".join(RIGHTS))
            db.execute("INSERT INTO clan_office VALUES(?,?,?,?)",(c[0],target,title," ".join(sorted(set(rights)))))


def manage(db,uid,target):
    ready(db)
    with change(db):
        c,other=get(db,uid),get(db,target)
        require(c and other and c[0]==other[0] and uid!=target and target!=c[2],"Нужен другой участник своего клана.")
        require(allowed(db,c[0],uid,"состав"),"Нет права управлять составом.")
        require(uid==c[2] or not db.execute("SELECT 1 FROM clan_office WHERE cid=? AND uid=?",(c[0],target)).fetchone(),
                "Исключить игрока с должностью может только глава.")
        db.execute("UPDATE users SET clan_id=0 WHERE user_id=?",(target,))


def alliance(db,uid,target,remove=False):
    ready(db)
    with change(db):
        c=get(db,uid)
        require(c and allowed(db,c[0],uid,"союзы"),"Нет права заключать союзы.")
        cid=c[0]
        require(cid!=target and db.execute("SELECT 1 FROM clans WHERE id=?",(target,)).fetchone(),"Выбери другой клан.")
        if remove:
            db.execute("DELETE FROM clan_links WHERE (src=? AND dest=?) OR (src=? AND dest=?)",(cid,target,target,cid))
            return "Связь отменена."
        db.execute("INSERT OR IGNORE INTO clan_links VALUES(?,?)",(cid,target))
        return "Союз заключён." if db.execute("SELECT 1 FROM clan_links WHERE src=? AND dest=?",(target,cid)).fetchone() else "Предложение отправлено. Для согласия второй клан вводит «клан союз "+c[1]+"»."


def dates(ts=None):
    today=(datetime.now(MSK) if ts is None else datetime.fromtimestamp(ts,MSK)).date()
    return today.isoformat(),(today-timedelta(days=today.weekday())).isoformat()


def totals(db,cid,week):
    return tuple(db.execute("""SELECT count(*),coalesce(sum(reply),0),count(DISTINCT uid)
        FROM clan_talk WHERE week=? AND cid=?""",(week,cid)).fetchone())


def record(db,uid,chat,mid,reply,ts):
    c=get(db,uid)
    if not c:
        return
    ready(db)
    day,week=dates(ts)
    cid=c[0]
    with change(db):
        count,answered=db.execute("SELECT count(*),coalesce(sum(reply),0) FROM clan_talk WHERE week=? AND cid=? AND uid=? AND day=?",
                                  (week,cid,uid,day)).fetchone()
        if count>=30:
            return
        added=db.execute("INSERT OR IGNORE INTO clan_talk VALUES(?,?,?,?,?,?,?)",
                         (chat,mid,cid,uid,day,week,int(bool(reply) and answered<10))).rowcount
        if not added:
            return
        if not count:
            cutoff=(datetime.fromtimestamp(ts,MSK).date()-timedelta(days=21)).isoformat()
            db.execute("DELETE FROM clan_talk WHERE week<?",(cutoff,))
        for i,value in enumerate(totals(db,cid,week)):
            _,need,reward=GOALS[i]
            if value>=need and db.execute("INSERT OR IGNORE INTO clan_goals VALUES(?,?,?)",(cid,week,i)).rowcount:
                db.execute("INSERT OR IGNORE INTO clan_hq(cid) VALUES(?)",(cid,))
                db.execute("UPDATE clan_hq SET stock=stock+? WHERE cid=?",(reward,cid))


def room(db,cid):
    ready(db)
    r=db.execute("SELECT stock FROM clan_hq WHERE cid=?",(cid,)).fetchone()
    return (r[0] if r else 300),dict(db.execute("SELECT item,coalesce(slot,0) FROM clan_decor WHERE cid=?",(cid,)))


def place(db,uid,cid,item,slot,expected):
    ready(db)
    with change(db):
        require(allowed(db,cid,uid,"штаб"),"Нет права менять штаб.")
        require(0<=item<len(ITEMS) and 0<=slot<=6,"Неверное место.")
        stock,layout=room(db,cid)
        old=layout.get(item,-1)
        require(old==expected and old!=slot,"Обстановка изменилась. Открой штаб заново.")
        require(not slot or slot not in layout.values(),"Это место уже занято.")
        price=ITEMS[item][1] if old==-1 else 0
        require(stock>=price and (slot or old!=-1),"Недостаточно материалов или предмет ещё не куплен.")
        db.execute("INSERT OR IGNORE INTO clan_hq(cid) VALUES(?)",(cid,))
        db.execute("UPDATE clan_hq SET stock=stock-? WHERE cid=?",(price,cid))
        db.execute("INSERT OR REPLACE INTO clan_decor VALUES(?,?,?)",(cid,item,slot or None))
        return price
