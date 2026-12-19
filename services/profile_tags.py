"""Личный тег для подписи профиля. Не меняет тег модератора."""
from core.utils import old_title
from database.state import state_get, state_set, state_del

TAGS = {
    "moon": "🌙 Лунатик", "ghost": "👻 Читаю молча",
    "cat": "🐈 Местный кот", "film": "🎬 В кадре",
    "music": "🎧 На своей волне", "tea": "🫖 За чаем",
    "star": "⭐ В почёте", "vinyl": "💿 Старая школа",
}


def locks(row):
    hidden = {}
    if (row["rep"] or 0) < 50:
        hidden["star"] = "Нужно 50 репутации"
    if not row["first_seen"] or old_title(row["first_seen"])[1] < 90:
        hidden["vinyl"] = "Нужно 90 дней в чате"
    return hidden


def current(row):
    key = state_get(f"profile_tag:{row['user_id']}")
    return key if key in TAGS and key not in locks(row) else None


def select_tag(row, key):
    slot = f"profile_tag:{row['user_id']}"
    if key == "off":
        state_del(slot)
        return "Личный тег снят"
    if key not in TAGS:
        return "Открой «мои теги» заново"
    reason = locks(row).get(key)
    if reason:
        return reason
    state_set(slot, key)
    return "Выбрано · " + TAGS[key]
