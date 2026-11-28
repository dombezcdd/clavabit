# -*- coding: utf-8 -*-
"""Статья «Сотрудничество» в Telegraph с обложкой. Публикуется при запуске бота и при смене текста."""

import hashlib
import json

from config import CHAT_TAG
from database.state import state_get, state_set

TITLE = "Сотрудничество"
RAW_COVER = "https://raw.githubusercontent.com/dombezcdd/clavabit/main/assets/coop.jpg"


def _ul(items):
    return {"tag": "ul", "children": [{"tag": "li", "children": [i]} for i in items]}


def nodes(cover):
    n = []
    if cover:
        n.append({"tag": "figure", "children": [{"tag": "img", "attrs": {"src": cover}}]})
    n += [
        {"tag": "p", "children": ["Зарабатывай на видео и привлечении аудитории. Связь: ",
                                  {"tag": "a", "attrs": {"href": "https://t.me/swagslave"}, "children": ["@swagslave"]}]},
        {"tag": "h3", "children": ["💵 Выплата за просмотры"]},
        _ul(["1000 просмотров = 1$", "от 0.5$ до 5$ за видео (засчитываются 1000–10 000 просмотров)",
             "вывод: Telegram Stars, USDT или TON"]),
        {"tag": "h3", "children": ["💬 Бонус за комментарии"]},
        {"tag": "p", "children": ["50 комментариев под видео в TikTok = 15 ⭐ Telegram Stars (от 50 до 100). "
                                  "Следи, чтобы TikTok не удалял комментарии."]},
        {"tag": "h3", "children": ["✅ Правила видео"]},
        _ul(["хорошее качество, сильная идея и сценарий", "правильный юзернейм в видео", "аудитория должна хотеть перейти"]),
        {"tag": "h3", "children": ["❌ Откажем в выплате, если"]},
        _ul(["используется накрутка", "контент украден", "указан неправильный юзернейм", "видео не соответствует условиям"]),
        {"tag": "h3", "children": ["📝 Как получить выплату"]},
        {"tag": "ol", "children": [
            {"tag": "li", "children": ["Заявку можно подать не раньше чем через 5 дней после публикации видео."]},
            {"tag": "li", "children": ["Пришли юзернеймы приглашённых, скриншоты переходов и доказательство, что ссылку отправил именно ты."]},
            {"tag": "li", "children": ["Сделай это в течение 1–3 дней после выполнения условий. Проверка может занять время."]}]},
        {"tag": "blockquote", "children": ["Пожалуйста, не пиши слишком часто: у меня тоже есть свои дела. "
                                           "Я отвечу, как только смогу."]},
    ]
    return n


async def _upload_cover(c):
    from services.coop_card import coop_card
    try:
        r = await c.post("https://telegra.ph/upload", files={"file": ("coop.jpg", coop_card().read(), "image/jpeg")})
        src = r.json()[0]["src"]
        return "https://telegra.ph" + src if src.startswith("/") else src
    except Exception:
        return RAW_COVER


async def coop_article_sync():
    """Создаёт/обновляет статью. -> ссылка или None."""
    import httpx
    async with httpx.AsyncClient(timeout=30) as c:
        cover = state_get("coop_cover_url")
        if not cover:
            cover = await _upload_cover(c)
            state_set("coop_cover_url", cover)
        content = json.dumps(nodes(cover), ensure_ascii=False)
        ver = hashlib.md5(content.encode()).hexdigest()
        if state_get("coop_ver") == ver and state_get("coop_url"):
            return state_get("coop_url")
        token = state_get("tgph_token")
        if not token:
            r = (await c.post("https://api.telegra.ph/createAccount", data={
                "short_name": "clavekbot", "author_name": CHAT_TAG})).json()
            if not r.get("ok"):
                raise RuntimeError(f"createAccount: {r}")
            token = r["result"]["access_token"]
            state_set("tgph_token", token)
        path = state_get("coop_path")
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
            raise RuntimeError(f"coop article: {r}")
        state_set("coop_path", r["result"]["path"])
        state_set("coop_url", r["result"]["url"])
        state_set("coop_ver", ver)
        return r["result"]["url"]
