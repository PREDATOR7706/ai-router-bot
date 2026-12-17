import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiohttp import web

from app.config import settings
from app.core.router import CentralRouter
from app.storage.db import Storage
from app.bot import handlers
from app.bot.middleware import WhitelistMiddleware


async def health_server():
    app = web.Application()

    async def ok(request):
        return web.Response(text="ok")

    app.router.add_get("/", ok)
    app.router.add_get("/health", ok)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", "7860"))  # Render выдаёт свой порт через PORT
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    return runner


async def main():
    settings.validate()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    storage = Storage()
    await storage.init()
    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher()
    dp.message.middleware(WhitelistMiddleware())
    handlers.storage = storage
    handlers.core = CentralRouter(storage)
    dp.include_router(handlers.router)
    await bot.delete_webhook(drop_pending_updates=True)
    runner = await health_server()
    print(">>> Бот запущен. Health-порт:", os.environ.get("PORT", "7860"))
    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await storage.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Остановлено.")