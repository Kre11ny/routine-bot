from __future__ import annotations

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from bot.config import Config
from bot.database.repositories import UserRepository, CategoryRepository
from bot.services.category_service import COLOR_PALETTE, KIND_LABELS, pick_next_color, color_for_emoji

router = Router()


class CreateCategoryFSM(StatesGroup):
    entering_name = State()
    choosing_icon = State()
    choosing_kind = State()


@router.message(F.text == "🏷️ Категории")
async def show_categories(message: Message, config: Config) -> None:
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    cats = await CategoryRepository(config.db_path).list_for_user(user["id"])

    lines = ["<b>Твои категории задач:</b>\n"]
    for c in cats:
        tag = "базовая" if c["is_default"] else "своя"
        lines.append(f"{c['icon']} <b>{c['name']}</b> — {KIND_LABELS.get(c['kind'], c['kind'])} <i>({tag})</i>")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Создать свою категорию", callback_data="cat:new")]
    ])
    await message.answer("\n".join(lines), reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data == "cat:new")
async def cb_new_category(call: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(CreateCategoryFSM.entering_name)
    await call.message.answer("Введи название новой категории (например, <i>Гитара</i> или <i>Авто</i>):", parse_mode="HTML")
    await call.answer()


@router.message(CreateCategoryFSM.entering_name)
async def fsm_cat_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("Название слишком короткое. Введи ещё раз:")
        return
    await state.update_data(name=name)
    await state.set_state(CreateCategoryFSM.choosing_icon)

    palette_row1 = [InlineKeyboardButton(text=e, callback_data=f"cat:icon:{e}") for e, _ in COLOR_PALETTE[:4]]
    palette_row2 = [InlineKeyboardButton(text=e, callback_data=f"cat:icon:{e}") for e, _ in COLOR_PALETTE[4:]]
    auto_row = [InlineKeyboardButton(text="🎨 Подобрать цвет автоматически", callback_data="cat:icon:AUTO")]
    kb = InlineKeyboardMarkup(inline_keyboard=[palette_row1, palette_row2, auto_row])
    await message.answer(
        "Выбери цветную метку из палитры ниже <b>или отправь любой свой эмодзи</b> с клавиатуры (например, 🎸 или 🚗):",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.callback_query(CreateCategoryFSM.choosing_icon, F.data.startswith("cat:icon:"))
async def fsm_cat_icon_cb(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    val = call.data.split(":", 2)[2]
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    cats = await CategoryRepository(config.db_path).list_for_user(user["id"])

    if val == "AUTO":
        _, color_hex = pick_next_color(cats)
        icon = "🏷️"
    else:
        icon = val
        color_hex = color_for_emoji(icon) or pick_next_color(cats)[1]

    await state.update_data(icon=icon, color_hex=color_hex)
    await state.set_state(CreateCategoryFSM.choosing_kind)
    await _ask_category_kind(call.message)
    await call.answer()


@router.message(CreateCategoryFSM.choosing_icon)
async def fsm_cat_icon_msg(message: Message, state: FSMContext, config: Config) -> None:
    raw = (message.text or "").strip()
    icon = raw[:2] if raw else "🏷️"
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    cats = await CategoryRepository(config.db_path).list_for_user(user["id"])
    _, color_hex = pick_next_color(cats)

    await state.update_data(icon=icon, color_hex=color_hex)
    await state.set_state(CreateCategoryFSM.choosing_kind)
    await _ask_category_kind(message)


async def _ask_category_kind(message: Message) -> None:
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=KIND_LABELS["work"], callback_data="cat:kind:work")],
        [InlineKeyboardButton(text=KIND_LABELS["routine"], callback_data="cat:kind:routine")],
        [InlineKeyboardButton(text=KIND_LABELS["rest"], callback_data="cat:kind:rest")],
    ])
    await message.answer("К какому типу нагрузки относится категория (для аналитики баланса)?", reply_markup=kb)


@router.callback_query(CreateCategoryFSM.choosing_kind, F.data.startswith("cat:kind:"))
async def fsm_cat_kind(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    kind = call.data.split(":")[2]
    data = await state.get_data()
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    await CategoryRepository(config.db_path).create(
        user_id=user["id"],
        name=data["name"],
        icon=data["icon"],
        color_hex=data["color_hex"],
        kind=kind,
        is_default=0,
    )
    await state.clear()
    await call.message.answer(
        f"✅ Категория {data['icon']} <b>{data['name']}</b> создана ({KIND_LABELS.get(kind, kind)})!",
        parse_mode="HTML",
    )
    await call.answer()
