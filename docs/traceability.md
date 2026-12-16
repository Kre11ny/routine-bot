# Матрица трассируемости

Таблица связывает элементы проектных моделей (IDEF0, DFD, BPMN, ER) с конкретными модулями реализации в коде.

| Тип артефакта | Элемент модели | Где описан | Где реализован в коде / примечание |
| :--- | :--- | :--- | :--- |
| IDEF0 | `A1` Аутентификация и категории | `docs/idef0.md` | `handlers/common.py`, `handlers/categories.py`, `services/category_service.py` |
| IDEF0 | `A2` Планирование, заметки и время | `docs/idef0.md` | `handlers/tasks.py`, `handlers/notes.py`, `services/task_service.py` |
| IDEF0 | `A3` Статистика и графики | `docs/idef0.md` | `handlers/analytics.py`, `services/stats_service.py` |
| IDEF0 | `A4` ИИ-прогноз и анализ баланса | `docs/idef0.md` | `services/ai_service.py` |
| ER-модель | Сущность `User` | `docs/data-model.md` | Таблица `users` (`bot/database/db.py`), `UserRepository` |
| ER-модель | Сущность `Category` | `docs/data-model.md` | Таблица `categories` (`bot/database/db.py`), `CategoryRepository` |
| ER-модель | Сущность `Task` | `docs/data-model.md` | Таблица `tasks` (`bot/database/db.py`), `TaskRepository` |
| ER-модель | Сущность `TaskNote` | `docs/data-model.md` | Таблица `task_notes` (`bot/database/db.py`), `TaskRepository.upsert_note` |
| ER-модель | Сущность `AIRecommendation` | `docs/data-model.md` | Таблица `ai_recommendations` (`bot/database/db.py`), `AIRecommendationRepository` |
| DFD | Процесс `1.0` и хранилище `D1` | `docs/dfd.md` | `UserRepository`, `CategoryRepository` |
| DFD | Процесс `2.0` и хранилище `D2` | `docs/dfd.md` | `TaskRepository`, `task_service.py` |
| DFD | Процесс `3.0` (PNG-дашборды) | `docs/dfd.md` | `stats_service.py` (`render_daily_card`, `render_monthly_chart`) |
| DFD | Процесс `4.0` и хранилище `D3` | `docs/dfd.md` | `ai_service.py`, `AIRecommendationRepository` |
| BPMN | Валидация формата `ЧЧ:ММ` и шлюз | `docs/bpmn.md` | `task_service.normalize_time`, `handlers/tasks.py` |
| BPMN | Расчёт ML-прогноза и сохранение | `docs/bpmn.md` | `ai_service.predict_duration_minutes`, `TaskRepository.create` |
| BPMN | Фиксация факта и оценка перегрузки | `docs/bpmn.md` | `handlers/tasks.py` (`CompleteTaskFSM`), `ai_service.generate_ai_recommendation` |
| Перспектива | Telegram Mini App (веб-пикер времени) | `docs/project-description.md` | *Перспективное развитие системы* |
| Перспектива | Синхронизация с Google Calendar | `docs/project-description.md` | *Перспективное развитие системы* |
