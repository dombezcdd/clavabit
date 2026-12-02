# -*- coding: utf-8 -*-
"""Статья «Правила чата» в Telegraph с обложкой. Публикуется при запуске бота и по команде «правила обновить»."""

import hashlib
import json

from config import CHAT_TAG
from database.state import state_get, state_set

TITLE = "Правила чата"
RAW_COVER = "https://raw.githubusercontent.com/dombezcdd/clavabit/main/assets/rules.jpg"


def _ul(items):
    return {"tag": "ul", "children": [{"tag": "li", "children": [i]} for i in items]}


def _h(t):
    return {"tag": "h3", "children": [t]}


def _p(*c):
    return {"tag": "p", "children": list(c)}


def _a(u, t):
    return {"tag": "a", "attrs": {"href": u}, "children": [t]}


def nodes(cover):
    n = []
    if cover:
        n.append({"tag": "figure", "children": [{"tag": "img", "attrs": {"src": cover}}]})
    n += [
        _p("Правила действуют для всех участников чата ", _a("https://t.me/clavekchat", "@clavekchat"),
           ". Нажимая «вступить», ты соглашаешься с ними. Незнание правил от ответственности не освобождает."),
        _h("📌 1. Общие правила"),
        _ul(["Не ищи лазейки в правилах: решает дух правила, а не буква.",
             "Попрошайничество и ложные жалобы запрещены.",
             "Администрация вправе наказать за то, чего нет в списке, если это мешает чату."]),
        _h("🗣 2. Оскорбления и конфликты"),
        _ul(["Запрещены оскорбления участников и их родственников.",
             "Запрещены оскорбления по национальности, религии и другим личным признакам.",
             "Не провоцируй и не продолжай конфликт после просьбы администрации."]),
        _h("🚫 3. Спам и флуд"),
        _ul(["Запрещены флуд и массовая отправка однотипного контента.",
             "Запрещена «лесенка»: слова по одной строке или серия коротких сообщений подряд. Бот удаляет такие сообщения сам.",
             "Бессмысленный спам сообщениями ради очков, славКоинов или конкурса: владелец вправе забрать часть славКоинов, "
             "а при повторах дать мут или бан.",
             "Реклама без разрешения администрации и спам ботами запрещены."]),
        _h("🔞 4. Нежелательный контент"),
        _ul(["Материалы 18+, шокирующий контент и чужая реклама запрещены."]),
        _h("⚠️ 5. Обман и вред"),
        _ul(["Обман участников и выдача себя за другого или за администрацию запрещены.",
             "Угрозы запрещены.",
             "Распространение личных данных: перманентный бан."]),
        _h("💰 6. славКоины и бот"),
        _ul(["Накрутка славКоинов и очков, в том числе через несколько аккаунтов, запрещена: обнуление баланса и наказание.",
             "Нашёл баг? Сообщи администрации. Использование бага ради выгоды считается нарушением.",
             "Нельзя обменивать славКоины и подарки на деньги или чужие аккаунты за пределами бота.",
             "Бессмысленные сообщения ради славКоинов можно штрафовать славКоинами: сумма на усмотрение владельца.",
             "Подарки за конкурсы и розыгрыши выдаёт владелец вручную, пишите ему только после объявления итогов."]),
        _h("🏆 7. Конкурсы и реклама @bloya"),
        _ul(["Каждые 3 дня проходит конкурс: побеждают 3 игрока по заработанным славКоинам и активности. Считается прирост, а не баланс, "
             "так что выиграть может и новичок.",
             "У победителей монеты обнуляются, а доход на 3 дня снижается на 30%. Подряд два раза победить нельзя.",
             "Владелец и накрутчики в конкурсе не участвуют.",
             "Поставь @bloya в имя и участвуй в еженедельном розыгрыше подарков (по воскресеньям). Условие проверяется в момент розыгрыша.",
             "Для участия в розыгрышах поставь реакцию на закреплённом посте."]),
        _h("🛡 8. Администрация"),
        _ul(["Администраторы соблюдают правила наравне со всеми.",
             "Действуют беспристрастно, не удаляют сообщения без причины и не спорят публично с нарушителями.",
             "За злоупотребление властью снимают с должности."]),
        _p("Админы: ", _a("https://t.me/swagslave", "@swagslave"), ", ", _a("https://t.me/igaryan2016", "@igaryan2016"), ", ",
           _a("https://t.me/Xar4uk", "@Xar4uk"), ", ", _a("https://t.me/exaltatio", "@exaltatio"), "."),
        _h("⚖️ 9. Наказания"),
        _ul(["Лесенка или флуд: удаление сообщения, при повторах варн.",
             "Оскорбления и провокации: варн, мут от 1 часа до суток.",
             "3 варна: автоматический мут на сутки.",
             "Бессмысленный спам ради славКоинов: штраф славКоинами (часть или весь баланс).",
             "Накрутка, обман, использование багов: обнуление славКоинов и бан.",
             "Реклама, 18+, шок-контент: мут или бан.",
             "Личные данные, угрозы, повторные серьёзные нарушения: перманентный бан."]),
        {"tag": "blockquote", "children": ["Не согласен с наказанием? Напиши администратору спокойно и по делу: ошибки случаются, и мы их исправляем."]},
    ]
    return n


async def _upload_cover(c):
    from services.rules_card import rules_card
    try:
        r = await c.post("https://telegra.ph/upload", files={"file": ("rules.jpg", rules_card().read(), "image/jpeg")})
        src = r.json()[0]["src"]
        return "https://telegra.ph" + src if src.startswith("/") else src
    except Exception:
        return RAW_COVER


async def rules_article_sync():
    """Создаёт/обновляет статью. -> ссылка."""
    import httpx
    async with httpx.AsyncClient(timeout=30) as c:
        cover = state_get("rules_cover_url")
        if not cover:
            cover = await _upload_cover(c)
            state_set("rules_cover_url", cover)
        content = json.dumps(nodes(cover), ensure_ascii=False)
        ver = hashlib.md5(content.encode()).hexdigest()
        if state_get("rules_ver") == ver and state_get("rules_url"):
            return state_get("rules_url")
        token = state_get("tgph_token")
        if not token:
            r = (await c.post("https://api.telegra.ph/createAccount", data={
                "short_name": "clavekbot", "author_name": CHAT_TAG})).json()
            if not r.get("ok"):
                raise RuntimeError(f"createAccount: {r}")
            token = r["result"]["access_token"]
            state_set("tgph_token", token)
        path = state_get("rules_path")
        r = {}
        if path:
            r = (await c.post("https://api.telegra.ph/editPage", data={
                "access_token": token, "path": path, "title": TITLE, "content": content, "author_name": CHAT_TAG})).json()
            if not r.get("ok"):
                path = None
        if not path:
            r = (await c.post("https://api.telegra.ph/createPage", data={
                "access_token": token, "title": TITLE, "content": content, "author_name": CHAT_TAG})).json()
        if not r.get("ok"):
            raise RuntimeError(f"rules article: {r}")
        state_set("rules_path", r["result"]["path"])
        state_set("rules_url", r["result"]["url"])
        state_set("rules_ver", ver)
        return r["result"]["url"]
