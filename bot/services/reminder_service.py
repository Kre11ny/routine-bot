from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime
from aiogram import Bot

from bot.database.repositories import TaskRepository

REMIND_BEFORE_MINUTES = 30
POLL_INTERVAL_SECONDS = 60


async def check_and_send_reminders(bot: Bot, db_path: str) -> None:
    """Проверяет особо важные задачи на сегодня и отправляет уведомление за 30 мин до начала."""
    now = datetime.now()
    today_iso = date.today().isoformat()
    task_repo = TaskRepository(db_path)

    tasks = await task_repo.list_pending_important_for_date(today_iso)
    for t in tasks:
        try:
            start_dt = datetime.strptime(f"{t['scheduled_date']} {t['start_time']}", "%Y-%m-%d %H:%M")
        except ValueError:
            continue

        minutes_left = (start_dt - now).total_seconds() / 60.0
        # Напоминаем, если до начала осталось <= 30 минут (и задача не просрочена более чем на 2 часа)
        if -120 <= minutes_left <= REMIND_BEFORE_MINUTES:
            if minutes_left > 1:
                timing_text = f"начнётся через <b>{int(round(minutes_left))} мин</b> (в <code>{t['start_time']}</code>)"
            elif minutes_left >= -5:
                timing_text = f"начинается <b>прямо сейчас</b> (<code>{t['start_time']}</code>)"
            else:
                timing_text = f"была запланирована на <code>{t['start_time']}</code> и ещё не отмечена выполненной"

            text = (
                f"🔔 <b>Напоминание об особо важной задаче!</b>\n\n"
                f"❗ {t['category_icon']} <b>{t['title']}</b>\n"
                f"Категория: {t['category_name']}\n"
                f"Статус: {timing_text}."
            )
            try:
                await bot.send_message(chat_id=t["telegram_id"], text=text, parse_mode="HTML")
                await task_repo.mark_reminder_sent(t["id"])
            except Exception as exc:
                logging.warning("Не удалось отправить напоминание (task_id=%s): %s", t["id"], exc)


async def reminder_loop(bot: Bot, db_path: str) -> None:
    """Фоновый цикл проверки уведомлений об особо важных задачах."""
    logging.info("Фоновая система уведомлений запущена (интервал: %s сек)", POLL_INTERVAL_SECONDS)
    while True:
        try:
            await check_and_send_reminders(bot, db_path)
        except Exception as exc:
            logging.exception("Ошибка в цикле уведомлений: %s", exc)
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
