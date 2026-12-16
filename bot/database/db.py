from __future__ import annotations

import aiosqlite

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    telegram_id INTEGER NOT NULL UNIQUE,
    username TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT '🏷️',
    color_hex TEXT NOT NULL DEFAULT '#3B82F6',
    kind TEXT NOT NULL DEFAULT 'work' CHECK (kind IN ('work', 'routine', 'rest')),
    is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1))
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    title TEXT NOT NULL,
    scheduled_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT,
    predicted_minutes INTEGER NOT NULL DEFAULT 60,
    actual_minutes INTEGER,
    is_completed INTEGER NOT NULL DEFAULT 0 CHECK (is_completed IN (0, 1)),
    is_important INTEGER NOT NULL DEFAULT 0 CHECK (is_important IN (0, 1)),
    reminder_sent INTEGER NOT NULL DEFAULT 0 CHECK (reminder_sent IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS task_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL UNIQUE REFERENCES tasks(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ai_recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    workload_ratio REAL NOT NULL,
    summary_text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

DEFAULT_CATEGORIES = [
    ("Работа", "🔵", "#3B82F6", "work"),
    ("Учёба", "🟣", "#A855F7", "work"),
    ("Спорт", "🟢", "#22C55E", "rest"),
    ("Быт и готовка", "🟠", "#F97316", "routine"),
    ("Отдых", "🟡", "#EAB308", "rest"),
]


async def get_connection(db_path: str) -> aiosqlite.Connection:
    conn = await aiosqlite.connect(db_path)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON;")
    return conn


async def init_db(db_path: str) -> None:
    conn = await get_connection(db_path)
    try:
        await conn.executescript(SCHEMA_SQL)
        # Безопасная миграция для уже существующих баз SQLite
        cur_cols = await conn.execute("PRAGMA table_info(tasks)")
        existing_cols = {r["name"] for r in await cur_cols.fetchall()}
        if "is_important" not in existing_cols:
            await conn.execute("ALTER TABLE tasks ADD COLUMN is_important INTEGER NOT NULL DEFAULT 0")
        if "reminder_sent" not in existing_cols:
            await conn.execute("ALTER TABLE tasks ADD COLUMN reminder_sent INTEGER NOT NULL DEFAULT 0")
        # Исправление старых ошибочных записей (23 ч 56 мин) от прошлого бага с переходом через полночь
        await conn.execute("UPDATE tasks SET actual_minutes = 0 WHERE actual_minutes > 720")

        cur = await conn.execute("SELECT COUNT(*) AS cnt FROM categories WHERE is_default = 1")
        row = await cur.fetchone()
        if row["cnt"] == 0:
            await conn.executemany(
                "INSERT INTO categories (user_id, name, icon, color_hex, kind, is_default) VALUES (NULL, ?, ?, ?, ?, 1)",
                DEFAULT_CATEGORIES,
            )
        await conn.commit()
    finally:
        await conn.close()
