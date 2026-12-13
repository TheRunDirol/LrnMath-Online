"""Checks authored foundation lessons and their graded practice banks."""

import json
from pathlib import Path
import shutil
import subprocess

import pytest

from core.lesson_loader import LessonLoader
from core.questions import check_question_answer, load_questions_for_topic


ROOT = Path(__file__).resolve().parents[1]
FOUNDATION = (
    ("Аналитическая геометрия", "Координаты на плоскости"),
    ("Аналитическая геометрия", "Координаты в пространстве"),
    ("Аналитическая геометрия", "Прямые на плоскости"),
    ("Аналитическая геометрия", "Плоскости и прямые в пространстве"),
    ("Аналитическая геометрия", "Окружность"),
    ("Аналитическая геометрия", "Эллипс"),
    ("Аналитическая геометрия", "Гипербола"),
    ("Аналитическая геометрия", "Парабола"),
    ("Аналитическая геометрия", "Цилиндры и сфера"),
    ("Аналитическая геометрия", "Поверхности второго порядка"),
    ("Математический анализ", "Пределы функций"),
    ("Математический анализ", "Производные"),
    ("Математический анализ", "Правила дифференцирования"),
    ("Математический анализ", "Неопределённые интегралы"),
    ("Математический анализ", "Множества и вещественные числа"),
    ("Математический анализ", "Функции и графики"),
    ("Математический анализ", "Пределы последовательностей"),
    ("Математический анализ", "Непрерывность функций"),
    ("Математический анализ", "Дифференциал"),
    ("Математический анализ", "Исследование функций"),
    ("Математический анализ", "Правило Лопиталя"),
    ("Математический анализ", "Формула Тейлора"),
    ("Математический анализ", "Частные производные"),
    ("Математический анализ", "Полный дифференциал"),
    ("Математический анализ", "Экстремумы нескольких переменных"),
    ("Математический анализ", "Определённые интегралы"),
    ("Математический анализ", "Методы интегрирования"),
    ("Математический анализ", "Вычисление площадей и объёмов"),
    ("Математический анализ", "Несобственные интегралы"),
    ("Математический анализ", "Двойные и тройные интегралы"),
    ("Математический анализ", "Криволинейные и поверхностные интегралы"),
    ("Дифференциальные уравнения", "Основные понятия ОДУ"),
    ("Дифференциальные уравнения", "Уравнения первого порядка"),
    ("Дифференциальные уравнения", "Уравнения с разделяющимися переменными"),
    ("Дифференциальные уравнения", "Линейные уравнения первого порядка"),
    ("Дифференциальные уравнения", "Уравнения высших порядков"),
    ("Дифференциальные уравнения", "ЛДУ с постоянными коэффициентами"),
    ("Дифференциальные уравнения", "Системы дифференциальных уравнений"),
    ("Числовые и функциональные ряды", "Числовые ряды"),
    ("Числовые и функциональные ряды", "Сходимость рядов"),
    ("Числовые и функциональные ряды", "Признак Даламбера"),
    ("Числовые и функциональные ряды", "Знакопеременные ряды и признак Лейбница"),
    ("Числовые и функциональные ряды", "Степенные ряды"),
    ("Числовые и функциональные ряды", "Ряды Тейлора и Маклорена"),
    ("Числовые и функциональные ряды", "Ряды Фурье и гармонический анализ"),
    ("ТФКП (Комплексный анализ)", "Комплексные числа и формы записи"),
    ("Теория вероятностей и статистика", "Классическое и геометрическое определение вероятности"),
    ("Теория вероятностей и статистика", "Теоремы сложения и умножения"),
    ("Теория вероятностей и статистика", "Формула полной вероятности и Байеса"),
    ("Теория вероятностей и статистика", "Дискретные случайные величины"),
    ("Теория вероятностей и статистика", "Непрерывные случайные величины"),
    ("Теория вероятностей и статистика", "Математическое ожидание и дисперсия"),
    ("Теория вероятностей и статистика", "Нормальное распределение"),
    ("Теория вероятностей и статистика", "Выборочный метод и проверка гипотез"),
)
CATALOG = tuple((subject["name"], topic)
                for subject in json.loads((ROOT / "data" / "subjects.json").read_text(encoding="utf-8"))
                for topic in subject["topics"])


@pytest.mark.parametrize("subject,topic", CATALOG)
def test_foundation_lesson_and_graduated_questions(subject, topic):
    lesson = LessonLoader(ROOT).load(subject, topic)
    assert lesson is not None and lesson["status"] == "complete"
    assert lesson["definition"] and lesson["summary"]
    assert len(lesson["examples"]) >= 2
    assert all(example["solution_steps"] and example["answer"] for example in lesson["examples"])
    questions = load_questions_for_topic(subject, topic)
    assert {question.difficulty for question in questions} == {"easy", "medium", "hard"}
    assert len({question.id for question in questions}) == len(questions)
    for question in questions:
        assert question.explanation
        assert check_question_answer(question, question.expected_answer), question.id
        assert not check_question_answer(question, "__not_a_math_answer__"), question.id


def test_all_lesson_ids_and_references_validate():
    audit = LessonLoader(ROOT).audit_catalog()
    assert len(audit["rows"]) == 75
    assert not [issue for issue in audit["issues"] if issue["severity"] == "error"]
    loader = LessonLoader(ROOT)
    for row in audit["rows"]:
        if row["status"] == "complete":
            assert loader.load(row["subject"], row["topic"])["summary"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_website_renders_structured_lesson():
    lesson = LessonLoader(ROOT).load(*FOUNDATION[0])
    script = r"""
import assert from 'node:assert/strict';
import {renderLesson} from './website/static/js/content-ui.js';
class Element {
  constructor(tag, text = '') { this.tag = tag; this.textContent = text; this.children = []; this.classList = {add: name => ((this.classes ||= new Set()).add(name))}; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = [...nodes]; }
  setAttribute(name, value) { (this.attributes ||= {})[name] = value; }
}
globalThis.document = {createElement: tag => new Element(tag), createElementNS: (_, tag) => new Element(tag), createTextNode: text => new Element('#text', text)};
globalThis.window = {};
const lesson = JSON.parse(process.argv[2]);
const root = new Element('main');
renderLesson(root, lesson);
const flatten = node => [node.textContent, ...node.children.flatMap(flatten)].join(' ');
const text = flatten(root);
for (const value of [lesson.definition, lesson.examples[0].solution_steps[0],
                     lesson.common_mistakes[0].text, lesson.self_check[0].answer,
                     lesson.summary]) assert.ok(text.includes(value), value);
assert.ok(root.children.some(node => node.children.some(child => child.tag === 'details')));
assert.ok(root.children.some(node => node.children.some(child => child.tag === 'svg')));
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-", json.dumps(lesson, ensure_ascii=False)],
        input=script, text=True, capture_output=True, cwd=ROOT, check=False,
    )
    assert result.returncode == 0, result.stderr
