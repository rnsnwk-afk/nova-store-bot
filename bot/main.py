from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, ErrorEvent
from aiohttp import web

from bot.config import load_config
from bot.db import Database
from bot.handlers import admin, shop
from bot.handlers.common import TrackUser
from bot.services.platega import Platega
from bot.services.shop import ShopService
from bot.ui import PremiumFallbackMiddleware
from bot.webhook import build_app


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config()
    db = Database(cfg.db_path)
    bot = Bot(cfg.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware(PremiumFallbackMiddleware())
    platega = Platega(cfg.platega_base, cfg.platega_merchant_id, cfg.platega_secret) if cfg.platega_enabled else None
    jobs: asyncio.Task | None = None
    runner: web.AppRunner | None = None
    try:
        await db.connect()
        me = await bot.get_me()
        svc = ShopService(bot, db, cfg, platega)

        dp = Dispatcher(storage=MemoryStorage())
        dp["db"], dp["svc"], dp["cfg"] = db, svc, cfg
        dp.message.outer_middleware(TrackUser())
        dp.callback_query.outer_middleware(TrackUser())
        dp.include_routers(admin.router, shop.router)

        @dp.errors()
        async def on_error(event: ErrorEvent) -> bool:
            logging.exception("Unhandled error on update %s", event.update.update_id, exc_info=event.exception)
            call = event.update.callback_query
            if call:
                with contextlib.suppress(Exception):
                    await call.answer("Что-то пошло не так, попробуй ещё раз", show_alert=True)
            return True

        await bot.set_my_commands([
            BotCommand(command="start", description="Магазин"),
            BotCommand(command="paysupport", description="Поддержка по оплате"),
            BotCommand(command="terms", description="Условия покупки"),
        ])

        if cfg.demo_payments:
            logging.warning("DEMO_PAYMENTS=1: the 'simulate payment' button is ON. Never use this in production!")
        logging.info("SBP: %s", "Platega" if platega else ("demo" if cfg.demo_payments else "off"))
        if platega and cfg.webhook_host:
            runner = web.AppRunner(build_app(svc, cfg.webhook_path))
            await runner.setup()
            await web.TCPSite(runner, cfg.webhook_host, cfg.webhook_port).start()
            logging.info("Platega callbacks on http://%s:%s%s", cfg.webhook_host, cfg.webhook_port, cfg.webhook_path)

        jobs = asyncio.create_task(svc.run_jobs())
        logging.info("Bot @%s started", me.username)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if jobs:
            jobs.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await jobs
        if runner:
            await runner.cleanup()
        if platega:
            await platega.close()
        await db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
