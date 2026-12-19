"""Текстовые таблицы Telegram для отношений."""
from html import escape

ICONS = {"Обнимашки": "🧸", "Поцелуи": "💋", "Укусы": "🦷", "Дали пять": "🙌",
         "Поглаживания": "🐾", "Комплименты": "💌", "Угощения": "🍰",
         "Щекотка": "😄", "Держались за руки": "🤝", "Приветствия": "👋", "Удары": "🥊"}


def _table(rows):
    return "<table bordered>" + "".join(
        f'<tr><td><b>{escape(label)}</b></td><td align="right">{escape(str(value))}</td></tr>'
        for label, value in rows) + "</table>"


def render(names, duration, home, sparks, counts, pid, uid, expanded):
    info = [("🕓 Вместе", duration), ("🔥 Искры", sparks), ("🏠 Дом", home)]
    actions = [(ICONS.get(k, "✨") + " " + k, v) for k, v in counts.items()]
    title = f"<b>{escape(names)}</b>"
    summary = "Обнимашки, поцелуи и остальное"
    def button(kind, label):
        return f'<tg-button type="callback_data" data="rel:{kind}:{pid}:{uid}">{label}</tg-button>'
    rich = (
        f"<p>{title}</p>" + _table(info)
        + ("<details open>" if expanded else "<details>")
        + f"<summary>✨ {summary}</summary>" + _table(actions) + "</details>"
        + "<p>" + button("refresh", "🔄 Обновить") + " " + button("history", "История искр") + "</p>"
        + "<details><summary>🧭 Меню</summary><p>" + button("profile", "Меню пары") + "</p></details>"
    )
    lines = [title, ""] + [f"<b>{escape(k)}</b> · {escape(str(v))}" for k, v in info]
    if expanded:
        lines.extend(["", f"✨ <b>{summary}</b>", ""])
        lines.extend(f"{escape(k)} · <b>{v}</b>" for k, v in actions)
    return rich, "\n".join(lines)
