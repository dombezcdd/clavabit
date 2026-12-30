"""Справка, настройки и личная активность. Переходы не меняют баланс."""
import time

from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as K
from telegram.error import Forbidden, TelegramError
from config import ALLOWED, CHAT_TAG, CHAT_ID
from core.utils import disp, esc, now, today, touch, urow
from core.logger import log
from database.db import db
from database.state import state_get, state_set
from handlers.flow_ui import present
from services import community as stats, hub_art as art
from services.profile_tags import TAGS, current as current_tag, locks as tag_locks, select_tag
from services.stats import month_start, week_start

PERIODS = {"day": "дня", "week": "недели", "month": "месяца"}
GUIDE = {
    "people": ("Профиль", "«профиль» · открыть свою карточку\n«анкета» · посмотреть анкету\n"
               "«репутация @ник» · оценки и история\n«+реп @ник за помощь» · оценка с комментарием\nДля анонимного минуса нажми «−1» или напиши «-реп @ник причина» в личке бота. Комментарий увидят другие.\n«нфт профиль» · избранные подарки\n«!ссылка на NFT» · анимация и редкость\n«значки» · твоя коллекция\n«мои теги» · выбрать тег профиля\n\n"
               "Ответь словом «профиль» или «анкета» на сообщение, чтобы посмотреть данные участника. "
               "Свой фон можно сменить в личке."),
    "chat": ("Общение", "«топ» · показатели за день, неделю или месяц\n«битва мнений» · один опрос в день\n"
             "«славчан привет» · поговорить с ботом. Продолжай ответом на его сообщение.\n"
             "«славчан память» · что он помнит о тебе\n\n"
             "«дорисуй» · рисуйте по очереди, угадывайте в чате\n«крокодил» · объясни слово за две минуты\n«бункер» · обсуждение и тайное голосование для 3–8 игроков\n"
             "«пасс» · задания и награды сезона\n"
             "«правда или действие» · выбери вопрос или задание\n«активность» · мишка за 300 сообщений за два дня\n\n"
             "Чтобы выбрать цитату дня, ответь словом «цитата» на чужую фразу. Можно изменить выбор."),
    "jobs": ("Работа и бизнес", "«найти работу» · список профессий\n«работать» · начать смену\n"
             "«моя работа» · стаж и следующее повышение\n«уволиться» · оставить должность\n\n"
             "«бизнес» · касса и прогноз\n«собрать доход» · забрать деньги\n"
             "«улучшить бизнес» · сравнить уровни и подтвердить покупку"),
    "family": ("Дом и семья", "«недвижимость» · цены и прибавки к зарплате\n«зоомагазин» · выбрать питомца\n"
               "«питомцы» · кому нужен корм\n«покормить питомца» · накормить голодных\n\n"
               "«семья» · посмотреть семью\n«свидетельство» · общая карточка"),
    "quote": ("Цитата дня", "Ответь «цитата» на текст другого участника. Сообщения ботов, пересылки "
              "и свои фразы выбрать нельзя.\n\nОдин голос в день. Если передумаешь, выбери другую фразу. "
              "Утром бот ответит на сообщение победителя."),
}


def _btn(uid, title, action):
    return B(title, callback_data=f"hub:{uid}:{action}")


def _personal(uid):
    return [_btn(uid, "Сегодня", "today"), _btn(uid, "Мой топ", "rank"), _btn(uid, "Значки", "badges")]


def _setting_link(bot):
    return B("⚙️ Настройки", url=f"https://t.me/{bot.username}?start=settings")


def _settings(uid, bot):
    pref = stats.prefs(uid)
    theme = state_get(f"work_theme:{uid}", "dark")
    text = ("⚙️ <b>Твои настройки</b>\n\n"
            "Формат новых меню, топа, бизнеса и карточек питомцев можно переключить на текст.\n\n"
            "Пропуск «Моя работа» доступен в тёмной и светлой теме. Для своего фона выбери Flow.\n\n"
            "Период по умолчанию применяется к команде «топ».\n\n"
            "Уведомление о кассе приходит в личку не чаще раза в день, если накопился доход за сутки. "
            "По умолчанию оно отключено.")
    button = lambda name, key: _btn(uid, name, key)
    rows = [[button(("✓ " if pref["compact"] == i else "")+name, "format"+str(i))
             for i, name in enumerate(("Карточки", "Текст"))],
            [button(("✓ " if pref["period"] == key else "")+title, "period"+key)
             for key,title in zip(PERIODS,("День","Неделя","Месяц"))],
            [button("Отключить уведомление о кассе" if pref["reminders"] else "Включить уведомление о кассе",
                    "notify0" if pref["reminders"] else "notify1")],
            [button(("✓ " if theme==key else "")+title, "work"+key)
             for key,title in (("dark","Тёмный"),("light","Светлый"),("flow","Flow"))],
            [B("Сезонные фоны и рамки", url=f"https://t.me/{bot.username}?start=style")],
            [B("Выбрать фон", url=f"https://t.me/{bot.username}?start=flow"), button("Помощь","help")]]
    return text, K(rows)


async def show(update, context, page="help"):
    chat, user = update.effective_chat, update.effective_user
    if not chat or not user or user.is_bot or getattr(update.effective_message, "business_connection_id", None):
        return
    private = chat.type == "private" and chat.id == user.id
    if not private and chat.id not in ALLOWED:
        return
    uid, bot = user.id, context.bot
    edit = bool(update.callback_query)
    def btn(title, key):
        return _btn(uid, title, key)
    if page == "tags":
        touch(user)
        row = urow(uid)
        from services.member_tags import current as paid_tag
        custom = paid_tag(uid)
        selected, locked = current_tag(row), tag_locks(row)
        text = "<b>Мои теги</b>\n\n" + ("Сейчас · " + TAGS[selected] if selected else "Тег пока не выбран")
        text += "\nВыбери один тег. Он появится под именем при следующем открытии профиля."
        if custom:
            text = f"<b>Мои теги</b>\n\nСейчас · {custom}\nВ профиле и основном чате."
            return await present(update, text, K([[B("⭐ Донат ↗", url=f"https://t.me/{bot.username}?start=donat")]]), edit=edit)
        if locked:
            text += "\n\n" + "\n".join(f"{TAGS[k]} · {v.lower()}" for k, v in locked.items())
        buttons = [btn(("✓ " if k == selected else "🔒 " if k in locked else "") + label, "tag_" + k)
                   for k, label in TAGS.items()]
        rows = [buttons[i:i+2] for i in range(0, len(buttons), 2)]
        if state_get(f"profile_tag:{uid}"):
            rows.append([btn("Снять личный тег", "tag_off")])
        editing = edit and update.callback_query.data.startswith(f"hub:{uid}:tag_")
        return await present(update, text, K(rows), edit=editing)
    if page == "settings":
        if not private:
            return await present(update, "Управляй фоном, форматом и уведомлениями в личке.",
                                 K([[_setting_link(bot)]]), edit=edit)
        text, kb = _settings(uid, bot)
        return await present(update, text, kb, edit=edit)
    if page == "help" or page in GUIDE:
        rows = [[btn("Профиль","people"), btn("Общение","chat")],
                [btn("Работа и бизнес","jobs"), btn("Дом и семья","family")]]
        if not private:
            rows.append(_personal(uid))
        rows.append([btn("Настройки","settings") if private else _setting_link(bot)])
        url = state_get("tgph_url") or ""
        if url.startswith("https://"):
            rows[-1].append(B("Все команды", url=url))
        else:
            rows[-1].append(btn("Все команды", "all"))
        if page == "help":
            rows.append([B("⭐ Донат ↗", url=f"https://t.me/{bot.username}?start=donat")])
            text = f"📋 <b>Помощь</b>\n\nВыбери раздел. Команды можно писать обычными словами в чате {CHAT_TAG}."
        else:
            title, body = GUIDE[page]
            text = f"<b>{title}</b>\n\n{body}"
            rows.insert(0,[btn("‹ Все разделы","help")])
            if page == "chat" and not private:
                rows.insert(0,[btn("Пасс сезона","pass")])
        # Не показываем личный фон в общей справке по чужому запросу.
        return await present(update, text, K(rows), art.guide if not private else None, edit=edit)
    if page == "all":
        from content.texts import HELP_TEXT
        return await present(update, HELP_TEXT, K([[btn("‹ Помощь","help")]]), edit=edit)
    if private:
        return await present(update, f"Эту команду можно использовать в чате {CHAT_TAG}.")
    touch(user)
    row = urow(uid)
    if page == "rank":
        page = stats.prefs(uid)["period"]
    if page in PERIODS:
        start = {"day": today, "week": week_start, "month": month_start}[page]()
        rows = stats.ranking(uid, start, today())
        me = next((r for r in rows if r["user_id"]==uid), None)
        place, count = (me["place"],me["total"]) if me else (0,0)
        leaders = [(r["name"] or "Участник",r["total"]) for r in rows[:10]]
        caption = [f"📊 <b>Топ {PERIODS[page]}</b>", ""]
        caption.extend(f"{i}. {esc(name[:32])} · {score:,}".replace(",", " ") for i,(name,score) in enumerate(leaders,1))
        if not leaders:
            caption.append("За этот период ещё нет сообщений.")
        caption.extend(["", f"Твоё место · №{place} · {count}" if place else "Ты пока вне рейтинга."])
        kb = K([[btn(("✓ " if key==page else "")+title,key) for key,title in
                 zip(PERIODS,("День","Неделя","Месяц"))], [btn("Сегодня","today"),btn("Рекорды","records")]])
        return await present(update, "\n".join(caption), kb, art.top,
                             (PERIODS[page],leaders,place,count), edit=edit)
    kb = K([_personal(uid), [btn("Рекорды","records"),btn("Репутация","rep"),btn("Помощь","help")]])
    if page == "rep":
        from handlers.reputation import show as show_reputation
        return await show_reputation(update, context, uid)
    days, (date,best) = stats.days_and_record(uid)
    if page == "badges":
        have = stats.badges(row,best)
        entries = [(name, "Открыт" if key in have else "Пока закрыт", desc, key in have)
                   for key,name,desc in stats.BADGES]
        title = f"Значки чата · {len(have)} из {len(entries)}"
        cap = "🏅 <b>"+title+"</b>\n\n" + "\n".join(
            ("✓ " if unlocked else "▫️ ")+name+" · "+desc for name,_,desc,unlocked in entries)
        seasonal = [r[0] for r in db.execute("SELECT badge FROM flow_badges WHERE uid=? AND badge LIKE 'season_%' ORDER BY day DESC LIMIT 8", (uid,))]
        if seasonal:
            cap += "\n\n<b>Значки пасса</b>\n" + "\n".join(
                ("Друг чата" if key.endswith("_10") else "Душа компании") + " · сезон " + key.split("_")[1]
                for key in seasonal)
        return await present(update,cap,kb,art.badge_grid,(title,entries),edit=edit)
    if page == "records":
        caption = (f"🏆 <b>Личные рекорды</b>\n\nЛучший день · {best} сообщений"
                   + (f" ({date})" if best else "") +
                   f"\nЗа последние 7 дней · {sum(days)}\nСегодня · {days[-1]}\nВсего · {row['total'] or 0}")
        return await present(update,caption,kb,art.records,(days,best,date),edit=edit)
    if page == "today":
        from handlers.work import _availability
        from services.jobs import JOBS, my_pets, open_task
        from services.business import status
        ranked = stats.ranking(uid, today(), today())
        pos = next((r["place"] for r in ranked if r["user_id"]==uid), 0)
        task = open_task(uid)
        if task and task["expires"] > time.time():
            shift = "Идёт смена"
        elif row["job"] in JOBS:
            shift = _availability(row, CHAT_ID if private else chat.id)[0].replace("доступна сейчас","Доступна")
        else:
            shift = "Нет работы"
        pets = my_pets(uid)
        hungry = sum(p["fed_day"] != today() for p in pets)
        feed = f"Без корма · {hungry}" if hungry else ("Сыты" if pets else "Нет питомцев")
        voted = db.execute("SELECT 1 FROM quote_votes WHERE chat=? AND day=? AND uid=?",
                           (chat.id,today(),uid)).fetchone()
        quote = "Голос учтён" if voted else "Есть голос"
        b = status(uid)
        caption = (f"📆 <b>Сегодня · {esc(disp(user))}</b>\n\nСообщения · {days[-1]}\n"
                   f"Место · {pos or 'вне рейтинга'}\nСмена · {shift}\nПитомцы · {feed}\nЦитата · {quote}")
        actions = [[btn("Моя работа" if row["job"] in JOBS else "Вакансии","work"),
                    btn("Питомцы","pets"),btn("Мой топ","rank")],
                   [btn("Цитата","quote"),btn("Рекорды","records"),btn("Значки","badges")],
                   [btn("Репутация","rep"),btn("Помощь","help"),_setting_link(bot)]]
        actions.insert(1, [btn("Пасс сезона","pass"),btn("Игры и общение","chat")])
        if b:
            caption += f"\nКасса · {b.cash} славКоин"
            actions.insert(1, [btn("Открыть бизнес","business")])
        name = "@"+user.username if user.username else disp(user)
        return await present(update,caption,K(actions),art.today,
                             (name,days[-1],pos,days,shift,feed,quote),edit=edit)


async def on_hub(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if len(parts)!=3 or not q.message or parts[1] != str(q.from_user.id):
        return await q.answer("Открой своё меню командой «помощь».")
    uid, page = q.from_user.id, parts[2]
    chat = update.effective_chat
    private = chat.type == "private" and chat.id == uid
    if not private and chat.id not in ALLOWED:
        return await q.answer()
    if getattr(q.message,"business_connection_id",None):
        return await q.answer()
    if page.startswith("tag_"):
        from services.member_tags import current as paid_tag
        if paid_tag(uid):
            return await q.answer("Сейчас действует личный тег из раздела «Донат».")
        touch(q.from_user)
        await q.answer(select_tag(urow(uid), page[4:]))
        return await show(update, context, "tags")
    if page in ("worklight", "workdark", "workflow"):
        if not private:
            return await q.answer("Измени оформление в личке с ботом.")
        state_set(f"work_theme:{uid}", page[4:])
        await q.answer("Оформление сохранено")
        return await show(update, context, "settings")
    if page.startswith(("period","notify","format")):
        if not private:
            return await q.answer("Измени настройки в личке с ботом.")
        setting = {"format0":("compact",0), "format1":("compact",1),
                   "notify0":("reminders",0),"notify1":("reminders",1),
                   **{"period"+p:("period",p) for p in PERIODS}}.get(page)
        if not setting:
            return await q.answer()
        stats.change(uid,*setting)
        await q.answer("Сохранено")
        return await show(update,context,"settings")
    if page=="pass" and not private:
        from handlers.passcmd import show_pass
        await q.answer()
        touch(q.from_user)
        return await show_pass(update)
    if page=="business" and not private:
        from handlers.finance import _business
        return await _business(update,q.from_user,"view")
    await q.answer()
    if not private and page in ("shift", "access"):
        touch(q.from_user)
        if page == "access":
            from services.work_access import status
            from core.helpers import reply
            return await reply(update, status(chat.id, uid),
                               reply_markup=K([[_btn(uid, "Моя работа", "work")]]))
        from handlers.work import life_work
        return await life_work(update, context)
    if not private and page=="work":
        from handlers.work import life_job_my, life_jobs_find
        from services.jobs import JOBS
        touch(q.from_user)
        action = life_job_my if urow(uid)["job"] in JOBS else life_jobs_find
        return await action(update,context)
    if not private and page=="pets":
        from handlers.houses_pets import life_pet_my
        return await life_pet_my(update,context)
    return await show(update,context,page)


async def cmd_today(update, context):
    await show(update,context,"today")


async def cmd_settings(update, context):
    await show(update,context,"settings")


_last_reminder_check = 0


async def reminders(bot):
    """Только по явному запросу из лички. Одна сводка в сутки, без массовых рассылок."""
    global _last_reminder_check
    if time.monotonic() - _last_reminder_check < 600 or not 10 <= now().hour < 21:
        return
    _last_reminder_check = time.monotonic()
    from services.business import status
    from core.ranks import in_chat
    day = today()
    rows = db.execute("SELECT uid FROM flow_prefs JOIN business ON user_id=uid "
                      "WHERE reminders=1 AND sent<>? ORDER BY sent,uid",(day,)).fetchall()
    delivered = 0
    for r in rows:
        uid = r["uid"]
        b = status(uid)
        if delivered >= 10:
            break
        if b and b.cash >= b.tier.daily:
            try:
                from config import CHAT_ID
                if not await in_chat(bot,CHAT_ID,uid):
                    continue
                with db:
                    claimed = db.execute("UPDATE flow_prefs SET sent=? WHERE uid=? AND sent<>? AND reminders=1",
                                         (day,uid,day))
                if claimed.rowcount:
                    delivered += 1
                    await bot.send_message(uid, text=f"🏪 {b.tier.name}\n\nВ кассе {b.cash} славКоин. "
                                           "Чтобы забрать их, напиши «собрать доход» в чате.\n\n"
                                           "Отключить напоминание можно в /settings.")
            except Forbidden:
                stats.change(uid, "reminders", 0)
            except TelegramError:
                log.warning("Не удалось доставить напоминание о кассе")
