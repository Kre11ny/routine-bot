from __future__ import annotations

import calendar
from datetime import date
from pathlib import Path
from aiogram import Router, F
from aiogram.types import Message, FSInputFile

from bot.config import Config
from bot.database.repositories import UserRepository, TaskRepository, AIRecommendationRepository
from bot.services.stats_service import render_monthly_chart
from bot.services.ai_service import generate_ai_recommendation

router = Router()

MONTHS_FULL_RU = [
    "", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"
]
MONTHS_GENITIVE_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"
]


@router.message(F.text == "📊 Статистика месяца")
async def show_monthly_stats(message: Message, config: Config) -> None:
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    today = date.today()
    month_start = today.replace(day=1).isoformat()
    tasks = await TaskRepository(config.db_path).list_for_period(user["id"], month_start, today.isoformat())

    chart_path = Path("temp_cards") / f"month_{user['id']}_{today.year}_{today.month}.png"
    month_label = f"{MONTHS_FULL_RU[today.month]} {today.year}"
    render_monthly_chart(month_label, tasks, chart_path)

    total = len(tasks)
    done = sum(1 for t in tasks if t["is_completed"])
    await message.answer_photo(
        photo=FSInputFile(chart_path),
        caption=f"📊 <b>Статистика за {month_label}</b>\nВыполнено задач: <b>{done} из {total}</b>",
        parse_mode="HTML",
    )


@router.message(F.text == "🧠 ИИ-анализ")
async def show_ai_analysis(message: Message, config: Config) -> None:
    user = await UserRepository(config.db_path).get_or_create(message.from_user.id, message.from_user.username or "")
    today = date.today()
    month_start = today.replace(day=1).isoformat()
    days_total = calendar.monthrange(today.year, today.month)[1]
    tasks = await TaskRepository(config.db_path).list_for_period(user["id"], month_start, today.isoformat())

    month_label = f"{MONTHS_FULL_RU[today.month]} {today.year}"
    ratio, advice = await generate_ai_recommendation(
        tasks,
        config.gemini_api_key,
        period_label=month_label,
        days_passed=today.day,
        days_total=days_total,
    )
    await AIRecommendationRepository(config.db_path).save(
        user_id=user["id"],
        period_start=month_start,
        period_end=today.isoformat(),
        workload_ratio=ratio,
        summary_text=advice,
    )
    await message.answer(
        f"🧠 <b>ИИ-анализ за {month_label}</b> (на {today.day} {MONTHS_GENITIVE_RU[today.month]})\n\n{advice}",
        parse_mode="HTML",
    )
