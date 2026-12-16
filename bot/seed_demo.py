from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bot.config import load_config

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


def _insert_demo_tasks_for_user(conn: sqlite3.Connection, user_id: int, guitar_cat_id: int) -> None:
    today = date.today()
    demo_tasks = [
        (user_id, 2, "Подготовка к лабораторной по ИС", (today - timedelta(days=10)).isoformat(), "10:00", "12:15", 120, 135, 1),
        (user_id, 3, "Сходить в зал", (today - timedelta(days=9)).isoformat(), "18:00", "19:50", 105, 110, 1),
        (user_id, 1, "Разработка модуля БД", (today - timedelta(days=8)).isoformat(), "14:00", "17:30", 180, 210, 1),
        (user_id, 4, "Приготовить ужин (паста)", (today - timedelta(days=7)).isoformat(), "19:30", "20:20", 45, 50, 1),
        (user_id, 2, "Проектирование ER-диаграммы", (today - timedelta(days=6)).isoformat(), "11:00", "13:00", 110, 120, 1),
        (user_id, 1, "Настройка API-клиента", (today - timedelta(days=5)).isoformat(), "15:00", "18:20", 180, 200, 1),
        (user_id, 3, "Сходить в зал", (today - timedelta(days=4)).isoformat(), "18:00", "20:00", 110, 120, 1),
        (user_id, 2, "Оформление документации Markdown", (today - timedelta(days=3)).isoformat(), "10:30", "13:30", 150, 180, 1),
        (user_id, 5, "Прогулка в парке", (today - timedelta(days=2)).isoformat(), "19:00", "20:00", 60, 60, 1),
        (user_id, 1, "Написание автотестов", (today - timedelta(days=1)).isoformat(), "16:00", "18:30", 140, 150, 1),
        (user_id, 4, "Уборка комнаты", (today - timedelta(days=1)).isoformat(), "19:00", None, 45, None, 0),
        (user_id, 3, "Сходить в зал", today.isoformat(), "18:00", "20:00", 110, 120, 1),
        (user_id, 4, "Приготовить ужин", today.isoformat(), "20:30", None, 50, None, 0),
        (user_id, 2, "Повторить лекции по МиСПИСиТ", today.isoformat(), "21:30", None, 90, None, 0),
        (user_id, guitar_cat_id, "Практика игры на гитаре", (today + timedelta(days=1)).isoformat(), "19:00", None, 45, None, 0),
    ]

    for row in demo_tasks:
        cur = conn.execute(
            """
            INSERT INTO tasks (user_id, category_id, title, scheduled_date, start_time, end_time, predicted_minutes, actual_minutes, is_completed)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            row,
        )
        tid = cur.lastrowid
        if row[2] == "Приготовить ужин":
            conn.execute(
                "INSERT INTO task_notes (task_id, content) VALUES (?, ?)",
                (tid, "Ингредиенты: куриное филе, сливки 20%, чеснок, паста.\n1. Отварить пасту 8 мин.\n2. Обжарить филе с чесноком, залить сливками."),
            )
        elif row[2] == "Повторить лекции по МиСПИСиТ":
            conn.execute(
                "INSERT INTO task_notes (task_id, content) VALUES (?, ?)",
                (tid, "Повторить стандарты IDEF0 (ICOM), балансировку DFD и шлюзы BPMN 2.0."),
            )


def seed(db_path: str, admin_ids: tuple[int, ...] = ()) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_SQL)

    conn.executescript("""
        DELETE FROM ai_recommendations;
        DELETE FROM task_notes;
        DELETE FROM tasks;
        DELETE FROM categories;
        DELETE FROM users;
    """)

    conn.execute("INSERT INTO users (id, telegram_id, username, role) VALUES (1, 100000001, 'demo_student', 'user')")
    conn.execute("INSERT INTO users (id, telegram_id, username, role) VALUES (2, 100000002, 'demo_admin', 'admin')")

    categories = [
        (1, None, "Работа", "🔵", "#3B82F6", "work", 1),
        (2, None, "Учёба", "🟣", "#A855F7", "work", 1),
        (3, None, "Спорт", "🟢", "#22C55E", "rest", 1),
        (4, None, "Быт и готовка", "🟠", "#F97316", "routine", 1),
        (5, None, "Отдых", "🟡", "#EAB308", "rest", 1),
        (6, 1, "Гитара", "🎸", "#EC4899", "rest", 0),
    ]
    conn.executemany(
        "INSERT INTO categories (id, user_id, name, icon, color_hex, kind, is_default) VALUES (?, ?, ?, ?, ?, ?, ?)",
        categories,
    )

    _insert_demo_tasks_for_user(conn, 1, 6)

    # Также наполняем демо-задачами аккаунт администратора из .env (чтобы сразу видеть их в боте)
    for tg_id in admin_ids:
        cur = conn.execute(
            "INSERT INTO users (telegram_id, username, role) VALUES (?, ?, 'admin')",
            (tg_id, f"admin_{tg_id}"),
        )
        uid = cur.lastrowid
        c_cur = conn.execute(
            "INSERT INTO categories (user_id, name, icon, color_hex, kind, is_default) VALUES (?, 'Гитара', '🎸', '#EC4899', 'rest', 0)",
            (uid,),
        )
        _insert_demo_tasks_for_user(conn, uid, c_cur.lastrowid)

    today = date.today()
    conn.execute(
        """
        INSERT INTO ai_recommendations (user_id, period_start, period_end, workload_ratio, summary_text)
        VALUES (1, ?, ?, 0.72, ?)
        """,
        (
            (today - timedelta(days=7)).isoformat(),
            today.isoformat(),
            "Высокая доля рабочих и учебных задач (72% времени). Рекомендуется запланировать 1–2 часа активного отдыха или хобби в ближайшие 2 дня.",
        ),
    )

    conn.commit()
    conn.close()
    print(f"Демо-данные успешно загружены в {db_path}")


if __name__ == "__main__":
    cfg = load_config()
    seed(cfg.db_path, cfg.admin_ids)
