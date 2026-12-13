"""Validation for lesson JSON structure and references to the course catalog."""

from collections import Counter
import re

from matplotlib.mathtext import MathTextParser

from core.lesson_ids import lesson_id, stable_id


REQUIRED_FIELDS = (
    "id", "subject_id", "topic_id", "title", "learning_objectives",
    "prerequisites", "definition", "explanation", "notations", "formulas",
    "derivations", "examples", "visual_interpretation", "common_mistakes",
    "practice_tasks", "self_check", "review_topics", "estimated_minutes", "status",
)

_LIST_FIELDS = (
    "learning_objectives", "prerequisites", "prerequisite_knowledge", "practical_applications", "notations", "formulas",
    "derivations", "examples", "common_mistakes", "practice_tasks",
    "self_check", "review_topics",
)
_COMPLETENESS_FIELDS = (
    "learning_objectives", "prerequisite_knowledge", "definition", "explanation", "notations", "formulas", "examples",
    "practical_applications",
    "common_mistakes", "practice_tasks", "self_check", "estimated_minutes",
)
_MATH_PARSER = MathTextParser("path")
_MATRIX_ENV = re.compile(
    r"\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|"
    r"aligned|aligned\*|gathered|gather|gather\*|align|align\*|equation|equation\*|multline)\}"
    r"(?:\{([^{}]*)\})?(.*?)\\end\{\1\}", re.S,
)


def _validate_formula_syntax(latex):
    """Validate scalar fragments; matrix environments are rendered cell-by-cell."""
    match = _MATRIX_ENV.search(latex)
    if not match:
        _MATH_PARSER.parse(f"${latex}$", dpi=100)
        return

    prefix = latex[:match.start()].strip()
    suffix = latex[match.end():].strip()
    for wrapper in (r"\left[", r"\left(", r"\left|", r"\left\{"):
        if prefix.endswith(wrapper):
            prefix = prefix[:-len(wrapper)]
            break
    for wrapper in (r"\right]", r"\right)", r"\right|", r"\right\}"):
        if suffix.startswith(wrapper):
            suffix = suffix[len(wrapper):]
            break
    if prefix.strip():
        _MATH_PARSER.parse(f"${prefix.strip()}$", dpi=100)
    if suffix.strip():
        _MATH_PARSER.parse(f"${suffix.strip()}$", dpi=100)

    body = match.group(3) or ""
    for row in re.split(r"\\\\(?:\[[^\]]*\])?|\\cr", body):
        for cell in re.split(r"(?<!\\)&", row):
            if cell.strip():
                _MATH_PARSER.parse(f"${cell.strip()}$", dpi=100)


def _issue(severity, code, location, message):
    return {"severity": severity, "code": code, "location": location, "message": message}


def _catalog(subjects):
    by_id = {}
    by_pair = set()
    for subject in subjects:
        subject_id = stable_id(subject["name"])
        topics = {stable_id(topic): topic for topic in subject["topics"]}
        by_id[subject_id] = {"name": subject["name"], "topics": topics}
        by_pair.update((subject_id, topic_id) for topic_id in topics)
    return by_id, by_pair


def _nonempty(value):
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def validate_lesson(lesson, subjects):
    """Return structured errors and warnings for a single lesson object."""
    issues = []
    if not isinstance(lesson, dict):
        return [_issue("error", "lesson_type", "$", "Материал должен быть JSON-объектом.")]

    for field in REQUIRED_FIELDS:
        if field not in lesson:
            issues.append(_issue("error", "required_field", field, f"Отсутствует обязательное поле {field!r}."))

    status = lesson.get("status", "partial")
    if status not in ("draft", "partial", "complete"):
        issues.append(_issue("error", "status", "status", "Допустимые статусы: draft, partial, complete."))
        status = "partial"

    for field in _LIST_FIELDS:
        if field in lesson and not isinstance(lesson[field], list):
            issues.append(_issue("error", "field_type", field, f"Поле {field!r} должно быть списком."))
    for field in ("title", "definition", "explanation"):
        if field in lesson and not isinstance(lesson[field], str):
            issues.append(_issue("error", "field_type", field, f"Поле {field!r} должно быть строкой."))
    if "estimated_minutes" in lesson and (
        not isinstance(lesson["estimated_minutes"], int) or isinstance(lesson["estimated_minutes"], bool)
        or lesson["estimated_minutes"] < 0
    ):
        issues.append(_issue("error", "field_type", "estimated_minutes", "Ожидается неотрицательное целое число минут."))
    if lesson.get("visual_interpretation") is not None and not isinstance(lesson.get("visual_interpretation"), dict):
        issues.append(_issue("error", "field_type", "visual_interpretation", "Ожидается объект или null."))
    elif isinstance(lesson.get("visual_interpretation"), dict) and not isinstance(lesson["visual_interpretation"].get("description"), str):
        issues.append(_issue("error", "visual_interpretation", "visual_interpretation.description", "Описание интерпретации должно быть строкой."))

    if isinstance(lesson.get("notations"), list):
        for index, notation in enumerate(lesson["notations"]):
            if not isinstance(notation, dict) or not all(isinstance(notation.get(key), str) and notation[key].strip() for key in ("symbol", "meaning")):
                issues.append(_issue("error", "notation", f"notations[{index}]", "Обозначение должно содержать symbol и meaning."))

    for field in ("learning_objectives", "prerequisite_knowledge", "practical_applications"):
        values = lesson.get(field)
        if isinstance(values, list):
            for index, value in enumerate(values):
                if not isinstance(value, str) or not value.strip():
                    issues.append(_issue("error", "text_list_item", f"{field}[{index}]", "Элемент списка должен быть непустой строкой."))

    if isinstance(lesson.get("id"), str) and isinstance(lesson.get("subject_id"), str) and isinstance(lesson.get("topic_id"), str):
        expected_id = lesson_id(lesson["subject_id"], lesson["topic_id"])
        if lesson["id"] != expected_id:
            issues.append(_issue("error", "id_mismatch", "id", f"ID должен быть {expected_id!r}."))

    try:
        subjects_by_id, pairs = _catalog(subjects)
    except (KeyError, TypeError, ValueError) as exc:
        return issues + [_issue("error", "catalog", "$", f"Некорректный каталог дисциплин: {exc}")]

    subject_id = lesson.get("subject_id")
    topic_id = lesson.get("topic_id")
    if subject_id not in subjects_by_id:
        issues.append(_issue("error", "unknown_subject", "subject_id", f"Неизвестная дисциплина {subject_id!r}."))
    elif (subject_id, topic_id) not in pairs:
        issues.append(_issue("error", "unknown_topic", "topic_id", f"Неизвестная тема {topic_id!r} в дисциплине {subject_id!r}."))
    else:
        expected_title = subjects_by_id[subject_id]["topics"][topic_id]
        if lesson.get("title") != expected_title:
            issues.append(_issue("error", "title_mismatch", "title", f"Название должно совпадать с каталогом: {expected_title!r}."))

    for field in ("prerequisites", "review_topics"):
        refs = lesson.get(field)
        if isinstance(refs, list):
            for index, ref in enumerate(refs):
                loc = f"{field}[{index}]"
                if not isinstance(ref, dict) or not isinstance(ref.get("subject_id"), str) or not isinstance(ref.get("topic_id"), str):
                    issues.append(_issue("error", "reference_shape", loc, "Ссылка должна содержать subject_id и topic_id."))
                elif (ref["subject_id"], ref["topic_id"]) not in pairs:
                    issues.append(_issue("error", "unknown_reference", loc, f"Тема {ref['topic_id']!r} не существует в каталоге."))

    nested_ids = []
    for field in ("formulas", "derivations", "examples", "common_mistakes", "practice_tasks", "self_check"):
        records = lesson.get(field)
        if not isinstance(records, list):
            continue
        ids = [record.get("id") for record in records if isinstance(record, dict) and isinstance(record.get("id"), str)]
        nested_ids.extend((item, field) for item in ids)
        for index, record in enumerate(records):
            loc = f"{field}[{index}]"
            if not isinstance(record, dict):
                issues.append(_issue("error", "record_type", loc, "Элемент должен быть объектом."))
                continue
            if not isinstance(record.get("id"), str) or not record["id"].strip():
                issues.append(_issue("error", "record_id", loc, "У элемента должен быть непустой ID."))
            if field == "formulas":
                for key in ("latex", "plain_text", "description"):
                    if not isinstance(record.get(key), str) or not record[key].strip():
                        issues.append(_issue("error", "formula_field", f"{loc}.{key}", f"Формула должна содержать текстовое поле {key!r}."))
                variables = record.get("variables")
                if not isinstance(variables, list):
                    issues.append(_issue("error", "formula_variables", f"{loc}.variables", "variables должно быть списком."))
                else:
                    for var_index, variable in enumerate(variables):
                        if not isinstance(variable, dict) or not all(isinstance(variable.get(key), str) and variable[key].strip() for key in ("symbol", "meaning")):
                            issues.append(_issue("error", "formula_variable", f"{loc}.variables[{var_index}]", "Переменная должна содержать symbol и meaning."))
                latex = record.get("latex")
                if isinstance(latex, str) and latex.strip():
                    try:
                        _validate_formula_syntax(latex)
                    except Exception as exc:
                        issues.append(_issue("error", "formula_syntax", f"{loc}.latex", f"Формула не поддерживается рендерером: {exc}"))
            elif field == "examples":
                if not isinstance(record.get("problem"), str) or not record["problem"].strip():
                    issues.append(_issue("error", "example_problem", f"{loc}.problem", "У примера должно быть условие."))
                if not isinstance(record.get("solution_steps"), list):
                    issues.append(_issue("error", "example_steps", f"{loc}.solution_steps", "solution_steps должно быть списком."))
                elif status == "complete" and not record["solution_steps"]:
                    issues.append(_issue("error", "example_steps", f"{loc}.solution_steps", "Завершённый урок должен содержать шаги решения."))
            elif field == "derivations":
                if not isinstance(record.get("title"), str) or not record["title"].strip() or not isinstance(record.get("steps"), list):
                    issues.append(_issue("error", "derivation", loc, "Вывод должен содержать title и список steps."))
            elif field == "common_mistakes":
                if not isinstance(record.get("text"), str) or not record["text"].strip():
                    issues.append(_issue("error", "mistake", loc, "Типичная ошибка должна содержать текст."))
            elif field == "practice_tasks":
                if not isinstance(record.get("prompt"), str) or not record["prompt"].strip():
                    issues.append(_issue("error", "practice_prompt", f"{loc}.prompt", "У задания должен быть текст условия."))
                if status == "complete" and not isinstance(record.get("expected_answer"), str):
                    issues.append(_issue("error", "practice_answer", f"{loc}.expected_answer", "У задания должен быть ожидаемый ответ."))
            elif field == "self_check":
                for key in ("question", "answer"):
                    if not isinstance(record.get(key), str) or not record[key].strip():
                        issues.append(_issue("error", "self_check_field", f"{loc}.{key}", f"Вопрос должен содержать {key!r}."))

    nested_counts = Counter(identifier for identifier, _field in nested_ids)
    for duplicate in sorted(identifier for identifier, count in nested_counts.items() if count > 1):
        locations = sorted(field for identifier, field in nested_ids if identifier == duplicate)
        issues.append(_issue("error", "duplicate_nested_id", ",".join(locations), f"Повторяется ID элемента {duplicate!r}."))

    if status == "complete":
        for field in _COMPLETENESS_FIELDS:
            if field in lesson and not _nonempty(lesson[field]):
                issues.append(_issue("error", "incomplete_material", field, f"Для статуса complete заполните поле {field!r}."))
        if isinstance(lesson.get("estimated_minutes"), int) and lesson["estimated_minutes"] <= 0:
            issues.append(_issue("error", "incomplete_material", "estimated_minutes", "Для завершённого урока время должно быть больше нуля."))
        if isinstance(lesson.get("examples"), list):
            if len(lesson["examples"]) < 2:
                issues.append(_issue("error", "too_few_examples", "examples", "Для завершённого урока нужны минимум два разобранных примера."))
            for index, example in enumerate(lesson["examples"]):
                if isinstance(example, dict) and (not example.get("solution_steps") or not example.get("answer")):
                    issues.append(_issue("error", "incomplete_example", f"examples[{index}]", "У завершённого урока пример должен иметь шаги и ответ."))
        if isinstance(lesson.get("self_check"), list):
            for index, question in enumerate(lesson["self_check"]):
                if isinstance(question, dict) and (not isinstance(question.get("explanation"), str) or not question["explanation"].strip()):
                    issues.append(_issue("error", "self_check_explanation", f"self_check[{index}].explanation", "Для завершённого урока нужен разбор ответа самопроверки."))
    else:
        for field in _COMPLETENESS_FIELDS:
            if field in lesson and not _nonempty(lesson[field]):
                issues.append(_issue("warning", "partial_material", field, f"Материал пока не заполнен: {field}."))

    return issues


def validate_unique_lesson_ids(lessons):
    """Find duplicate top-level lesson IDs across all discovered documents."""
    issues = []
    seen = {}
    for path, lesson in lessons:
        if not isinstance(lesson, dict):
            continue
        identifier = lesson.get("id")
        if not isinstance(identifier, str):
            continue
        if identifier in seen:
            issues.append(_issue("error", "duplicate_lesson_id", str(path), f"ID {identifier!r} уже объявлен в {seen[identifier]} ."))
        else:
            seen[identifier] = path
    return issues
