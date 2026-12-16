from __future__ import annotations

from typing import Any
from bot.database.db import get_connection


class UserRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def get_or_create(self, telegram_id: int, username: str, is_admin_id: bool = False) -> dict[str, Any]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))
            row = await cur.fetchone()
            if row:
                updates = []
                params = []
                if is_admin_id and row["role"] != "admin":
                    updates.append("role = 'admin'")
                if username and row["username"] != username:
                    updates.append("username = ?")
                    params.append(username)
                if updates:
                    params.append(row["id"])
                    await conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", tuple(params))
                    await conn.commit()
                    cur = await conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],))
                    row = await cur.fetchone()
                return dict(row)

            role = "admin" if is_admin_id else "user"
            cur = await conn.execute(
                "INSERT INTO users (telegram_id, username, role) VALUES (?, ?, ?)",
                (telegram_id, username or f"user_{telegram_id}", role),
            )
            await conn.commit()
            cur = await conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,))
            return dict(await cur.fetchone())
        finally:
            await conn.close()

    async def list_all(self) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute("SELECT * FROM users ORDER BY id ASC")
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()

    async def set_role(self, user_id: int, role: str) -> bool:
        if role not in ("user", "admin"):
            raise ValueError("Недопустимая роль")
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
            await conn.commit()
            return cur.rowcount > 0
        finally:
            await conn.close()


class CategoryRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def list_for_user(self, user_id: int) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                SELECT * FROM categories
                WHERE is_default = 1 OR user_id = ?
                ORDER BY is_default DESC, id ASC
                """,
                (user_id,),
            )
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()

    async def get_by_id(self, category_id: int) -> dict[str, Any] | None:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,))
            row = await cur.fetchone()
            return dict(row) if row else None
        finally:
            await conn.close()

    async def create(self, user_id: int | None, name: str, icon: str, color_hex: str, kind: str, is_default: int = 0) -> int:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                INSERT INTO categories (user_id, name, icon, color_hex, kind, is_default)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, name, icon, color_hex, kind, is_default),
            )
            await conn.commit()
            return cur.lastrowid
        finally:
            await conn.close()

    async def delete_custom(self, category_id: int, user_id: int) -> bool:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                "DELETE FROM categories WHERE id = ? AND user_id = ? AND is_default = 0",
                (category_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0
        finally:
            await conn.close()


class TaskRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def create(
        self,
        user_id: int,
        category_id: int,
        title: str,
        scheduled_date: str,
        start_time: str,
        predicted_minutes: int,
        note_content: str | None = None,
        is_important: int = 0,
    ) -> int:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                INSERT INTO tasks (user_id, category_id, title, scheduled_date, start_time, predicted_minutes, is_important)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, category_id, title, scheduled_date, start_time, predicted_minutes, is_important),
            )
            task_id = cur.lastrowid
            if note_content and note_content.strip():
                await conn.execute(
                    "INSERT INTO task_notes (task_id, content) VALUES (?, ?)",
                    (task_id, note_content.strip()),
                )
            await conn.commit()
            return task_id
        finally:
            await conn.close()

    async def list_by_date(self, user_id: int, scheduled_date: str, category_id: int | None = None) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            query = """
                SELECT t.*, c.name AS category_name, c.icon AS category_icon,
                       c.color_hex AS category_color, c.kind AS category_kind,
                       n.content AS note_content
                FROM tasks t
                JOIN categories c ON t.category_id = c.id
                LEFT JOIN task_notes n ON n.task_id = t.id
                WHERE t.user_id = ? AND t.scheduled_date = ?
            """
            params: list[Any] = [user_id, scheduled_date]
            if category_id is not None:
                query += " AND t.category_id = ?"
                params.append(category_id)
            query += " ORDER BY t.is_completed ASC, t.is_important DESC, t.start_time ASC, t.id ASC"
            cur = await conn.execute(query, tuple(params))
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()

    async def get_by_id(self, task_id: int, user_id: int) -> dict[str, Any] | None:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                SELECT t.*, c.name AS category_name, c.icon AS category_icon,
                       c.color_hex AS category_color, c.kind AS category_kind,
                       n.content AS note_content
                FROM tasks t
                JOIN categories c ON t.category_id = c.id
                LEFT JOIN task_notes n ON n.task_id = t.id
                WHERE t.id = ? AND t.user_id = ?
                """,
                (task_id, user_id),
            )
            row = await cur.fetchone()
            return dict(row) if row else None
        finally:
            await conn.close()

    async def mark_completed(self, task_id: int, user_id: int, end_time: str, actual_minutes: int) -> bool:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                UPDATE tasks
                SET is_completed = 1, end_time = ?, actual_minutes = ?
                WHERE id = ? AND user_id = ?
                """,
                (end_time, actual_minutes, task_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0
        finally:
            await conn.close()

    async def mark_uncompleted(self, task_id: int, user_id: int) -> bool:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                UPDATE tasks
                SET is_completed = 0, end_time = NULL, actual_minutes = NULL
                WHERE id = ? AND user_id = ?
                """,
                (task_id, user_id),
            )
            await conn.commit()
            return cur.rowcount > 0
        finally:
            await conn.close()

    async def delete(self, task_id: int, user_id: int) -> bool:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute("DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id))
            await conn.commit()
            return cur.rowcount > 0
        finally:
            await conn.close()

    async def upsert_note(self, task_id: int, user_id: int, content: str) -> bool:
        task = await self.get_by_id(task_id, user_id)
        if not task:
            return False
        conn = await get_connection(self.db_path)
        try:
            await conn.execute(
                """
                INSERT INTO task_notes (task_id, content, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(task_id) DO UPDATE SET
                    content = excluded.content,
                    updated_at = datetime('now')
                """,
                (task_id, content.strip()),
            )
            await conn.commit()
            return True
        finally:
            await conn.close()

    async def list_for_period(self, user_id: int, date_from: str, date_to: str) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                SELECT t.*, c.name AS category_name, c.icon AS category_icon,
                       c.color_hex AS category_color, c.kind AS category_kind
                FROM tasks t
                JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = ? AND t.scheduled_date BETWEEN ? AND ?
                ORDER BY t.scheduled_date ASC, t.start_time ASC
                """,
                (user_id, date_from, date_to),
            )
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()

    async def list_completed_history(self, user_id: int) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                SELECT t.title, t.category_id, t.actual_minutes, c.kind
                FROM tasks t
                JOIN categories c ON t.category_id = c.id
                WHERE t.user_id = ? AND t.is_completed = 1 AND t.actual_minutes IS NOT NULL
                """,
                (user_id,),
            )
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()



    async def get_dates_summary(self, user_id: int, date_from: str, date_to: str) -> dict[str, dict[str, int]]:
        """Возвращает словарь {iso_date: {'total': N, 'completed': M}} для подсветки календаря."""
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                SELECT scheduled_date,
                       COUNT(*) AS total,
                       SUM(CASE WHEN is_completed = 1 THEN 1 ELSE 0 END) AS completed
                FROM tasks
                WHERE user_id = ? AND scheduled_date BETWEEN ? AND ?
                GROUP BY scheduled_date
                """,
                (user_id, date_from, date_to),
            )
            rows = await cur.fetchall()
            return {
                r["scheduled_date"]: {"total": int(r["total"]), "completed": int(r["completed"] or 0)}
                for r in rows
            }
        finally:
            await conn.close()



    async def toggle_important(self, task_id: int, user_id: int) -> bool | None:
        task = await self.get_by_id(task_id, user_id)
        if not task:
            return None
        new_val = 0 if task.get("is_important") else 1
        conn = await get_connection(self.db_path)
        try:
            await conn.execute(
                "UPDATE tasks SET is_important = ?, reminder_sent = CASE WHEN ? = 1 THEN 0 ELSE reminder_sent END WHERE id = ? AND user_id = ?",
                (new_val, new_val, task_id, user_id),
            )
            await conn.commit()
            return bool(new_val)
        finally:
            await conn.close()

    async def list_pending_important_for_date(self, iso_date: str) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                SELECT t.id, t.title, t.scheduled_date, t.start_time, t.user_id,
                       u.telegram_id, c.name AS category_name, c.icon AS category_icon
                FROM tasks t
                JOIN users u ON t.user_id = u.id
                JOIN categories c ON t.category_id = c.id
                WHERE t.scheduled_date = ?
                  AND t.is_completed = 0
                  AND t.is_important = 1
                  AND t.reminder_sent = 0
                """,
                (iso_date,),
            )
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()

    async def mark_reminder_sent(self, task_id: int) -> None:
        conn = await get_connection(self.db_path)
        try:
            await conn.execute("UPDATE tasks SET reminder_sent = 1 WHERE id = ?", (task_id,))
            await conn.commit()
        finally:
            await conn.close()


class AIRecommendationRepository:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def save(self, user_id: int, period_start: str, period_end: str, workload_ratio: float, summary_text: str) -> int:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                """
                INSERT INTO ai_recommendations (user_id, period_start, period_end, workload_ratio, summary_text)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, period_start, period_end, workload_ratio, summary_text),
            )
            await conn.commit()
            return cur.lastrowid
        finally:
            await conn.close()

    async def list_recent(self, user_id: int, limit: int = 5) -> list[dict[str, Any]]:
        conn = await get_connection(self.db_path)
        try:
            cur = await conn.execute(
                "SELECT * FROM ai_recommendations WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            )
            return [dict(r) for r in await cur.fetchall()]
        finally:
            await conn.close()
