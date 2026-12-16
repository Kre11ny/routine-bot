from __future__ import annotations

import calendar
from datetime import date, timedelta
from pathlib import Path
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    FSInputFile,
)

from bot.config import Config
from bot.database.repositories import UserRepository, CategoryRepository, TaskRepository
from bot.services.task_service import (
    MONTHS_FULL_RU,
    WEEKDAYS_SHORT,
    normalize_time,
    calc_duration_minutes,
    format_minutes,
    get_calendar_week_info,
    get_month_grid,
    shift_month,
)
from bot.services.ai_service import predict_duration_minutes
from bot.services.stats_service import render_daily_card

router = Router()


class CreateTaskFSM(StatesGroup):
    choosing_date = State()
    choosing_category = State()
    entering_title = State()
    entering_start_time = State()
    choosing_priority = State()
    entering_note = State()


class CompleteTaskFSM(StatesGroup):
    entering_end_time = State()


def _build_day_keyboard(
    iso_date: str,
    tasks: list[dict],
    categories: list[dict],
    active_cat_id: int | None = None,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    for t in tasks:
        status = "✅" if t["is_completed"] else "⬜"
        imp = "❗ " if t.get("is_important") else ""
        icon = t["category_icon"]
        if t["is_completed"]:
            fact = format_minutes(t["actual_minutes"])
            pred = format_minutes(t["predicted_minutes"])
            label = f"{status} {imp}{icon} {t['title']} | {t['start_time']}–{t['end_time']} ({fact} | ИИ: {pred})"
        else:
            pred = format_minutes(t["predicted_minutes"])
            label = f"{status} {imp}{icon} {t['title']} | {t['start_time']} (ИИ: ~{pred})"

        rows.append([
            InlineKeyboardButton(text=label[:60], callback_data=f"task:toggle:{t['id']}:{iso_date}"),
            InlineKeyboardButton(text="📝", callback_data=f"note:open:{t['id']}:{iso_date}"),
        ])

    filter_row = [
        InlineKeyboardButton(
            text=("• Все •" if active_cat_id is None else "Все"),
            callback_data=f"day:view:{iso_date}:all",
        )
    ]
    for c in categories[:4]:
        mark = f"• {c['icon']} •" if active_cat_id == c["id"] else f"{c['icon']} {c['name'][:8]}"
        filter_row.append(InlineKeyboardButton(text=mark, callback_data=f"day:view:{iso_date}:{c['id']}"))
    rows.append(filter_row)

    rows.append([
        InlineKeyboardButton(text="➕ Добавить задачу", callback_data=f"task:add:{iso_date}"),
        InlineKeyboardButton(text="📅 Неделя", callback_data=f"week:view:{iso_date}"),
        InlineKeyboardButton(text="🗓️ Месяц", callback_data=f"month:view:{iso_date[:7]}"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _build_week_markup(user_id: int, ref_date: date, db_path: str) -> tuple[str, InlineKeyboardMarkup]:
    info = get_calendar_week_info(ref_date)
    monday: date = info["monday"]
    sunday: date = info["sunday"]
    summary = await TaskRepository(db_path).get_dates_summary(user_id, monday.isoformat(), sunday.isoformat())

    buttons: list[list[InlineKeyboardButton]] = []
    for iso, lbl in info["days"]:
        stat = summary.get(iso)
        if stat:
            badge = "✅" if stat["completed"] == stat["total"] else f"🔹{stat['total']}"
            btn_text = f"{lbl}  [{badge}]"
        else:
            btn_text = lbl
        buttons.append([InlineKeyboardButton(text=btn_text, callback_data=f"day:view:{iso}:all")])

    prev_week = (monday - timedelta(days=7)).isoformat()
    next_week = (monday + timedelta(days=7)).isoformat()
    buttons.append([
        InlineKeyboardButton(text="⬅️ Пред. неделя", callback_data=f"week:view:{prev_week}"),
        InlineKeyboardButton(text="➡️ След. неделя", callback_data=f"week:view:{next_week}"),
    ])
    buttons.append([
        InlineKeyboardButton(text="🗓️ Открыть календарь месяца", callback_data=f"month:view:{monday.year}-{monday.month:02d}")
    ])

    header = f"📅 <b>{info['title']}</b>\n<i>Дни с задачами отмечены [🔹кол-во] или [✅]</i>"
    return header, InlineKeyboardMarkup(inline_keyboard=buttons)


async def _build_month_markup(
    user_id: int,
    year: int,
    month: int,
    db_path: str,
    mode: str = "view",
) -> tuple[str, InlineKeyboardMarkup]:
    """mode='view' — переход в просмотр дня; mode='pick' — выбор даты при создании задачи."""
    last_day = calendar.monthrange(year, month)[1]
    d_from = f"{year:04d}-{month:02d}-01"
    d_to = f"{year:04d}-{month:02d}-{last_day:02d}"
    summary = await TaskRepository(db_path).get_dates_summary(user_id, d_from, d_to)
    today = date.today()

    rows: list[list[InlineKeyboardButton]] = []
    # Заголовок дней недели
    rows.append([InlineKeyboardButton(text=wd, callback_data="noop") for wd in WEEKDAYS_SHORT])

    for week in get_month_grid(year, month):
        row_btns: list[InlineKeyboardButton] = []
        for day_num in week:
            if day_num == 0:
                row_btns.append(InlineKeyboardButton(text=" ", callback_data="noop"))
                continue
            iso = f"{year:04d}-{month:02d}-{day_num:02d}"
            stat = summary.get(iso)
            is_today = (year == today.year and month == today.month and day_num == today.day)

            if stat:
                mark = "✅" if stat["completed"] == stat["total"] else "🔹"
                lbl = f"{mark}{day_num}"
            elif is_today:
                lbl = f"🔸{day_num}"
            else:
                lbl = str(day_num)

            cb = f"day:view:{iso}:all" if mode == "view" else f"newtask:date:{iso}"
            row_btns.append(InlineKeyboardButton(text=lbl, callback_data=cb))
        rows.append(row_btns)

    py, pm = shift_month(year, month, -1)
    ny, nm = shift_month(year, month, 1)
    prefix = "month:view" if mode == "view" else "newtask:month"
    rows.append([
        InlineKeyboardButton(text="⬅️ Пред.", callback_data=f"{prefix}:{py:04d}-{pm:02d}"),
        InlineKeyboardButton(text=f"{MONTHS_FULL_RU[month]} {year}", callback_data="noop"),
        InlineKeyboardButton(text="➡️ След.", callback_data=f"{prefix}:{ny:04d}-{nm:02d}"),
    ])

    header = (
        f"🗓️ <b>Календарь: {MONTHS_FULL_RU[month]} {year}</b>\n"
        "<i>🔹 — есть запланированные задачи | ✅ — все выполнены | 🔸 — сегодня</i>"
    )
    return header, InlineKeyboardMarkup(inline_keyboard=rows)


async def send_day_view(target_msg: Message, user_id: int, iso_date: str, db_path: str, cat_id: int | None = None) -> None:
    task_repo = TaskRepository(db_path)
    cat_repo = CategoryRepository(db_path)

    tasks = await task_repo.list_by_date(user_id, iso_date, category_id=cat_id)
    categories = await cat_repo.list_for_user(user_id)

    card_path = Path("temp_cards") / f"day_{user_id}_{iso_date}.png"
    render_daily_card(iso_date, tasks, card_path)

    kb = _build_day_keyboard(iso_date, tasks, categories, active_cat_id=cat_id)
    caption = "Нажми на задачу, чтобы отметить выполнение, или на 📝 для просмотра заметки."
    await target_msg.answer_photo(photo=FSInputFile(card_path), caption=caption, reply_markup=kb)


@router.callback_query(F.data == "noop")
async def cb_noop(call: CallbackQuery) -> None:
    await call.answer()


@router.message(F.text == "📋 Задачи на сегодня")
async def show_today(message: Message, config: Config) -> None:
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    await send_day_view(message, user["id"], date.today().isoformat(), config.db_path)


@router.message(F.text == "📅 Календарь недели")
async def show_week_calendar(message: Message, config: Config) -> None:
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    header, kb = await _build_week_markup(user["id"], date.today(), config.db_path)
    await message.answer(header, reply_markup=kb, parse_mode="HTML")


@router.message(F.text == "🗓️ Календарь месяца")
async def show_month_calendar(message: Message, config: Config) -> None:
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    today = date.today()
    header, kb = await _build_month_markup(user["id"], today.year, today.month, config.db_path, mode="view")
    await message.answer(header, reply_markup=kb, parse_mode="HTML")


@router.callback_query(F.data.startswith("week:view:"))
async def cb_week_view(call: CallbackQuery, config: Config) -> None:
    iso = call.data.split(":")[2]
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    header, kb = await _build_week_markup(user["id"], date.fromisoformat(iso), config.db_path)
    await call.message.answer(header, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("month:view:"))
async def cb_month_view(call: CallbackQuery, config: Config) -> None:
    ym = call.data.split(":")[2]
    year, month = map(int, ym.split("-"))
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    header, kb = await _build_month_markup(user["id"], year, month, config.db_path, mode="view")
    await call.message.answer(header, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("day:view:"))
async def cb_day_view(call: CallbackQuery, config: Config) -> None:
    _, _, iso_date, cat_raw = call.data.split(":")
    cat_id = None if cat_raw == "all" else int(cat_raw)
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    await send_day_view(call.message, user["id"], iso_date, config.db_path, cat_id=cat_id)
    await call.answer()


@router.callback_query(F.data.startswith("task:toggle:"))
async def cb_toggle_task(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    _, _, task_id_str, iso_date = call.data.split(":")
    task_id = int(task_id_str)
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    task_repo = TaskRepository(config.db_path)
    task = await task_repo.get_by_id(task_id, user["id"])
    if not task:
        await call.answer("Задача не найдена", show_alert=True)
        return

    if task["is_completed"]:
        await task_repo.mark_uncompleted(task_id, user["id"])
        await call.answer("Отметка снята")
        await send_day_view(call.message, user["id"], iso_date, config.db_path)
    else:
        await state.set_state(CompleteTaskFSM.entering_end_time)
        await state.update_data(task_id=task_id, iso_date=iso_date, start_time=task["start_time"], title=task["title"])
        await call.message.answer(
            f"Отлично! Задача «<b>{task['title']}</b>» (начало в <code>{task['start_time']}</code>).\n"
            "Введи <b>время завершения</b> в формате <code>ЧЧ:ММ</code> (например, <code>20:00</code>):",
            parse_mode="HTML",
        )
        await call.answer()


@router.message(CompleteTaskFSM.entering_end_time)
async def fsm_finish_task_time(message: Message, state: FSMContext, config: Config) -> None:
    end_t = normalize_time(message.text or "")
    if not end_t:
        await message.answer("Некорректный формат. Введи время в виде <code>ЧЧ:ММ</code>, например <code>19:45</code>:", parse_mode="HTML")
        return

    data = await state.get_data()
    actual_min, early_min = calc_duration_minutes(data["start_time"], end_t)
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    task_repo = TaskRepository(config.db_path)
    await task_repo.mark_completed(data["task_id"], user["id"], end_t, actual_min)
    task = await task_repo.get_by_id(data["task_id"], user["id"])
    await state.clear()

    if early_min > 0:
        fact_line = f"⏱️ План: {task['start_time']} → завершено в {end_t} (<b>раньше на {format_minutes(early_min)}</b>)"
    else:
        fact_line = f"⏱️ {task['start_time']}–{end_t} • Факт: <b>{format_minutes(actual_min)}</b>"

    await message.answer(
        f"✅ Задача «<b>{task['title']}</b>» выполнена!\n"
        f"{fact_line} (прогноз ИИ: {format_minutes(task['predicted_minutes'])})",
        parse_mode="HTML",
    )
    await send_day_view(message, user["id"], data["iso_date"], config.db_path)


# --- Создание новой задачи (FSM) ---

@router.message(F.text == "➕ Новая задача")
async def start_create_task_msg(message: Message, state: FSMContext) -> None:
    await state.set_state(CreateTaskFSM.choosing_date)
    info = get_calendar_week_info(date.today())
    buttons = [[InlineKeyboardButton(text=lbl, callback_data=f"newtask:date:{iso}")] for iso, lbl in info["days"]]
    today = date.today()
    buttons.append([
        InlineKeyboardButton(
            text="🗓️ Выбрать дату в календаре месяца",
            callback_data=f"newtask:month:{today.year:04d}-{today.month:02d}",
        )
    ])
    await message.answer(
        f"На какой день запланировать задачу?\n<i>{info['title']}</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="HTML",
    )


@router.callback_query(CreateTaskFSM.choosing_date, F.data.startswith("newtask:month:"))
async def fsm_pick_month_grid(call: CallbackQuery, config: Config) -> None:
    ym = call.data.split(":")[2]
    year, month = map(int, ym.split("-"))
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    header, kb = await _build_month_markup(user["id"], year, month, config.db_path, mode="pick")
    await call.message.answer(header, reply_markup=kb, parse_mode="HTML")
    await call.answer()


@router.callback_query(F.data.startswith("task:add:"))
async def start_create_task_cb(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    iso_date = call.data.split(":")[2]
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    cats = await CategoryRepository(config.db_path).list_for_user(user["id"])
    await state.set_state(CreateTaskFSM.choosing_category)
    await state.update_data(scheduled_date=iso_date)
    buttons = [[InlineKeyboardButton(text=f"{c['icon']} {c['name']}", callback_data=f"newtask:cat:{c['id']}")] for c in cats]
    await call.message.answer("Выбери категорию задачи:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()


@router.callback_query(CreateTaskFSM.choosing_date, F.data.startswith("newtask:date:"))
async def fsm_pick_date(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    iso_date = call.data.split(":")[2]
    user = await UserRepository(config.db_path).get_or_create(call.from_user.id, call.from_user.username or "")
    cats = await CategoryRepository(config.db_path).list_for_user(user["id"])
    await state.update_data(scheduled_date=iso_date)
    await state.set_state(CreateTaskFSM.choosing_category)
    buttons = [[InlineKeyboardButton(text=f"{c['icon']} {c['name']}", callback_data=f"newtask:cat:{c['id']}")] for c in cats]
    await call.message.answer("Выбери категорию задачи:", reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await call.answer()


@router.callback_query(CreateTaskFSM.choosing_category, F.data.startswith("newtask:cat:"))
async def fsm_pick_category(call: CallbackQuery, state: FSMContext) -> None:
    cat_id = int(call.data.split(":")[2])
    await state.update_data(category_id=cat_id)
    await state.set_state(CreateTaskFSM.entering_title)
    await call.message.answer("Введи <b>название задачи</b> (например, <i>Сходить в зал</i>):", parse_mode="HTML")
    await call.answer()


@router.message(CreateTaskFSM.entering_title)
async def fsm_enter_title(message: Message, state: FSMContext) -> None:
    title = (message.text or "").strip()
    if len(title) < 2:
        await message.answer("Название слишком короткое. Попробуй ещё раз:")
        return
    await state.update_data(title=title)
    await state.set_state(CreateTaskFSM.entering_start_time)
    await message.answer("Введи <b>время начала</b> в формате <code>ЧЧ:ММ</code> (например, <code>18:00</code>):", parse_mode="HTML")


@router.message(CreateTaskFSM.entering_start_time)
async def fsm_enter_start_time(message: Message, state: FSMContext) -> None:
    start_t = normalize_time(message.text or "")
    if not start_t:
        await message.answer("Неверный формат времени. Введи в виде <code>ЧЧ:ММ</code>, например <code>09:30</code>:", parse_mode="HTML")
        return
    await state.update_data(start_time=start_t)
    await state.set_state(CreateTaskFSM.choosing_priority)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Обычная задача", callback_data="newtask:prio:0")],
        [InlineKeyboardButton(text="❗ Особо важная (с напоминанием)", callback_data="newtask:prio:1")],
    ])
    await message.answer(
        "Выбери <b>ранг важности</b> задачи (для особо важных бот пришлёт напоминание за 30 мин до начала):",
        reply_markup=kb,
        parse_mode="HTML",
    )


@router.callback_query(CreateTaskFSM.choosing_priority, F.data.startswith("newtask:prio:"))
async def fsm_pick_priority(call: CallbackQuery, state: FSMContext) -> None:
    is_imp = int(call.data.split(":")[2])
    await state.update_data(is_important=is_imp)
    await state.set_state(CreateTaskFSM.entering_note)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⏭️ Пропустить заметку", callback_data="newtask:skip_note")]]
    )
    await call.message.answer(
        "Добавь подробную <b>заметку</b> к задаче (рецепт, план действий, детали) или нажми «Пропустить»:",
        reply_markup=kb,
        parse_mode="HTML",
    )
    await call.answer()


async def _finalize_task_creation(
    message: Message,
    telegram_id: int,
    username: str,
    state: FSMContext,
    config: Config,
    note_text: str | None,
) -> None:
    data = await state.get_data()
    user = await UserRepository(config.db_path).get_or_create(telegram_id, username)
    cat = await CategoryRepository(config.db_path).get_by_id(data["category_id"])
    task_repo = TaskRepository(config.db_path)

    history = await task_repo.list_completed_history(user["id"])
    predicted = predict_duration_minutes(data["title"], cat["id"], cat["kind"], history)

    await task_repo.create(
        user_id=user["id"],
        category_id=cat["id"],
        title=data["title"],
        scheduled_date=data["scheduled_date"],
        start_time=data["start_time"],
        predicted_minutes=predicted,
        note_content=note_text,
        is_important=data.get("is_important", 0),
    )
    await state.clear()
    await message.answer(
        f"✅ Задача «<b>{data['title']}</b>» добавлена на <code>{data['scheduled_date']}</code> в <code>{data['start_time']}</code>" + (" (❗ <b>особо важная</b> — напомню за 30 мин)" if data.get("is_important") else "") + ".\n"
        f"🧠 Прогноз ИИ: <b>{format_minutes(predicted)}</b>",
        parse_mode="HTML",
    )
    await send_day_view(message, user["id"], data["scheduled_date"], config.db_path)


@router.callback_query(CreateTaskFSM.entering_note, F.data == "newtask:skip_note")
async def fsm_skip_note(call: CallbackQuery, state: FSMContext, config: Config) -> None:
    await _finalize_task_creation(call.message, call.from_user.id, call.from_user.username or "", state, config, None)
    await call.answer()


@router.message(CreateTaskFSM.entering_note)
async def fsm_enter_note(message: Message, state: FSMContext, config: Config) -> None:
    await _finalize_task_creation(message, message.from_user.id, message.from_user.username or "", state, config, message.text)
