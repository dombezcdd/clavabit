"""В коллекции храним номера сезонов и уровней без копий картинок."""
from database.db import db

ITEMS = {5: ("cover","Полярная ночь"), 10: ("frame","Орбита"),
         20: ("cover","Неоновый порт"), 30: ("frame","Корона")}


def bonus(level):
    if level in ITEMS:
        slot, name = ITEMS[level]
        return ("Фон" if slot=="cover" else "Рамка") + f" «{name}»"
    return ""


def setup():
    from services.battlepass import season_id
    db.executescript("""
        CREATE TABLE IF NOT EXISTS pass_styles(
          uid INTEGER, season INTEGER, level INTEGER, PRIMARY KEY(uid,season,level));
        CREATE TABLE IF NOT EXISTS pass_worn(
          uid INTEGER PRIMARY KEY, cover TEXT DEFAULT '', frame TEXT DEFAULT '');
    """)
    # При переходе с v204 учитываем уже полученные награды текущего сезона.
    with db:
        season = season_id()
        for level in ITEMS:
            db.execute("INSERT OR IGNORE INTO pass_styles SELECT user_id,season,? FROM bpass "
                       "WHERE season=? AND (claimed & ?)<>0", (level, season, 1 << (level-1)))


def grant(uid, season, level):
    if level in ITEMS:
        db.execute("INSERT OR IGNORE INTO pass_styles VALUES(?,?,?)",(uid,season,level))
    return bonus(level)


def seasons(uid):
    from services.battlepass import season_id
    result = [season_id()]
    result.extend(r[0] for r in db.execute("SELECT DISTINCT season FROM pass_styles "
                                         "WHERE uid=? AND season<? ORDER BY season DESC", (uid,result[0])))
    return result


def owned(uid, season):
    return {r[0] for r in db.execute("SELECT level FROM pass_styles WHERE uid=? AND season=?", (uid,season))}


def selected(uid):
    row = db.execute("SELECT cover,frame FROM pass_worn WHERE uid=?", (uid,)).fetchone()
    return dict(row) if row else {"cover":"", "frame":""}


def token(season, level):
    return f"pass-{season}-{level}"


def wear(uid, season, level):
    if level not in ITEMS or level not in owned(uid,season):
        return False
    slot = ITEMS[level][0]
    with db:
        db.execute("INSERT OR IGNORE INTO pass_worn(uid) VALUES(?)",(uid,))
        db.execute(f"UPDATE pass_worn SET {slot}=? WHERE uid=?", (token(season,level),uid))
    return True


def clear(uid, slot):
    if slot not in ("cover","frame"):
        raise ValueError("invalid style slot")
    db.execute(f"UPDATE pass_worn SET {slot}='' WHERE uid=?", (uid,))
