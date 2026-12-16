from __future__ import annotations

import math
import re
from typing import Any
import httpx

DEFAULT_MINUTES_BY_KIND = {
    "work": 90,
    "routine": 45,
    "rest": 60,
}


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[а-яёa-z0-9]+", text.lower())


def predict_duration_minutes(
    title: str,
    category_id: int,
    category_kind: str,
    completed_history: list[dict[str, Any]],
) -> int:
    """
    Локальная ML-оценка длительности задачи:
    1) Вычисляет TF-IDF косинусное сходство названия с выполненными задачами.
    2) Если найдены похожие задачи (similarity >= 0.25), возвращает взвешенное среднее.
    3) Иначе берёт среднее по категории, либо базовое время для типа категории.
    """
    # Фильтруем выбросы и нулевые значения (например, досрочно закрытые задачи или сбои ввода)
    completed_history = [
        item for item in completed_history
        if item.get("actual_minutes") is not None and 5 <= int(item["actual_minutes"]) <= 480
    ]
    if not completed_history:
        return DEFAULT_MINUTES_BY_KIND.get(category_kind, 60)

    target_tokens = _tokenize(title)
    if target_tokens:
        # Построение словаря и IDF по истории
        docs = [_tokenize(item["title"]) for item in completed_history]
        all_docs = docs + [target_tokens]
        vocab = sorted({tok for doc in all_docs for tok in doc})
        n_docs = len(all_docs)
        idf = {}
        for term in vocab:
            df = sum(1 for doc in all_docs if term in doc)
            idf[term] = math.log((1 + n_docs) / (1 + df)) + 1.0

        def vec(tokens: list[str]) -> dict[str, float]:
            counts: dict[str, int] = {}
            for t in tokens:
                counts[t] = counts.get(t, 0) + 1
            length = max(len(tokens), 1)
            return {t: (c / length) * idf[t] for t, c in counts.items()}

        v_target = vec(target_tokens)
        norm_t = math.sqrt(sum(v * v for v in v_target.values()))

        scored: list[tuple[float, int]] = []
        for item, doc_tokens in zip(completed_history, docs):
            v_doc = vec(doc_tokens)
            norm_d = math.sqrt(sum(v * v for v in v_doc.values()))
            if norm_t == 0 or norm_d == 0:
                sim = 0.0
            else:
                dot = sum(v_target.get(k, 0.0) * v_doc.get(k, 0.0) for k in v_target)
                sim = dot / (norm_t * norm_d)
            if item["category_id"] == category_id:
                sim += 0.15  # Бонус за совпадение категории
            if sim >= 0.25:
                scored.append((sim, int(item["actual_minutes"])))

        if scored:
            scored.sort(key=lambda x: x[0], reverse=True)
            top = scored[:3]
            total_w = sum(w for w, _ in top)
            est = sum(w * mins for w, mins in top) / total_w
            return max(10, int(round(est / 5.0) * 5))

    # Fallback по категории
    cat_times = [int(x["actual_minutes"]) for x in completed_history if x["category_id"] == category_id]
    if cat_times:
        avg = sum(cat_times) / len(cat_times)
        return max(10, int(round(avg / 5.0) * 5))

    return DEFAULT_MINUTES_BY_KIND.get(category_kind, 60)


def compute_balance_metrics(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    completed = [t for t in tasks if t["is_completed"] and t.get("actual_minutes")]
    total_tasks = len(tasks)
    completed_count = len([t for t in tasks if t["is_completed"]])
    completion_rate = round((completed_count / total_tasks) * 100) if total_tasks else 0

    minutes_by_kind = {"work": 0, "routine": 0, "rest": 0}
    for t in completed:
        k = t.get("category_kind", "work")
        minutes_by_kind[k] = minutes_by_kind.get(k, 0) + int(t["actual_minutes"])

    total_min = sum(minutes_by_kind.values())
    workload_ratio = round(minutes_by_kind["work"] / total_min, 2) if total_min else 0.0
    return {
        "total_tasks": total_tasks,
        "completed_count": completed_count,
        "completion_rate": completion_rate,
        "work_hours": round(minutes_by_kind["work"] / 60.0, 1),
        "routine_hours": round(minutes_by_kind["routine"] / 60.0, 1),
        "rest_hours": round(minutes_by_kind["rest"] / 60.0, 1),
        "workload_ratio": workload_ratio,
        "total_hours": round(total_min / 60.0, 1),
    }


def _rule_based_advice(
    metrics: dict[str, Any],
    period_label: str = "",
    days_passed: int | None = None,
    days_total: int | None = None,
) -> str:
    if metrics["total_tasks"] == 0:
        return "За текущий месяц пока нет задач. Добавьте первые дела, чтобы ИИ-модуль смог построить оценку графика."

    ratio = metrics["workload_ratio"]
    work_h = metrics["work_hours"]
    rest_h = metrics["rest_hours"]
    rate = metrics["completion_rate"]

    if days_passed is not None and days_total is not None and days_passed < days_total:
        days_left = days_total - days_passed
        intro = (
            f"Промежуточный срез за {period_label} (прошло {days_passed} из {days_total} дн., "
            f"до конца месяца ещё {days_left} дн. — оценка обновится по мере выполнения новых задач):\n\n"
        )
    elif period_label:
        intro = f"Итоговая оценка за {period_label}:\n\n"
    else:
        intro = ""

    if ratio >= 0.70 or (work_h >= 12 and rest_h <= 2):
        return (
            intro
            + f"Нагрузка высокая: на работу и учёбу пришлось {work_h} ч ({int(ratio * 100)}% времени), "
            f"а на отдых — всего {rest_h} ч.\n\n"
            "Рекомендации для перезагрузки:\n"
            "• Выделите 1–1.5 часа на прогулку в парке без телефона;\n"
            "• Поиграйте в компьютерные игры или посмотрите фильм вечером;\n"
            "• Запланируйте хотя бы один свободный вечер на оставшейся части месяца."
        )
    if rate < 50:
        return (
            intro
            + f"Выполнено {rate}% запланированных дел. Вероятно, вы ставите слишком плотный график.\n\n"
            "Что можно улучшить:\n"
            "• Оставляйте буфер 20–30 минут между задачами;\n"
            "• Дробите крупные дела на шаги по 45–60 минут с заметками внутри карточки."
        )
    return (
        intro
        + f"Отличный баланс! Выполнено {rate}% задач: нагрузка {work_h} ч, отдых {rest_h} ч.\n\n"
        "График распределён равномерно. Продолжайте фиксировать время завершения, чтобы прогноз длительности становился точнее."
    )


async def generate_ai_recommendation(
    tasks: list[dict[str, Any]],
    gemini_api_key: str | None = None,
    period_label: str = "",
    days_passed: int | None = None,
    days_total: int | None = None,
) -> tuple[float, str]:
    """
    Возвращает (workload_ratio, текст рекомендации).
    При наличии GEMINI_API_KEY обращается к Gemini API, иначе использует локальный движок.
    """
    metrics = compute_balance_metrics(tasks)
    fallback = _rule_based_advice(metrics, period_label=period_label, days_passed=days_passed, days_total=days_total)

    if not gemini_api_key or metrics["total_tasks"] == 0:
        return metrics["workload_ratio"], fallback

    prompt = (
        "Ты — персональный ИИ-помощник по тайм-менеджменту. Отвечай кратко, дружелюбно и по делу на русском языке (3–5 предложений).\n"
        f"Статистика пользователя за {period_label or 'месяц'} (прошло {days_passed} из {days_total} дн.): всего задач {metrics['total_tasks']}, выполнено {metrics['completed_count']} ({metrics['completion_rate']}%). "
        f"Время на работу/учёбу: {metrics['work_hours']} ч, быт: {metrics['routine_hours']} ч, отдых/спорт: {metrics['rest_hours']} ч.\n"
        "Дай оценку баланса нагрузки и 2–3 конкретных совета (если нагрузка высокая — предложи конкретные способы развеяться: прогулка, игры, хобби)."
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_api_key}"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                if text:
                    return metrics["workload_ratio"], text
    except Exception:
        pass

    return metrics["workload_ratio"], fallback
