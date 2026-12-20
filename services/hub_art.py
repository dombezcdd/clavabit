from PIL import ImageDraw
from services.flow_art import WHITE, GRAY, DARK, jpeg, progress_bar
from services.flow_details import _canvas, _stats
from services.community_art import MINT, HONEY, BLUE, ROSE, EDGE, PANEL, number


def heading(label, text):
    label(57, 86, text, 36, 585)


def today(user, score, position, days, work, play, vote, background):
    im, draw, label = _canvas(background)
    heading(label, "Сегодня   /   " + user)
    label(51, 238, number(score), 110, 475, WHITE, "ExtraBold")
    label(57, 302, "сообщений за день", 29, 576, GRAY, "Regular")
    for i, count in enumerate(days):
        x = 533 + i*57
        h = max(6, int(156 * count / max(max(days), 1)))
        draw.rounded_rectangle((x, 322-h, x+35, 322), 8, fill=MINT if i == 6 else "#96B7ED")
    label(56, 410, f"Твоё место   ·   №{position}" if position else "Пока вне рейтинга", 24, 450)
    label(941, 410, "За последние 7 дней", 23, 405, GRAY, "Regular", "rs")
    draw.line((58, 439, 941, 439), fill=EDGE, width=2)
    _stats(label, [("Смена", work), ("Питомцы", play), ("Цитата дня", vote)])
    return jpeg(im)


def top(period, entries, place, count, background):
    im, draw, label = _canvas(background)
    draw.rounded_rectangle((36,110,962,541),24,fill="#121721")
    heading(label, "Топ " + period)
    label(57, 153, "Участник", 22, 355, GRAY)
    label(941, 153, "Сообщения", 22, 290, WHITE, "Bold", "rs")
    if not entries:
        label(58, 337, "Пока нет сообщений", 36, 835, GRAY)
    for i,(name,score) in enumerate(entries[:5]):
        y=217+i*74
        if i>0:
            draw.line((58,y-49,941,y-49), fill=EDGE,width=1)
        tone=[HONEY, "#D0DFFF","#F3B38F",GRAY,GRAY][i]
        label(58,y,str(i+1).zfill(2),25,61,tone)
        label(123,y,name,30,366)
        width=213*score/max(1,entries[0][1])
        draw.rounded_rectangle((520,y-14,520+width,y-5),4,fill=tone)
        label(941,y,number(score),30,175,WHITE,"Bold","rs")
    draw.rounded_rectangle((53,552,947,640),20,fill="#1A2735")
    label(82,607,f"№{place}   ·   Твоё место" if place else "Пока вне рейтинга",28,542,BLUE)
    label(918,607,number(count),30,246,WHITE,"Bold","rs")
    return jpeg(im)


def reputation(net, up, down, people, background):
    im, draw, label = _canvas(background)
    heading(label, "Репутация")
    label(50, 245, f"{net:+d}", 112, 574, MINT if net >= 0 else ROSE, "ExtraBold")
    label(58, 305, "общая репутация", 28, 590, GRAY, "Regular")
    label(58, 412, "Доля плюсов с v204", 24, 513)
    label(941, 412, f"{round(100*up/(up+down))}%" if up+down else "Нет оценок", 26, 217, MINT, "Bold", "rs")
    progress_bar(draw,up/max(1,up+down))
    _stats(label,[("Плюсы",number(up)),("Минусы",number(down)),("Оценили",number(people))])
    return jpeg(im)


def contest(count, end, bears, background):
    im, draw, label = _canvas(background)
    heading(label, "Активность   /   48 часов")
    goal = 300 if not bears else 600
    label(50, 237, number(count), 108, 612, WHITE, "ExtraBold")
    label(58, 301, "сообщений учтено", 29, 511, GRAY, "Regular")
    title = "Цель достигнута" if count >= goal else ("До второго мишки" if bears else "До мишки")
    label(58, 411, title, 25, 490, MINT if count >= goal else WHITE)
    label(941, 411, f"{min(count, goal)} / {goal}", 24, 325, WHITE, "Bold", "rs")
    progress_bar(draw, min(1, count / goal))
    _stats(label, [("Осталось", number(max(0, goal-count))), ("Мишки", f"{bears} из 2"), ("До · МСК", end)])
    return jpeg(im)


def guide(background):
    im, draw, label = _canvas(background)
    heading(label, "Помощь")
    label(55, 193, "Команды чата", 65, 769, WHITE,"ExtraBold")
    label(58, 251,"Выбери раздел под карточкой",27,746,WHITE,"Regular")
    for i,(title,sub) in enumerate([("Профиль","Анкета, фон и репутация"),("Общение","Опросы, цитаты и топ"),("Работа","Смены и повышение"),("Дом","Жильё и питомцы")]):
        x, y = 55+i%2*456, 313+i//2*155
        draw.rounded_rectangle((x,y,x+430,y+134),20,fill=PANEL,outline=EDGE,width=2)
        label(x+23,y+53,title,30,363)
        label(x+23,y+100,sub,22,384,GRAY,"Regular")
    return jpeg(im)


def quote_result(date, votes, background=("8654E0", None)):
    im, draw, label = _canvas(background)
    heading(label, "Цитата дня")
    label(52, 239, str(votes), 100, 710, WHITE, "ExtraBold")
    label(58, 310, "Голосов за фразу", 30, 750, GRAY)
    draw.line((58,442,941,442),fill=EDGE,width=2)
    _stats(label, [("Дата",date),("Оригинал","В ответе выше")])
    return jpeg(im)


def records(days, record, date, background):
    im, draw, label = _canvas(background)
    heading(label,"Личные рекорды")
    label(52,235,number(record),110,730,BLUE,"ExtraBold")
    label(58,304,"Лучший день   ·   "+(date or "пока нет данных"),29,850,WHITE)
    draw.line((58,442,941,442),fill=EDGE,width=2)
    _stats(label,[("Сегодня",number(days[-1])),("За 7 дней",number(sum(days))),("Пик недели",number(max(days)))])
    return jpeg(im)


def badge_grid(title, entries, background):
    im, draw, label = _canvas(background)
    heading(label, title)
    for i, (name, state, hint, earned) in enumerate(entries):
        x,y = 55+i%2*456, 161+i//2*156
        color = MINT if earned else GRAY
        draw.rounded_rectangle((x,y,x+430,y+137),20,fill=PANEL,outline=EDGE,width=2)
        draw.regular_polygon((x+44,y+41,18),n_sides=6,fill=color if earned else EDGE)
        label(x+81, y+51, name, 25, 318, WHITE if earned else GRAY)
        label(x+25, y+87, state, 21, 390, color)
        label(x+25, y+116, hint, 20, 390, GRAY, "Regular")
    return jpeg(im)


def pass_card(pts, level, maximum, per, left, ready, background):
    im, draw, label = _canvas(background)
    heading(label, "Пасс чата")
    label(52,231, f"Уровень {level}", 79, 826, WHITE, "ExtraBold")
    label(57,301, f"Очки · {number(pts)}    /    Дней до конца · {left}", 26, 798, WHITE, "Regular")
    label(57,410,"Все уровни открыты" if level == maximum else f"До уровня {level+1}",24,614)
    label(940,410, "Готово" if level == maximum else f"{pts%per} / {per}",24,275,MINT,"Bold","rs")
    progress_bar(draw, 1 if level == maximum else pts%per/per)
    _stats(label,[("Можно забрать",str(ready)),("Фоны","5 и 20"),("Рамки","10 и 30")])
    return jpeg(im)
