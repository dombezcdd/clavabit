"""Персональные карточки Flow. Без обращений к базе и Telegram."""
from PIL import ImageDraw

from services.flow_art import DARK, GRAY, WHITE, _fit, flow_canvas, jpeg, progress_bar
from services.work_card import _line


def _canvas(background):
    im = flow_canvas(*background)
    draw = ImageDraw.Draw(im)

    def label(x, y, text, size, width, color=WHITE, weight="Bold", anchor="ls"):
        value, font = _fit(_line(str(text)), size, width, weight, 17)
        draw.text((x, y), value, fill=color, font=font, anchor=anchor,
                  stroke_width=int(bool(background[1]) and y < 350), stroke_fill=DARK)

    return im, draw, label


def _stats(label, items):
    step = 884 // len(items)
    for i, (title, value) in enumerate(items):
        x = 58 + i * step
        label(x, 521, title, 22, step-20, GRAY)
        label(x, 586, value, 37, step-20)


def form_card(*, name, subtitle, clan, rep, facts, background, citizen=None):
    im, draw, label = _canvas(background)
    label(58, 85, "Анкета", 27, 530)
    label(52, 219 if citizen else 232, name, 92, 765, WHITE, "ExtraBold")
    label(58, 277 if citizen else 295, subtitle, 28, 740, WHITE if background[1] else GRAY, "Regular")
    if citizen:
        from services.world_art import citizen_row
        citizen_row(im, 348, citizen, bool(background[1]))
    if clan:
        label(58, 409, "Клан   ·   " + clan, 25, 535)
    label(941, 409, f"Репутация   {rep:+d}" if rep else "Репутация   0", 25, 330, "#a6c6ff", anchor="rs")
    draw.line((58, 441, 941, 441), fill="#303747", width=2)
    if facts:
        _stats(label, facts)
    else:
        label(58, 551, "Дополнительные данные пока не указаны", 28, 875, GRAY)
    return jpeg(im)


def employee_card(*, job, rank, person, shifts, promotion, pay, pause, available, background):
    im, draw, label = _canvas(background)
    label(58, 85, "Моя работа", 27, 530)
    label(52, 232, job, 82, 855, WHITE, "ExtraBold")
    label(58, 299, f"{person}   ·   {rank}", 26, 760, WHITE if background[1] else GRAY, "Regular")
    label(58, 410, f"До звания «{promotion[1]}»" if promotion else "Высшее звание", 23, 515)
    label(941, 410, f"{shifts} / {promotion[0]} смен" if promotion else f"Смен завершено · {shifts}",
          23, 340, anchor="rs")
    progress_bar(draw, min(1, shifts/promotion[0]) if promotion else 1)
    _stats(label, [("За смену", pay), ("Перерыв", pause), ("Следующая смена", available)])
    return jpeg(im)


def vacancies_card(items, current, background):
    im, draw, label = _canvas(background)
    label(58, 86, "Биржа труда", 38, 565)
    label(58, 133, "Оплата за смену и перерыв", 23, 620, WHITE if background[1] else GRAY, "Regular")
    for i, (key, name, pay, hours, locked) in enumerate(items):
        x, y = 55 + i % 2 * 457, 174 + i // 2 * 157
        active = key == current
        accent = "#8ce9c5" if active else GRAY if locked else "#aacbff"
        draw.rounded_rectangle((x, y, x + 433, y + 139), 19, fill="#191f2c",
                               outline=accent if active else "#303747", width=2)
        label(x + 21, y + 44, name, 29, 391, GRAY if locked else WHITE)
        mins = round(hours * 60)
        pause = f"{mins // 60} ч" + (f" {mins % 60} мин" if mins % 60 else "") if mins >= 60 else f"{mins} мин"
        label(x + 21, y + 84, f"{pay} славКоин   ·   {pause}", 21, 390, WHITE, "Regular")
        status = "Твоя работа" if active else "Закрыто" if locked else "Доступно"
        label(x + 21, y + 118, status, 19, 390, accent)
    return jpeg(im)
