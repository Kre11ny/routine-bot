from __future__ import annotations

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup, InlineKeyboardButton

from bot.config import Config
from bot.database.repositories import UserRepository, TaskRepository

router = Router()


class EditNoteFSM(StatesGroup):
    entering_text = State()


@router.callback_query(F.data.startswith("note:open:"))
async def cb_open_note(call: CallbackQuery, config: Config) -> None:
    _, _, task_id_str, iso_date = call.data.split(":")
    task_id = int(task_id_str)
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    task = await TaskRepository(config.db_path).get_by_id(task_id, user["id"])
    if not task:
        await call.answer("Задача не найдена", show_alert=True)
        return

    is_imp = bool(task.get("is_important"))
    imp_badge = "❗ <b>Особо важная</b> (с напоминанием)" if is_imp else "Обычная"
    imp_btn_text = "Убрать особую важность" if is_imp else "❗ Сделать особо важной"

    note_body = task["note_content"] or "<i>Заметка пока пуста.</i>"
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=imp_btn_text, callback_data=f"task:imp:{task_id}:{iso_date}")],
        [InlineKeyboardButton(text="✏️ Изменить / добавить заметку", callback_data=f"note:edit:{task_id}:{iso_date}")],
        [InlineKeyboardButton(text="🗑️ Удалить задачу", callback_data=f"task:del:{task_id}:{iso_date}")],
    ])
    await call.message.answer(
        f"📝 <b>Заметка к задаче «{task['title']}»</b> ({task['category_icon']} {task['category_name']})\n"
        f"Приоритет: {imp_badge}\n\n{note_body}",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("task:imp:"))
async def cb_toggle_important(call: CallbackQuery, config: Config) -> None:
    _, _, task_id_str, iso_date = call.data.split(":")
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    new_state = await TaskRepository(config.db_path).toggle_important(int(task_id_str), user["id"])
    if new_state is None:
        await call.answer("Задача не найдена", show_alert=True)
        return
    if new_state:
        await call.answer("❗ Отмечено как особо важная (включено напоминание)", show_alert=True)
        await call.message.answer("🔔 Задача помечена как <b>особо важная</b>. Бот напомнит о ней за 30 минут до начала.", parse_mode="HTML")
    else:
        await call.answer("Особая важность снята")
        await call.message.answer("Приоритет задачи изменён на обычный.", parse_mode="HTML")


@router.callback_query(F.data.startswith("note:edit:"))
async def cb_edit_note(call: CallbackQuery, state: FSMContext) -> None:
    _, _, task_id_str, iso_date = call.data.split(":")
    await state.set_state(EditNoteFSM.entering_text)
    await state.update_data(task_id=int(task_id_str), iso_date=iso_date)
    await call.message.answer("Введи новый текст заметки к задаче:")
    await call.answer()


@router.message(EditNoteFSM.entering_text)
async def fsm_save_note(message: Message, state: FSMContext, config: Config) -> None:
    data = await state.get_data()
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    ok = await TaskRepository(config.db_path).upsert_note(data["task_id"], user["id"], message.text or "")
    await state.clear()
    if ok:
        await message.answer("✅ Заметка сохранена!")
    else:
        await message.answer("Не удалось сохранить заметку.")


@router.callback_query(F.data.startswith("task:del:"))
async def cb_delete_task(call: CallbackQuery, config: Config) -> None:
    _, _, task_id_str, iso_date = call.data.split(":")
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    ok = await TaskRepository(config.db_path).delete(int(task_id_str), user["id"])
    await call.answer("Задача удалена" if ok else "Ошибка удаления")
    if ok:
        await call.message.answer(f"🗑️ Задача удалена из списка на <code>{iso_date}</code>.", parse_mode="HTML")
