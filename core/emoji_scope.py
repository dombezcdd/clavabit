"""Per-coroutine style for outgoing bot replies."""
from contextvars import ContextVar
from functools import wraps

section = ContextVar("emoji_section", default="")


def themed(name):
    def decorate(fn):
        @wraps(fn)
        async def handler(*args, **kwargs):
            token = section.set(name)
            try:
                return await fn(*args, **kwargs)
            finally:
                section.reset(token)
        return handler
    return decorate
