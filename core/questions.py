"""Question bank loaders and compatibility adapters for legacy tuple questions."""

from dataclasses import dataclass, field, replace
import json
from pathlib import Path
import random

import sympy as sp

from core.math_engine import parse_expression

from core.lesson_ids import stable_id

TASKS=[
 ("Математический анализ","Производные","Найдите производную: x^3 - 2*x", "3*x^2-2", "Примените правило (xⁿ)' = n·xⁿ⁻¹ к каждому слагаемому."),
 ("Математический анализ","Правила дифференцирования","Найдите производную: sin(x) + x^2", "cos(x)+2*x", "Сложите производные слагаемых: cos(x) и 2x."),
 ("Математический анализ","Неопределённые интегралы","Вычислите первообразную: 2*x + 1", "x^2+x", "Интегрируйте каждый член отдельно; константу интегрирования можно опустить при проверке."),
 ("Математический анализ","Пределы функций","Упростите выражение: (x^2-4)/(x-2)", "x+2", "Разложите числитель как (x−2)(x+2) и сократите."),
 ("Математический анализ","Функции и графики","Вычислите f(3), если f(x)=x^2", "9", "Подставьте x=3 в выражение x²."),
 ("Математический анализ","Пределы последовательностей","Найдите предел последовательности (n+1)/n при n→∞", "1", "Разделите числитель и знаменатель на n."),
 ("Линейная и высшая алгебра","Матрицы и определители","Найдите определитель [[2,1],[3,4]] (введите число)", "5", "Для матрицы 2×2: ad−bc."),
 ("Линейная и высшая алгебра","Обратные матрицы","Найдите det([[2,1],[5,3]]) для проверки обратимости матрицы", "1", "Для обратимости det(A) не должен равняться 0; ad−bc = 2·3−1·5 = 1."),
 ("ТФКП (Комплексный анализ)","Комплексные числа и формы записи","Найдите модуль числа 3+4i (введите число)", "5", "Модуль равен sqrt(a²+b²)."),
 ("Теория вероятностей и статистика","Классическое и геометрическое определение вероятности","У кубика 6 исходов. Вероятность выпадения чётного числа? (дробь или число)", "1/2", "Чётные исходы: 2, 4, 6. Вероятность 3/6."),
 ("Аналитическая геометрия","Координаты на плоскости","Найдите расстояние от (0,0) до (3,4)", "5", "Используйте формулу расстояния √((x₂−x₁)²+(y₂−y₁)²)."),
 ("Дифференциальные уравнения","Уравнения с разделяющимися переменными","Найдите решение y'=2*x при y(0)=0", "x^2", "Проинтегрируйте y'=2x и используйте начальное условие."),
 ("Числовые и функциональные ряды","Сходимость рядов","Сходится ли геометрический ряд 1+1/2+1/4+…? (ответ: да или нет)", "да", "Знаменатель прогрессии q=1/2, а геометрический ряд сходится при |q|<1."),
 ("Операционное исчисление","Преобразование Лапласа","Найдите преобразование Лапласа функции 1 (ответ: 1/s)", "1/s", "По определению L{1}=∫₀∞e^(−st)dt=1/s при s>0."),
]

def tasks_for_topic(subject, topic, tasks=None):
    """Return only questions explicitly authored for this exact topic."""
    source = TASKS if tasks is None else tasks
    return [task for task in source if task[0] == subject and task[1] == topic]


@dataclass(frozen=True)
class Question:
    id: str
    subject: str
    topic: str
    prompt: str
    answer_type: str
    expected_answer: object
    explanation: str
    difficulty: str = "medium"
    hint: str = ""
    options: tuple = ()
    visualization: dict | None = None
    image: str | None = None
    materials: tuple = ()
    source: str = "local"
    tolerance: float = 1e-6
    source_prompt: str = ""
    translations: dict = field(default_factory=dict, compare=False, repr=False)
    translation_fallback: bool = False
    source_language: str = "ru"

    def as_dict(self):
        return {
            "id": self.id, "subject": self.subject, "topic": self.topic,
            "prompt": self.prompt, "answer_type": self.answer_type,
            "expected_answer": self.expected_answer, "explanation": self.explanation,
            "difficulty": self.difficulty, "hint": self.hint,
            "options": list(self.options), "visualization": self.visualization, "image": self.image,
            "materials":list(self.materials),"source":self.source,"tolerance":self.tolerance,
            "source_prompt":self.source_prompt,
            "translations":self.translations,"translation_fallback":self.translation_fallback,
            "source_language":self.source_language,
        }


ROOT = Path(__file__).resolve().parents[1]
QUESTION_ROOT = ROOT / "data" / "questions"
QUESTION_TYPES = {"numeric", "choice", "multi_choice", "short_text", "visual_choice", "image_choice", "error_find"}
DIFFICULTIES = {"easy", "medium", "hard"}


def question_path(subject, topic, question_root=None):
    root = Path(question_root) if question_root else QUESTION_ROOT
    return root / stable_id(subject) / f"{stable_id(topic)}.json"


def _from_record(subject, topic, record):
    from core.content_language import question_versions
    options=tuple(record.get("options", []))
    question = Question(
        id=record["id"], subject=subject, topic=topic, prompt=record["prompt"],
        answer_type=record["answer_type"], expected_answer=str(record["expected_answer"]),
        explanation=record["explanation"], difficulty=record["difficulty"],
        hint=record.get("hint", ""), options=options,
        visualization=record.get("visualization"), image=record.get("image"),
        translations=question_versions(record["prompt"],record.get("hint"),record["explanation"],
                                       options,record.get("translations")),
    )
    if question.answer_type not in QUESTION_TYPES:
        raise ValueError(f"Неизвестный тип задания: {question.answer_type}")
    if question.difficulty not in DIFFICULTIES:
        raise ValueError(f"Неизвестный уровень сложности: {question.difficulty}")
    if question.answer_type in {"choice", "visual_choice", "image_choice"}:
        option_ids = [option.get("id") for option in question.options]
        if len(option_ids) < 2 or question.expected_answer not in option_ids:
            raise ValueError(f"Некорректные варианты ответа у задания {question.id}")
    if question.answer_type == "multi_choice":
        option_ids = {option.get("id") for option in question.options}
        expected = {part.strip() for part in question.expected_answer.split("|") if part.strip()}
        if len(option_ids) < 2 or not expected or not expected <= option_ids:
            raise ValueError(f"Некорректные варианты множественного выбора у задания {question.id}")
    return question


def load_questions_for_topic(subject, topic, question_root=None):
    """Load authored JSON questions for exactly one catalog topic."""
    path = question_path(subject, topic, question_root)
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("subject") != subject or data.get("topic") != topic:
        raise ValueError("Заголовок банка вопросов не совпадает с дисциплиной и темой.")
    records = data.get("questions")
    if not isinstance(records, list):
        raise ValueError("Поле questions должно быть списком.")
    questions = [_from_record(subject, topic, record) for record in records]
    ids = [question.id for question in questions]
    if len(ids) != len(set(ids)):
        raise ValueError(f"В банке {path} повторяются ID заданий.")
    return questions


def _legacy_question(task, index):
    subject, topic, prompt, answer, explanation = task
    return Question(
        id=f"legacy-{stable_id(subject)}-{stable_id(topic)}-{index}",
        subject=subject, topic=topic, prompt=prompt, answer_type="numeric",
        expected_answer=answer, explanation=explanation, difficulty="medium",
        hint=explanation,
    )


def questions_for_topic(subject, topic, tasks=None):
    """Prefer authored topic bank; adapt matching legacy tuple questions as fallback."""
    authored = load_questions_for_topic(subject, topic)
    if authored:
        return authored
    source = TASKS if tasks is None else tasks
    return [_legacy_question(task, index) for index, task in enumerate(tasks_for_topic(subject, topic, source), 1)]


def select_practice_questions(bank, limit=15):
    """Choose a fresh unique practice set from bundled and published questions."""
    unique={}
    for question in bank:
        if question.source != "server_exam" and question.id not in unique:
            unique[question.id]=question
    pool=list(unique.values())
    if len(pool)<=limit:return pool
    cloud=[question for question in pool if question.source=="cloud"]
    local=[question for question in pool if question.source!="cloud"]
    chosen=[]
    if cloud:chosen.append(random.choice(cloud))
    if local and len(chosen)<limit:chosen.append(random.choice(local))
    seen={question.id for question in chosen}
    chosen.extend(random.sample([question for question in pool if question.id not in seen],limit-len(chosen)))
    random.shuffle(chosen)
    return chosen


def mixed_practice_questions(questions):
    """Turn a small share of numeric items into locally checked multi-select questions."""
    result=list(questions)
    eligible=[]
    for index,question in enumerate(result):
        if question.source=="cloud":continue
        if question.answer_type!="numeric":continue
        try:
            value=parse_expression(question.expected_answer)
            if (value.is_number and value.is_real is True and value.is_finite is True) or value.free_symbols:
                eligible.append((index,value))
        except (TypeError,ValueError,ZeroDivisionError):
            continue
    if not eligible:return result
    count=min(len(eligible),max(1,round(len(result)*0.2)))
    selected=random.sample(eligible,count)
    for index,value in selected:
        base=result[index]
        target=sp.simplify(value)
        target_latex=sp.latex(target)
        candidates=[
            ("A",f"${target_latex}$",True),
            ("B",f"$({target_latex})+0$",True),
            ("C",f"${sp.latex(sp.simplify(target+1))}$",False),
            ("D",f"${sp.latex(sp.simplify(target-1))}$",False),
        ]
        result[index]=replace(
            base,id=f"{base.id}-multi",answer_type="multi_choice",
            prompt=base.prompt.rstrip()+"\nВыберите все выражения, равные правильному ответу.",
            expected_answer="A|B",
            explanation=base.explanation.rstrip()+"\nВ этом задании верны варианты A и B.",
            options=tuple({"id":option_id,"text":text} for option_id,text,_ in candidates),
        )
    return result


def questions_for_subject(subject, subjects=None, tasks=None):
    """Aggregate only exact-topic questions belonging to one discipline."""
    subjects = subjects or json.loads((ROOT / "data" / "subjects.json").read_text(encoding="utf-8"))
    catalog = next((row for row in subjects if row["name"] == subject), None)
    if not catalog:
        return []
    result = []
    for topic in catalog["topics"]:
        result.extend(questions_for_topic(subject, topic, tasks))
    return result


def check_question_answer(question: Question, answer: str | list | tuple) -> bool:
    from core.math_engine import equivalent

    if question.answer_type == "matching":
        return isinstance(answer,dict) and answer == question.expected_answer
    if question.answer_type == "fill_blank":
        expected=question.expected_answer if isinstance(question.expected_answer,list) else [question.expected_answer]
        actual=answer if isinstance(answer,list) else [answer]
        return len(actual)==len(expected) and all(isinstance(a,str) and
            " ".join(a.casefold().split())==" ".join(str(b).casefold().split())
            for a,b in zip(actual,expected))

    if question.answer_type == "multi_choice":
        expected = {part.strip() for part in question.expected_answer.split("|") if part.strip()}
        if isinstance(answer, (list, tuple, set)):
            actual = {str(item).strip() for item in answer if str(item).strip()}
        else:
            text = str(answer).strip()
            if text.startswith("[") and text.endswith("]"):
                try:
                    loaded = json.loads(text)
                    if isinstance(loaded, list):
                        actual = {str(item).strip() for item in loaded if str(item).strip()}
                    else:
                        actual = {text}
                except Exception:
                    actual = {part.strip() for part in text.strip("[]").replace("'", "").replace('"', "").split(",") if part.strip()}
            elif "," in text and "|" not in text:
                actual = {part.strip() for part in text.split(",") if part.strip()}
            else:
                actual = {part.strip() for part in text.split("|") if part.strip()}
        return actual == expected
    answer = str(answer).strip()
    if question.answer_type in {"choice", "visual_choice", "image_choice"}:
        return answer == str(question.expected_answer)
    if question.answer_type == "short_text":
        return " ".join(answer.casefold().split())==" ".join(str(question.expected_answer).casefold().split())
    if question.answer_type == "numeric" and question.source=="cloud":
        try:
            from fractions import Fraction
            return abs(Fraction(answer.replace(",","."))-Fraction(str(question.expected_answer).replace(",",".")))<=Fraction(str(question.tolerance))
        except (ValueError,ZeroDivisionError):return False
    try:
        return equivalent(answer, question.expected_answer)
    except Exception:
        return "".join(answer.casefold().split()) == "".join(question.expected_answer.casefold().split())
