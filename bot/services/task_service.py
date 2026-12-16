from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta
from typing import Any

TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

WEEKDAYS_RU = [
    "Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"
]
WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
MONTHS_RU = [
    "", "янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"
]
MONTHS_FULL_RU = [
    "", "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"
]
MONTHS_GENITIVE_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря"
]


def normalize_time(raw: str) -> str | None:
    """Проверяет формат времени HH:MM и приводит к виду 08:05."""
    m = TIME_RE.match(raw.strip())
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    return f"{hh:02d}:{mm:02d}"


def calc_duration_minutes(start_time: str, end_time: str) -> tuple[int, int]:
    """
    Возвращает (actual_minutes, early_minutes).
    - Если end_time >= start_time: (diff, 0)
    - Если переход через полночь (начало >= 18:00, конец <= 06:00): (diff + 1440, 0)
    - Если задача выполнена раньше запланированного времени начала: (0, abs(diff))
    """
    t1 = datetime.strptime(start_time, "%H:%M")
    t2 = datetime.strptime(end_time, "%H:%M")
    diff = int((t2 - t1).total_seconds() // 60)
    if diff >= 0:
        return diff, 0
    if t1.hour >= 18 and t2.hour <= 6:
        return diff + 24 * 60, 0
    return 0, abs(diff)


def format_minutes(minutes: int | None) -> str:
    if minutes is None:
        return "—"
    h, m = divmod(minutes, 60)
    if h > 0 and m > 0:
        return f"{h} ч {m} мин"
    if h > 0:
        return f"{h} ч"
    return f"{m} мин"


def format_date_ru(iso_date: str) -> str:
    d = date.fromisoformat(iso_date)
    wd = WEEKDAYS_RU[d.weekday()]
    return f"{wd}, {d.day} {MONTHS_RU[d.month]}"


def get_calendar_week_info(ref_date: date | None = None) -> dict[str, Any]:
    """
    Возвращает строго календарную неделю (Пн–Вс) для опорной даты.
    Принадлежность пограничной недели к месяцу определяется по правилу большинства дней (>= 4 из 7),
    что всегда совпадает с месяцем четверга этой недели.
    """
    base = ref_date or date.today()
    monday = base - timedelta(days=base.weekday())
    sunday = monday + timedelta(days=6)
    thursday = monday + timedelta(days=3)

    owner_month = thursday.month
    owner_year = thursday.year
    week_num = (thursday.day - 1) // 7 + 1

    span_note = ""
    if monday.month != sunday.month:
        other_month = sunday.month if owner_month == monday.month else monday.month
        span_note = f" (переходная, захватывает {MONTHS_RU[other_month]})"

    title = (
        f"Неделя {week_num} {MONTHS_GENITIVE_RU[owner_month]} {owner_year} "
        f"({monday.day:02d}.{monday.month:02d}–{sunday.day:02d}.{sunday.month:02d}){span_note}"
    )

    today = date.today()
    days: list[tuple[str, str]] = []
    for i in range(7):
        d = monday + timedelta(days=i)
        wd = WEEKDAYS_SHORT[d.weekday()]
        if d == today:
            lbl = f"Сегодня ({wd}, {d.day:02d}.{d.month:02d})"
        elif d == today + timedelta(days=1):
            lbl = f"Завтра ({wd}, {d.day:02d}.{d.month:02d})"
        else:
            lbl = f"{wd}, {d.day:02d}.{d.month:02d}"
        days.append((d.isoformat(), lbl))

    return {
        "monday": monday,
        "sunday": sunday,
        "title": title,
        "days": days,
    }


def get_month_grid(year: int, month: int) -> list[list[int]]:
    """Возвращает матрицу недель месяца (Пн–Вс, 0 — пустая ячейка)."""
    cal = calendar.Calendar(firstweekday=0)
    return cal.monthdayscalendar(year, month)


def shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1
