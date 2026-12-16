from __future__ import annotations

import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import load_config
from bot.database.db import init_db
from bot.handlers import setup_routers
from bot.services.reminder_service import reminder_loop


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    config = load_config()
    if not config.bot_token:
        raise RuntimeError("BOT_TOKEN не задан в .env! Скопируйте .env.example в .env и укажите токен.")

    await init_db(config.db_path)

    bot = Bot(token=config.bot_token)
    dp = Dispatcher(storage=MemoryStorage())
    dp["config"] = config
    dp.include_router(setup_routers())

    reminder_task = asyncio.create_task(reminder_loop(bot, config.db_path))
    logging.info("Routine Bot запущен...")
    try:
        await dp.start_polling(bot)
    finally:
        reminder_task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
