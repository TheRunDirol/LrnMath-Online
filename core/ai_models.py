"""Strict in-process contracts for content returned by Gemini."""

from dataclasses import dataclass
from uuid import uuid4

from core.lesson_ids import stable_id


@dataclass(frozen=True)
class GeneratedQuestion:
    id: str
    subject_id: str
    topic_id: str
    prompt: str
    answer_type: str
    options: tuple
    expected_answer: str
    hint: str
    solution_steps: tuple
    final_answer: str
    difficulty: str
    verification: dict
    visualization: dict | None = None

    @classmethod
    def from_dict(cls, value, *, subject, topic):
        if not isinstance(value, dict):
            raise ValueError("Задание должно быть объектом JSON.")
        expected_subject, expected_topic = stable_id(subject), stable_id(topic)
        if value.get("subject_id") != expected_subject or value.get("topic_id") != expected_topic:
            raise ValueError("Gemini вернул задание для другой дисциплины или темы.")
        prompt = _text(value, "prompt", 15, 1200)
        answer_type = value.get("answer_type")
        if answer_type not in {"numeric", "choice", "multi_choice"}:
            raise ValueError("Этот тип задания пока не поддерживается автоматической проверкой.")
        difficulty = value.get("difficulty")
        if difficulty not in {"easy", "medium", "hard"}:
            raise ValueError("Уровень сложности должен быть easy, medium или hard.")
        options = value.get("options", [])
        if not isinstance(options, list) or len(options) > 8:
            raise ValueError("Список вариантов ответа имеет неверный формат.")
        normalized_options = []
        ids = set()
        for option in options:
            if not isinstance(option, dict):
                raise ValueError("Каждый вариант ответа должен содержать id и text.")
            oid = _text(option, "id", 1, 32)
            if oid in ids: raise ValueError("ID вариантов ответа должны быть уникальны.")
            ids.add(oid)
            normalized_options.append({"id": oid, "text": _text(option, "text", 1, 300)})
        expected = _text(value, "expected_answer", 1, 120)
        if answer_type == "numeric" and options:
            raise ValueError("Числовое задание не должно содержать варианты ответа.")
        if answer_type in {"choice", "multi_choice"}:
            if len(ids) < 2: raise ValueError("Для выбора нужно не менее двух вариантов.")
            selected = set(expected.split("|")) if answer_type == "multi_choice" else {expected}
            if not selected or not selected <= ids: raise ValueError("Правильный ответ отсутствует среди вариантов.")
        steps = value.get("solution_steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
            raise ValueError("Пошаговое решение должно содержать от 1 до 12 шагов.")
        normalized_steps = []
        for step in steps:
            if not isinstance(step, dict): raise ValueError("Шаг решения должен быть объектом.")
            normalized_steps.append({"step": _text(step, "step", 1, 500), "explanation": _text(step, "explanation", 1, 700)})
        verification = value.get("verification")
        if not isinstance(verification, dict): raise ValueError("Отсутствуют данные локальной проверки.")
        kind = verification.get("kind")
        if kind not in {"expression_value", "determinant", "linear_equation", "expression_choice"}:
            raise ValueError("Для такого задания нет безопасного локального проверяющего правила.")
        question_id = _text(value, "id", 1, 80) if value.get("id") else f"gemini-{uuid4().hex}"
        visual = value.get("visualization")
        if visual is not None and not isinstance(visual, dict): raise ValueError("Метаданные визуализации должны быть объектом.")
        return cls(question_id, expected_subject, expected_topic, prompt, answer_type,
                   tuple(normalized_options), expected, _text(value, "hint", 1, 300),
                   tuple(normalized_steps), _text(value, "final_answer", 1, 120), difficulty,
                   verification, visual)

    def as_dict(self, *, subject, topic):
        explanation = "\n".join(f"{i}. {step['step']} — {step['explanation']}" for i, step in enumerate(self.solution_steps, 1))
        return {"id": self.id, "subject": subject, "topic": topic, "prompt": self.prompt,
                "answer_type": self.answer_type, "expected_answer": self.expected_answer,
                "explanation": explanation, "hint": self.hint, "difficulty": self.difficulty,
                "options": list(self.options), "visualization": self.visualization, "image": None,
                "final_answer": self.final_answer, "solution_steps": list(self.solution_steps)}


@dataclass(frozen=True)
class GeneratedQuestionSet:
    subject_id: str
    topic_id: str
    questions: tuple

    @classmethod
    def from_dict(cls, value, *, subject, topic, minimum=1, maximum=10):
        if not isinstance(value, dict): raise ValueError("Набор вопросов должен быть объектом JSON.")
        if value.get("subject_id") != stable_id(subject) or value.get("topic_id") != stable_id(topic):
            raise ValueError("Набор не соответствует выбранной теме.")
        raw = value.get("questions")
        if not isinstance(raw, list) or not minimum <= len(raw) <= maximum:
            raise ValueError(f"Gemini должен вернуть от {minimum} до {maximum} заданий.")
        questions = tuple(GeneratedQuestion.from_dict(item, subject=subject, topic=topic) for item in raw)
        ids = [item.id for item in questions]
        if len(ids) != len(set(ids)): raise ValueError("В ответе повторяются ID заданий.")
        return cls(stable_id(subject), stable_id(topic), questions)


@dataclass(frozen=True)
class GeneratedExplanation:
    body: str
    lesson_alignment: str

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict): raise ValueError("Объяснение должно быть объектом JSON.")
        return cls(_text(value, "body", 20, 6000), _text(value, "lesson_alignment", 10, 1000))


@dataclass(frozen=True)
class GeneratedLessonContent:
    title: str
    content_type: str
    body: str
    solution_steps: tuple

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value, dict): raise ValueError("Дополнительный материал должен быть объектом JSON.")
        kind = value.get("content_type")
        if kind not in {"example", "exercise", "formula_explanation", "recall_question"}:
            raise ValueError("Неизвестный тип дополнительного материала.")
        steps = value.get("solution_steps", [])
        if not isinstance(steps, list) or len(steps) > 12 or any(not isinstance(item, str) or not item.strip() for item in steps):
            raise ValueError("Некорректные шаги дополнительного материала.")
        return cls(_text(value, "title", 2, 160), kind, _text(value, "body", 20, 6000), tuple(steps))


def _text(value, key, minimum, maximum):
    text = value.get(key)
    if not isinstance(text, str) or not minimum <= len(text.strip()) <= maximum:
        raise ValueError(f"Поле {key} должно содержать от {minimum} до {maximum} символов.")
    return text.strip()
