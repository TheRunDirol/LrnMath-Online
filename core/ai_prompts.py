"""Topic-aware prompt and JSON schema builders for LrnMath study content."""

from core.lesson_ids import stable_id


DOMAIN_GUIDANCE = {
    "linear": "Используй матричные операции и линейную алгебру. Для темы матриц проверяемые задачи делай на определители матриц 2x2 или числовые выражения.",
    "geometry": "Используй аналитическую геометрию: координаты, расстояния, уравнения фигур; в текущем генераторе выбирай проверяемые числовые вычисления.",
    "analysis": "Используй математический анализ: выражения, пределы, производные и интегралы; выражение для числовой проверки должно быть конечным и не содержать переменных.",
    "ode": "Используй теорию дифференциальных уравнений; пока выбирай только однозначные числовые операции, которые можно независимо проверить.",
    "series": "Используй числовые и функциональные ряды; пока формируй задачи на точные числовые выражения с проверяемым результатом.",
    "complex": "Используй комплексный анализ; пока выбирай только числовые выражения, чьи ответы действительны и однозначно проверяемы.",
    "operational": "Используй операционное исчисление; пока выбирай точные числовые выражения, которые проверяются локальным движком.",
    "probability": "Используй вероятность и статистику; задачи должны быть однозначными числовыми вычислениями без скрытых предположений.",
}


def domain_for_subject(subject):
    value = subject.casefold()
    if "алгебра" in value: return DOMAIN_GUIDANCE["linear"]
    if "геометр" in value: return DOMAIN_GUIDANCE["geometry"]
    if "анализ" in value and "комплекс" not in value: return DOMAIN_GUIDANCE["analysis"]
    if "дифференциаль" in value: return DOMAIN_GUIDANCE["ode"]
    if "ряд" in value or "числов" in value: return DOMAIN_GUIDANCE["series"]
    if "тфкп" in value or "комплекс" in value: return DOMAIN_GUIDANCE["complex"]
    if "операцион" in value: return DOMAIN_GUIDANCE["operational"]
    if "вероятност" in value or "статист" in value: return DOMAIN_GUIDANCE["probability"]
    return "Соблюдай определения и обозначения выбранной темы; формулируй только однозначные задачи."


QUESTION_SCHEMA = {
    "type": "OBJECT", "required": ["subject_id", "topic_id", "questions"],
    "properties": {"subject_id": {"type": "STRING"}, "topic_id": {"type": "STRING"},
        "questions": {"type": "ARRAY", "items": {"type": "OBJECT", "required": [
            "id", "subject_id", "topic_id", "prompt", "answer_type", "options", "expected_answer", "hint", "solution_steps", "final_answer", "difficulty", "verification"],
            "properties": {
                "id": {"type": "STRING"}, "subject_id": {"type": "STRING"}, "topic_id": {"type": "STRING"},
                "prompt": {"type": "STRING"}, "answer_type": {"type": "STRING", "enum": ["numeric", "choice", "multi_choice"]},
                "options": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "text"], "properties": {"id": {"type": "STRING"}, "text": {"type": "STRING"}}}},
                "expected_answer": {"type": "STRING"}, "hint": {"type": "STRING"},
                "solution_steps": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["step", "explanation"], "properties": {"step": {"type": "STRING"}, "explanation": {"type": "STRING"}}}},
                "final_answer": {"type": "STRING"}, "difficulty": {"type": "STRING", "enum": ["easy", "medium", "hard"]},
                "verification": {"type": "OBJECT", "required": ["kind"], "properties": {"kind": {"type": "STRING", "enum": ["expression_value", "determinant", "linear_equation", "expression_choice"]}, "expression": {"type": "STRING"}, "equation": {"type": "STRING"}, "target": {"type": "STRING"}, "matrix": {"type": "ARRAY", "items": {"type": "ARRAY", "items": {"type": "NUMBER"}}}}},
                "visualization": {"type": "OBJECT", "properties": {
                    "kind": {"type": "STRING", "enum": ["formula", "matrix_transform"]},
                    "latex": {"type": "STRING"}, "plain_text": {"type": "STRING"},
                    "matrix": {"type": "ARRAY", "items": {"type": "ARRAY", "items": {"type": "NUMBER"}}}}}
            }}}}
}


EXPLANATION_SCHEMA = {"type": "OBJECT", "required": ["body", "lesson_alignment"], "properties": {
    "body": {"type": "STRING"}, "lesson_alignment": {"type": "STRING"}}}

LESSON_CONTENT_SCHEMA = {"type": "OBJECT", "required": ["title", "content_type", "body", "solution_steps"], "properties": {
    "title": {"type": "STRING"}, "content_type": {"type": "STRING", "enum": ["example", "exercise", "formula_explanation", "recall_question"]},
    "body": {"type": "STRING"}, "solution_steps": {"type": "ARRAY", "items": {"type": "STRING"}}}}


def question_generation_prompt(subject, topic, count, difficulty, answer_type, lesson=None):
    lesson_context=""
    if isinstance(lesson,dict):
        formulas=[{"latex":item.get("latex"),"description":item.get("description")} for item in lesson.get("formulas",[]) if isinstance(item,dict)]
        examples=[{"problem":item.get("problem"),"answer":item.get("answer")} for item in lesson.get("examples",[]) if isinstance(item,dict)]
        lesson_context=f"\nСодержание точного JSON-урока: определение={lesson.get('definition','')}; объяснение={lesson.get('explanation','')}; формулы={formulas}; разобранные примеры={examples}. Используй только его понятия и обозначения, не повторяй дословно готовые вопросы."
    else:
        lesson_context="\nДля темы нет JSON-урока; опирайся только на стандартные определения указанной темы и простые, полностью проверяемые вычисления. Не заявляй, что задание основано на материале отсутствующего урока."
    mixed = answer_type == "mixed"
    selected_types = "смешанный набор: numeric, choice и multi_choice" if mixed else answer_type
    if mixed and count >= 3:
        mixed_rule = f"В этой порции из {count} заданий используй разные типы: обязательно сочетай числовые задачи (numeric), задачи с одним верным вариантом (choice) и выбор нескольких верных вариантов (multi_choice). "
    elif mixed and count >= 2:
        mixed_rule = f"В этой порции из {count} заданий используй минимум два разных типа ответа: numeric, choice и/или multi_choice. "
    else:
        mixed_rule = ""
    return f"""Подготовь {count} новых математических заданий по теме.
Выбранная дисциплина: {subject} (subject_id={stable_id(subject)}).
Выбранная тема: {topic} (topic_id={stable_id(topic)}).
Сложность: {difficulty}. Тип ответа: {selected_types}.
Предметный контекст: {domain_for_subject(subject)}{lesson_context}

Верни только JSON по заданной схеме. ID дисциплины и темы должны точно совпадать с указанными.
Каждое задание обязано иметь однозначную формулировку, подсказку, 2–6 шагов решения с пояснением каждого шага и итоговый ответ.
{mixed_rule}Варианты: для numeric options=[]; для choice создай 4 числовых варианта, expected_answer — ID единственного верного варианта; для multi_choice создай 4 числовых выражения и expected_answer — ID всех верных через |. Для mixed соблюдай указанное разнообразие в каждой порции и не выдавай набор только с numeric.
Локальная проверка обязательна: expression_value для точного конечного числового выражения из условия; determinant для точной матрицы из условия и явного вопроса об определителе; linear_equation для явно указанного уравнения с одним действительным решением; expression_choice для выбора одного варианта при answer_type=choice или всех равных явно указанному числу target при answer_type=multi_choice. Число target обязательно укажи в условии обычной записью; варианты передавай в options и не дублируй их в тексте prompt. Для determinant всегда включай матрицу в условие в точной записи вида [[1, 2], [3, 4]] (с теми же числами и в том же порядке, что verification.matrix), даже если дополнительно используешь LaTeX.
Формулы в prompt, options, hint и каждом шаге оформляй корректным LaTeX через \\(...\\) или \\[...\\]; не используй HTML и не подставляй несуществующие имена файлов. Если задание имеет локальную визуализацию, используй visualization.kind=formula с latex/plain_text или visualization.kind=matrix_transform с числовой матрицей.
Не используй переменные в числовых заданиях, дроби с нулём в знаменателе, неоднозначные единицы или задания, которые нельзя проверить указанными способами. В смешанном режиме разрешены только expression_value, determinant, linear_equation, expression_choice. Ответы и итог решения должны совпадать с вычислением. Не меняй тему."""


def lesson_context_prompt(action, subject, topic, lesson, student_answer="", checked_answer="", student_problem="", language="ru"):
    output_language={"ru":"русском","kk":"казахском","en":"английском"}.get(language,"русском")
    return f"""Помоги студенту в LrnMath. Ответь на {output_language} языке и верни JSON по схеме.
Дисциплина: {subject}. Тема: {topic}. Действие: {action}.
Материал урока (источник истины; не противоречь определениям и формулам): {lesson}
Задача, которую разбираем: {student_problem or 'не выбрана'}
Ответ студента: {student_answer or 'не предоставлен'}
Ответ и шаги из проверенного примера урока: {checked_answer or 'не предоставлены'}
Не выдавай непроверенные утверждения как формулы. Если контекста недостаточно, честно укажи это в пояснении."""


def additional_content_prompt(subject, topic, lesson, content_type="example", language="ru"):
    output_language={"ru":"русском","kk":"казахском","en":"английском"}.get(language,"русском")
    return f"""Создай один дополнительный учебный материал в JSON заданной схемы.
Пиши на {output_language} языке.
Дисциплина: {subject}; тема: {topic}; тип: {content_type}.
Урок: {lesson}
Сохраняй обозначения и математические утверждения урока. Не меняй исходный материал. Для примера/задачи дай краткие последовательные шаги решения; если задачу нельзя вычислительно проверить, обозначь это как учебный разбор, а не как тестовый вопрос."""
