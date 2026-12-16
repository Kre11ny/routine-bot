# Описание программных интерфейсов (Bot Protocol & Service API)

Вместо классического HTTP REST API взаимодействие с пользователем в «Routine» строится через **асинхронный протокол команд и callback-запросов Telegram Bot API (`aiogram 3`)**, а бизнес-логика инкапсулирована в внутреннем сервисном API.

## 1. Команды и обработчики меню (Handlers)

| Команда / Кнопка | Роль | Модуль | Назначение и результат |
| :--- | :--- | :--- | :--- |
| `/start` | `user`, `admin` | `handlers/common.py` | Регистрация/аутентификация по `telegram_id`, вывод главного меню |
| `📋 Задачи на сегодня` | `user`, `admin` | `handlers/tasks.py` | Генерация PNG-карточки дня и интерактивного чек-листа |
| `📅 Календарь недели` | `user`, `admin` | `handlers/tasks.py` | Выбор дня недели (7 дней вперёд) для просмотра списка задач |
| `➕ Новая задача` | `user`, `admin` | `handlers/tasks.py` | Запуск FSM-сценария создания задачи (дата → категория → название → время → заметка) |
| `🏷️ Категории` | `user`, `admin` | `handlers/categories.py` | Просмотр категорий и создание новой с выбором цвета/эмодзи и `kind` |
| `📊 Статистика месяца` | `user`, `admin` | `handlers/analytics.py` | Расчёт KPI за текущий месяц и отправка PNG-инфографики |
| `🧠 ИИ-анализ` | `user`, `admin` | `handlers/analytics.py` | Анализ баланса за 7 дней, вывод советов и сохранение в `ai_recommendations` |
| `/admin`, `⚙️ Админ-панель` | `admin` | `handlers/admin.py` | Системная статистика, список пользователей, добавление базовых категорий |

## 2. Callback-протокол интерактивных кнопок

| Формат `callback_data` | Описание действия |
| :--- | :--- |
| `day:view:<iso_date>:<cat_id\|all>` | Показ карточки и чек-листа за дату с фильтром по категории |
| `day:calendar` | Открытие клавиатуры выбора дня недели |
| `task:toggle:<task_id>:<iso_date>` | Снятие отметки или запуск FSM ввода времени завершения |
| `task:add:<iso_date>` | Запуск создания задачи на конкретную дату |
| `task:del:<task_id>:<iso_date>` | Удаление задачи (с проверкой `user_id` владельца) |
| `note:open:<task_id>:<iso_date>` | Открытие подробной заметки к задаче |
| `note:edit:<task_id>:<iso_date>` | Запуск FSM редактирования заметки |
| `cat:new`, `cat:icon:<val>`, `cat:kind:<kind>` | Пошаговое создание пользовательской категории |
| `adm:add_cat`, `adm:users` | Административные действия (защищены проверкой `role == 'admin'`) |

## 3. Внутренний сервисный API (`bot/services/`)

- `predict_duration_minutes(title, category_id, category_kind, completed_history) -> int` — локальный ML-прогноз длительности (TF-IDF + косинусное сходство).
- `generate_ai_recommendation(tasks, gemini_api_key) -> tuple[float, str]` — расчёт индекса нагрузки и генерация рекомендаций (Gemini API с автоматическим fallback на локальные правила).
- `render_daily_card(iso_date, tasks, out_path) -> Path` — рендеринг графической карточки дня.
- `render_monthly_chart(month_label, tasks, out_path) -> Path` — рендеринг кольцевой и столбчатой диаграммы за месяц.
