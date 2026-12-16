from __future__ import annotations

from typing import Any

COLOR_PALETTE: list[tuple[str, str]] = [
    ("🔴", "#EF4444"),
    ("🟠", "#F97316"),
    ("🟡", "#EAB308"),
    ("🟢", "#22C55E"),
    ("🔵", "#3B82F6"),
    ("🟣", "#A855F7"),
    ("🟤", "#A16207"),
    ("⚪", "#94A3B8"),
]

KIND_LABELS = {
    "work": "💼 Работа / Учёба",
    "routine": "🏠 Быт / Рутина",
    "rest": "🌿 Отдых / Хобби",
}


def pick_next_color(existing_categories: list[dict[str, Any]]) -> tuple[str, str]:
    """Подбирает свободный цвет из палитры для новой категории."""
    used = {c.get("color_hex") for c in existing_categories}
    for emoji, hex_code in COLOR_PALETTE:
        if hex_code not in used:
            return emoji, hex_code
    idx = len(existing_categories) % len(COLOR_PALETTE)
    return COLOR_PALETTE[idx]


def color_for_emoji(emoji: str) -> str | None:
    for e, hex_code in COLOR_PALETTE:
        if e == emoji:
            return hex_code
    return None
