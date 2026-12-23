"""Deal questions without replacement, committing a draw only after successful delivery."""
import asyncio
import json
import random


_locks = {}


def draw(items, saved=None):
    """Return one value and a small serializable cursor. No text or user IDs are stored."""
    n = len(items)
    if not n:
        raise ValueError("Нет вопросов в наборе.")
    if not isinstance(saved, dict):
        saved = {}
    deck = saved.get("order")
    pos = saved.get("next")
    previous_size = len(deck) if isinstance(deck, list) else 0
    if not (0 < previous_size <= n and all(type(i) is int for i in deck)
            and sorted(deck) == list(range(previous_size))
            and type(pos) is int and 0 <= pos <= previous_size):
        deck, pos = list(range(n)), 0
        random.shuffle(deck)
    elif previous_size < n:
        # Appended prompts join the unseen ones without resetting the current cycle.
        remaining = deck[pos:] + list(range(previous_size, n))
        random.shuffle(remaining)
        deck = deck[:pos] + remaining
    if pos == n:
        # Keep the end of one round apart from the beginning of the next one.
        gap = min(max(1, n // 3), 10) if n > 1 else 0
        previous = deck[-gap:] if gap else []
        other = deck[:-gap] if gap else deck[:]
        random.shuffle(other)
        head, rest = other[:gap], other[gap:] + previous
        random.shuffle(rest)
        deck, pos = head + rest, 0
    return items[deck[pos]], {"order": deck, "next": pos+1}


async def deliver(kind, chat, items, send, *, day=None, legacy_key=None):
    from database.state import state_get, state_set
    key = f"chat_prompts:v1:{kind}:{chat}"
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        raw = state_get(key)
        try:
            progress = json.loads(raw) if raw else {}
        except (ValueError,TypeError):
            progress = {}
        if day is not None:
            if isinstance(progress,dict) and progress.get("day") == day:
                return False
            if legacy_key and state_get(legacy_key) == day:
                return False
        value, next_state = draw(items, progress)
        await send(value)
        if day is not None:
            next_state["day"] = day
        state_set(key, json.dumps(next_state,separators=(",",":")))
        return True
