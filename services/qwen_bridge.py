"""Входящая очередь на стороне бота. ПК только забирает задания и отдаёт текст."""
import asyncio
import json
import logging
import os
import secrets
import time

PUBLIC = "63409777a338b8d95c9ba57d3b7a8f6726a9007b3d2007a6dfb609c32fa02129"
PATH = "/v1/slavchan"
log = logging.getLogger("bot")
_pending = {}
_seen = {}
_last = None
_signal = asyncio.Event()


def online():
    return _last is not None and time.monotonic()-_last < 40


async def generate(messages):
    if not online() or len(_pending)>=4:
        return None,"offline" if not online() else "busy"
    token = secrets.token_hex(16)
    future = asyncio.get_running_loop().create_future()
    _pending[token] = [messages,future,False]
    _signal.set()
    try:
        return await asyncio.wait_for(future,120)
    except asyncio.TimeoutError:
        return None,"timeout"
    finally:
        _pending.pop(token,None)


def make_app():
    from aiohttp import web
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBLIC))

    async def exchange(request):
        global _last
        raw = await request.read()
        try:
            sig = bytes.fromhex(request.headers.get("X-Slavchan",""))
            key.verify(sig,raw)
            data = json.loads(raw)
            stamp = int(data["time"])
            nonce = data["nonce"]
            if abs(time.time()-stamp)>60 or nonce in _seen:
                raise ValueError
        except (ValueError,TypeError,KeyError,InvalidSignature):
            raise web.HTTPForbidden()
        now = time.monotonic()
        for old in list(_seen):
            if now-_seen[old]>130:
                _seen.pop(old)
        _seen[nonce] = now
        _last = now
        if data.get("action")=="answer":
            job = _pending.get(data.get("id"))
            if job and job[2] and not job[1].done():
                value = data.get("text")
                job[1].set_result((value,None) if isinstance(value,str) and value.strip() else (None,"empty"))
            return web.json_response({"ok":True})
        if data.get("action")!="poll":
            raise web.HTTPBadRequest()
        for attempt in range(2):
            for token,job in _pending.items():
                if not job[2] and not job[1].done():
                    job[2] = True
                    return web.json_response({"id":token,"messages":job[0]},headers={"Cache-Control":"no-store"})
            if attempt==0:
                _signal.clear()
                try:
                    await asyncio.wait_for(_signal.wait(),12)
                except asyncio.TimeoutError:
                    pass
        return web.json_response({"ok":True})

    async def health(request):
        return web.json_response({"service":"slavchan","version":1})

    app = web.Application(client_max_size=16384)
    app.router.add_post(PATH,exchange)
    app.router.add_get(PATH+"/health",health)
    return app


async def start(app):
    runner = None
    try:
        from aiohttp import web
        port = int(os.getenv("PORT") or "8000")
        runner = web.AppRunner(make_app(),access_log=None,shutdown_timeout=2)
        await runner.setup()
        await web.TCPSite(runner,"0.0.0.0",port).start()
        app.bot_data["qwen_bridge"] = runner
        print(f"Славчан · ожидание ПК · порт {port}",flush=True)
    except Exception as exc:
        log.warning("Славчан · сервер не запущен · %s",type(exc).__name__)
        if runner:
            await runner.cleanup()


async def stop(app):
    runner = app.bot_data.pop("qwen_bridge",None)
    if runner:
        await runner.cleanup()
