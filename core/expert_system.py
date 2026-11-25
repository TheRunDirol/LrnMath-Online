"""Transparent weighted expert scoring and learning recommendation rules."""

from datetime import datetime, timezone


CRITERIA = [
    {"criterion_id": "achievement", "label": "Успеваемость", "weight": .35,
     "description": "Доля правильных ответов по выбранной теме."},
    {"criterion_id": "difficulty", "label": "Сложность заданий", "weight": .15,
     "description": "Соответствие выбранного учебного шага текущему уровню."},
    {"criterion_id": "time", "label": "Время выполнения", "weight": .20,
     "description": "Эффективность расходования времени на задания."},
    {"criterion_id": "progress", "label": "Прогресс обучения", "weight": .30,
     "description": "Влияние варианта на дальнейшее освоение темы."},
]

ALTERNATIVES = [
    {"alternative_id": "next_topic", "label": "Изучение следующей темы"},
    {"alternative_id": "repeat_topic", "label": "Повторение пройденной темы"},
    {"alternative_id": "extra_practice", "label": "Дополнительные упражнения"},
]


def calculate_weighted_ranking(criteria, expert_scores):
    """Score each alternative from the arithmetic mean of expert ratings.

    Scores are entered on a 0..10 scale. Final score is normalized to 0..100:
    score(a) = 10 * sum(weight(c) * mean_experts(rating(a,c))).
    """
    if len(expert_scores) < 3:
        raise ValueError("Для расчёта нужны оценки минимум трёх экспертов.")
    weights = [float(item["weight"]) for item in criteria]
    if not criteria or any(weight < 0 for weight in weights) or abs(sum(weights) - 1.0) > .001:
        raise ValueError("Сумма весов критериев должна быть равна 1.")
    criterion_ids = [item["criterion_id"] for item in criteria]
    alternatives = [item["alternative_id"] for item in ALTERNATIVES]
    rows = []
    for alternative in alternatives:
        means = {}
        for criterion_id in criterion_ids:
            values = []
            for expert in expert_scores:
                try:
                    value = float(expert["scores"][alternative][criterion_id])
                except (KeyError, TypeError, ValueError):
                    raise ValueError("Заполните оценки всех экспертов по каждому критерию.")
                if not 0 <= value <= 10:
                    raise ValueError("Оценки экспертов должны быть в диапазоне от 0 до 10.")
                values.append(value)
            means[criterion_id] = sum(values) / len(values)
        total = 10 * sum(float(item["weight"]) * means[item["criterion_id"]] for item in criteria)
        rows.append({"alternative_id": alternative, "label": next(a["label"] for a in ALTERNATIVES if a["alternative_id"] == alternative),
                     "criterion_scores": means, "score": round(total, 2)})
    rows.sort(key=lambda row: (-row["score"], row["label"]))
    for position, row in enumerate(rows, 1):
        row["rank"] = position
    return rows


def learning_analytics(db, subject, topic):
    """Read actual topic attempts and completed sessions from existing storage."""
    progress = db.conn.execute(
        "SELECT correct,attempts,completed FROM progress WHERE subject=? AND topic=?", (subject, topic)
    ).fetchone()
    correct = int(progress["correct"]) if progress else 0
    attempts = int(progress["attempts"]) if progress else 0
    errors = db.conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE subject=? AND topic=? AND correct=0", (subject, topic)
    ).fetchone()[0]
    sessions = db.get_json_setting("assessment_history_v1", [])
    sessions = [row for row in sessions if row.get("subject") == subject and row.get("topic") == topic
                and row.get("finished_at") and int(row.get("total", 0)) > 0]
    sessions.sort(key=lambda row: row.get("finished_at", ""))
    recent = sessions[-5:]
    if attempts:
        success_rate = correct / attempts * 100
    elif sessions:
        session_total = sum(int(row.get("total", 0)) for row in sessions)
        success_rate = (sum(int(row.get("correct", 0)) for row in sessions) / session_total * 100) if session_total else None
    else:
        success_rate = None
    time_samples = [int(row.get("elapsed_seconds", 0)) / int(row.get("total", 1)) for row in recent
                    if int(row.get("elapsed_seconds", 0)) > 0 and int(row.get("total", 0)) > 0]
    recent_rates = [float(row.get("percent", int(row.get("correct", 0)) * 100 / int(row.get("total", 1)))) for row in sessions[-3:]]
    trend = "растёт" if len(recent_rates) == 3 and recent_rates[0] < recent_rates[1] < recent_rates[2] else "нет подтверждённого роста"
    return {
        "subject": subject, "topic": topic,
        "attempts": attempts, "correct": correct, "errors": int(errors),
        "success_rate": round(success_rate, 1) if success_rate is not None else None,
        "average_seconds_per_question": round(sum(time_samples) / len(time_samples), 1) if time_samples else None,
        "recent_session_percentages": recent_rates,
        "progress_trend": trend,
        "topic_completed": bool(progress["completed"]) if progress else False,
        "completed_sessions": len(sessions),
    }


def apply_expert_rules(analytics, ranking):
    """Return fired IF/THEN rules with evidence and a deterministic priority."""
    rules = []
    rate = analytics.get("success_rate")
    if rate is not None and analytics.get("attempts", 0) + analytics.get("completed_sessions", 0) > 0:
        if rate < 50:
            rules.append({"rule_id": "low_success", "priority": 100, "alternative_id": "repeat_topic",
                "title": "Успеваемость ниже 50%", "reason": f"Правильных ответов: {rate:.1f}%. Сначала повторите теорию и примеры темы."})
        if rate > 90:
            rules.append({"rule_id": "high_success", "priority": 75, "alternative_id": "extra_practice",
                "title": "Успеваемость выше 90%", "reason": f"Правильных ответов: {rate:.1f}%. Можно закрепить результат заданиями повышенной сложности."})
    average_time = analytics.get("average_seconds_per_question")
    if average_time is not None and average_time > 120:
        rules.append({"rule_id": "long_time", "priority": 80, "alternative_id": "extra_practice",
            "title": "На задания уходит много времени", "reason": f"Среднее время — {average_time:.0f} с на вопрос (порог правила: 120 с). Рекомендуется дополнительная практика."})
    if analytics.get("errors", 0) >= 3:
        rules.append({"rule_id": "many_errors", "priority": 90, "alternative_id": "repeat_topic",
            "title": "Накопилось несколько ошибок", "reason": f"В истории темы {analytics['errors']} неправильных ответов. Повторите формулы и разбор ошибок."})
    if analytics.get("progress_trend") == "растёт":
        rules.append({"rule_id": "growing_progress", "priority": 70, "alternative_id": "next_topic",
            "title": "Результат растёт три занятия подряд", "reason": "Процент правильных ответов последовательно увеличивался в трёх последних завершённых занятиях."})
    rules.sort(key=lambda row: (-row["priority"], row["rule_id"]))
    if rules:
        selected = rules[0]["alternative_id"]
        conclusion = next(item for item in ALTERNATIVES if item["alternative_id"] == selected)["label"]
        conclusion_reason = f"Основной вариант выбран по правилу «{rules[0]['title']}»; экспертный рейтинг при этом сохранён отдельно."
    else:
        selected = ranking[0]["alternative_id"] if ranking else None
        conclusion = ranking[0]["label"] if ranking else "Нет результата"
        conclusion_reason = (f"Правила не сработали; выбран первый вариант экспертного рейтинга ({ranking[0]['score']:.2f} балла из 100)."
                             if ranking else "Нет экспертного рейтинга.")
    return {"preferred_alternative_id": selected, "preferred_alternative": conclusion,
            "conclusion_reason": conclusion_reason, "fired_rules": rules}


def timestamp_label(value):
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None: parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return value or "—"
