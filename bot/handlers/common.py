from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton

from bot.config import Config
from bot.database.repositories import UserRepository

router = Router()


def main_menu_kb(is_admin: bool = False) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton(text="📋 Задачи на сегодня"), KeyboardButton(text="📅 Календарь недели")],
        [KeyboardButton(text="🗓️ Календарь месяца"), KeyboardButton(text="➕ Новая задача")],
        [KeyboardButton(text="🏷️ Категории"), KeyboardButton(text="📊 Статистика месяца")],
        [KeyboardButton(text="🧠 ИИ-анализ")],
    ]
    if is_admin:
        rows[-1].append(KeyboardButton(text="⚙️ Админ-панель"))
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


@router.message(CommandStart())
async def cmd_start(message: Message, config: Config) -> None:
    users = UserRepository(config.db_path)
    is_admin_id = message.from_user.id in config.admin_ids
    user = await users.get_or_create(
        telegram_id=message.from_user.id,
        username=message.from_user.username or message.from_user.full_name,
        is_admin_id=is_admin_id,
    )
    role_label = "Администратор" if user["role"] == "admin" else "Пользователь"
    await message.answer(
        f"Привет, <b>{message.from_user.first_name}</b>! Это <b>Routine</b> — твой планировщик задач, заметок и аналитики.\n\n"
        f"Твоя роль: <code>{role_label}</code>\n"
        "Выбери действие в меню ниже:",
        reply_markup=main_menu_kb(user["role"] == "admin"),
        parse_mode="HTML",
    )
