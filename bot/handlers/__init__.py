from __future__ import annotations

from aiogram import Router

from bot.handlers import common, tasks, notes, categories, analytics, admin


def setup_routers() -> Router:
    root = Router()
    root.include_router(common.router)
    root.include_router(tasks.router)
    root.include_router(notes.router)
    root.include_router(categories.router)
    root.include_router(analytics.router)
    root.include_router(admin.router)
    return root
