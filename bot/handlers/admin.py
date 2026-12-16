from __future__ import annotations

from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from bot.config import Config
from bot.database.db import get_connection
from bot.database.repositories import UserRepository, CategoryRepository

router = Router()


class AdminAddDefaultCatFSM(StatesGroup):
    entering_name = State()


async def _is_admin(telegram_id: int, username: str, config: Config) -> bool:
    user = await UserRepository(config.db_path).get_or_create(
        telegram_id, username, is_admin_id=(telegram_id in config.admin_ids)
    )
    return user["role"] == "admin"


@router.message(Command("admin"))
@router.message(F.text == "⚙️ Админ-панель")
async def show_admin_panel(message: Message, config: Config) -> None:
    if not await _is_admin(message.from_user.id, message.from_user.username or "", config):
        await message.answer("⛔ Доступ запрещён. Раздел доступен только пользователям с ролью <code>admin</code>.", parse_mode="HTML")
        return

    conn = await get_connection(config.db_path)
    try:
        u_cnt = (await (await conn.execute("SELECT COUNT(*) AS c FROM users")).fetchone())["c"]
        t_cnt = (await (await conn.execute("SELECT COUNT(*) AS c FROM tasks")).fetchone())["c"]
        done_cnt = (await (await conn.execute("SELECT COUNT(*) AS c FROM tasks WHERE is_completed = 1")).fetchone())["c"]
        cat_cnt = (await (await conn.execute("SELECT COUNT(*) AS c FROM categories WHERE is_default = 1")).fetchone())["c"]
    finally:
        await conn.close()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Добавить базовую категорию", callback_data="adm:add_cat")],
        [InlineKeyboardButton(text="👥 Список пользователей", callback_data="adm:users")],
    ])
    await message.answer(
        f"⚙️ <b>Панель администратора</b>\n\n"
        f"• Пользователей в системе: <b>{u_cnt}</b>\n"
        f"• Всего задач в БД: <b>{t_cnt}</b> (выполнено: {done_cnt})\n"
        f"• Базовых категорий (справочник): <b>{cat_cnt}</b>",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.callback_query(F.data == "adm:users")
async def cb_admin_users(call: CallbackQuery, config: Config) -> None:
    if not await _is_admin(call.from_user.id, call.from_user.username or "", config):
        await call.answer("Нет доступа", show_alert=True)
        return
    users = await UserRepository(config.db_path).list_all()
    lines = ["<b>Пользователи системы:</b>"]
    for u in users:
        lines.append(f"• ID {u['id']} | @{u['username']} | роль: <code>{u['role']}</code>")
    await call.message.answer("\n".join(lines), parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data == "adm:add_cat")
async def cb_admin_add_cat(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    if not await _is_admin(call.from_user.id, call.from_user.username or "", config):
        await call.answer("Нет доступа", show_alert=True)
        return
    await state.set_state(AdminAddDefaultCatFSM.entering_name)
    await call.message.answer("Введи название новой <b>базовой категории</b> (будет доступна всем пользователям):", parse_mode="HTML")
    await call.answer()


@router.message(AdminAddDefaultCatFSM.entering_name)
async def fsm_admin_save_cat(message: Message, state: FSMContext, config: Config) -> None:
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("Слишком короткое название:")
        return
    await CategoryRepository(config.db_path).create(
        user_id=None, name=name, icon="🏷️", color_hex="#06B6D4", kind="work", is_default=1
    )
    await state.clear()
    await message.answer(f"✅ Базовая категория 🏷️ <b>{name}</b> добавлена в общий справочник.", parse_mode="HTML")
