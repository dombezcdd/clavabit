"""Вымышленная биржа чата. Один расчёт на компанию за интервал."""
import math

# Близкие отрасли реагируют на общий цикл, но у каждой компании своя динамика.
_GROUPS = (
    ("SVD", "SPL", "SLM", "SYX"),
    ("SLB", "SOZ", "SBX"),
    ("STS", "SBN", "SLC"),
    ("SDG", "SPP", "SGM"),
)
SECTOR = {symbol: index for index, group in enumerate(_GROUPS) for symbol in group}


def _phase(symbol):
    # Stable across restarts. The order of letters matters.
    code = 0
    for ch in symbol:
        code = (code * 131 + ord(ch)) % 65521
    return code


def next_price(stock, close, step, activity, pressure, story_effect=0.):
    """The last confirmed quote is the anchor even if a LIVE board was open."""
    base, symbol, vol = stock["base"], stock["sym"], stock["vol"]
    code = _phase(symbol)
    sector = SECTOR.get(symbol, 0)
    common = math.sin(step * .263) + .42 * math.sin(step * .081)
    industry = math.sin(step * (.33 + sector * .046) + sector * 1.91)
    company = math.sin(step * (.44 + (code % 19) * .013) + code * 2.4)
    short = math.sin(step * (1.43 + (code % 23) * .037) + code * .77)
    slow = math.sin(step * (.076 + (code % 11) * .006) + code * .53)
    cycle = .17 * common + .32 * industry + .64 * company + .34 * short + .44 * slow
    # Activity changes amplitude, never the sign. Market pressure is signed.
    intensity = 1 + .18 * max(-1, min(1, activity)) * min(1, stock["sens"])
    movement = cycle * (.0031 + .068 * vol) * intensity
    demand = .0032 * max(-1, min(1, pressure))
    correction = -.045 * math.log(close / base)
    delta = movement + demand + correction + story_effect
    large = vol >= .10
    cap = .018 if large else .009
    lo, hi = (.2, 5.) if large else (.4, 3.)
    # Do not snap a legacy or manually adjusted quote back in one step.
    low = min(close, base * lo)
    high = max(close, base * hi)
    price = max(low, min(high, close * (1 + delta)))
    cents = round(close * 100)
    limit = math.floor(cents * cap + 1e-9)
    target = round(price * 100)
    return max(cents-limit, min(cents+limit, target)) / 100
