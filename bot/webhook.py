"""Optional HTTP endpoint for Platega callbacks.

Platega requires a public HTTPS URL, so run this behind a reverse proxy
(nginx/caddy) that terminates TLS. Polling in ShopService.run_jobs works
without it; the callback just makes confirmation instant.
"""
from __future__ import annotations

import logging
import re

from aiohttp import web

from bot.services.shop import ShopService

log = logging.getLogger(__name__)
UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")


def build_app(svc: ShopService, path: str) -> web.Application:
    async def callback(request: web.Request) -> web.Response:
        if not svc.platega or not svc.platega.check_callback_auth(
            request.headers.get("X-MerchantId"), request.headers.get("X-Secret")
        ):
            log.warning("Rejected Platega callback from %s: bad credentials", request.remote)
            return web.Response(status=401)
        try:
            body = await request.json()
        except Exception:
            return web.Response(status=400)
        tx = str(body.get("id", ""))
        if not UUID_RE.match(tx):
            return web.Response(status=400)
        # The body is only a hint: the service re-reads the status via the API.
        await svc.on_platega_callback(tx)
        return web.Response(text="ok")

    app = web.Application(client_max_size=64 * 1024)
    app.router.add_post(path, callback)
    return app
