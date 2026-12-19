"""Строгий разбор срока для команд модерации."""
import re
from core.durations import UNITS, parse_duration

MAX_MINUTES = 365 * 1440


def duration(words):
    """Возвращает минуты и слова причины. Неверный срок не заменяем часом."""
    if not words:
        return None, []
    tokens = list(words)
    compact = re.fullmatch(r"(\d{1,5}[дdhч])(\d{1,4}[чhмm])", tokens[0].lower())
    if compact:
        tokens[:1] = compact.groups()
    total, previous = 0, 1441
    while tokens:
        first = tokens[0].lower()
        match = re.fullmatch(r"(\d{1,6}(?:[.,]\d{1,2})?)([a-zа-я]*)", first)
        if not match:
            if re.match(r"^[+-]?\d", first):
                raise ValueError
            break
        unit = match[2]
        if not unit and len(tokens)>1 and tokens[1].lower() in UNITS:
            unit = tokens[1].lower()
        if total and not unit:
            break
        scale = UNITS.get(unit or "м")
        if not scale or scale >= previous or float(match[1].replace(",", ".")) <= 0:
            raise ValueError
        minutes, used = parse_duration(tokens)
        if not minutes or total + minutes > MAX_MINUTES:
            raise ValueError
        total += minutes
        previous = scale
        tokens = tokens[used:]
    return total or None, tokens
