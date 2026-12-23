"""Only ignore expired acknowledgements. Never repeat the original operation."""
from telegram.error import BadRequest


async def acknowledge(q, *args, **kwargs):
    try:
        return await q.answer(*args, **kwargs)
    except BadRequest as exc:
        if not any(part in str(exc).lower() for part in
                   ("query is too old", "query id is invalid", "query_id_invalid")):
            raise
        return False
