"""Local mathematical checks for generated, machine-marked practice items."""

import json
import re
import ast

import sympy as sp

from core.ai_models import GeneratedQuestion, GeneratedQuestionSet
from core.math_engine import equivalent, parse_expression
from core.solver.parser import parse_numeric_matrix, parse_equation


def _flat(value):
    return re.sub(r"\s+", "", value).replace("×", "*").replace("−", "-")


def _numeric_expression(value):
    text=str(value).strip().strip("$")
    if text.startswith(r"\(") and text.endswith(r"\)"):text=text[2:-2]
    if text.startswith(r"\[") and text.endswith(r"\]"):text=text[2:-2]
    text=text.replace("−","-").replace("×","*").replace(r"\cdot","*").replace(r"\times","*")
    text=text.replace(r"\left","").replace(r"\right","").replace(r"\,","").replace(r"\;","")
    text=re.sub(r"\\(?:dfrac|tfrac|frac)\{([^{}]+)\}\{([^{}]+)\}",r"((\1)/(\2))",text)
    text=re.sub(r"\\sqrt\{([^{}]+)\}",r"sqrt(\1)",text)
    text=re.sub(r"\\(?:mathrm|operatorname|text)\{([^{}]+)\}",r"\1",text)
    text=text.replace(r"\pi","pi").replace("{","(").replace("}",")")
    return parse_expression(text)


def _matrix_from_latex(prompt):
    """Read numeric matrices written with common LaTeX matrix environments."""
    pattern = re.compile(
        r"\\begin\{(?:p|b|B|v|V)?matrix\}(.*?)\\end\{(?:p|b|B|v|V)?matrix\}", re.S
    )
    for match in pattern.finditer(prompt):
        raw_rows = re.split(r"\\\\(?:\[[^\]]*\])?|\\cr", match.group(1))
        rows = []
        try:
            for raw_row in raw_rows:
                if not raw_row.strip():
                    continue
                rows.append([parse_expression(cell.strip()) for cell in raw_row.split("&")])
            if rows and all(len(row) == len(rows) for row in rows):
                yield sp.Matrix(rows)
        except Exception:
            continue


def _matrix_from_brackets(prompt):
    """Read Python-style nested lists, including compact matrices in prose."""
    starts = [index for index, char in enumerate(prompt) if char == "["]
    for start in starts:
        depth = 0
        for end in range(start, len(prompt)):
            if prompt[end] == "[":
                depth += 1
            elif prompt[end] == "]":
                depth -= 1
                if depth == 0:
                    candidate = prompt[start:end + 1]
                    if "[" in candidate[1:]:
                        try:
                            value = ast.literal_eval(candidate)
                            if isinstance(value, (list, tuple)) and value and all(isinstance(row, (list, tuple)) for row in value):
                                rows = [[parse_expression(str(cell)) for cell in row] for row in value]
                                if len(rows) == len(rows[0]) and all(len(row) == len(rows) for row in rows):
                                    yield sp.Matrix(rows)
                        except Exception:
                            pass
                    break


def _matrix_matches_prompt(matrix, prompt):
    text = prompt.casefold()
    if not any(word in text for word in ("матриц", "определител", "det")):
        return False
    return any(candidate == matrix for candidate in (*_matrix_from_latex(prompt), *_matrix_from_brackets(prompt)))


def verify_question(question: GeneratedQuestion, *, subject, topic):
    """Compute the answer independently and reject malformed/ambiguous problems."""
    if question.subject_id != __import__("core.lesson_ids", fromlist=["stable_id"]).stable_id(subject):
        raise ValueError("Неверный ID дисциплины.")
    if question.topic_id != __import__("core.lesson_ids", fromlist=["stable_id"]).stable_id(topic):
        raise ValueError("Неверный ID темы.")
    verification = question.verification
    kind = verification.get("kind")
    if kind == "expression_value":
        expression = verification.get("expression")
        if not isinstance(expression, str) or not expression.strip() or len(expression) > 200:
            raise ValueError("Некорректное выражение для проверки.")
        expr = parse_expression(expression)
        if expr.free_symbols: raise ValueError("Проверяемое выражение должно быть числовым.")
        if _flat(expression) not in _flat(question.prompt):
            raise ValueError("Условие не содержит выражение, по которому построена локальная проверка.")
        computed = sp.simplify(expr)
    elif kind == "determinant":
        raw = verification.get("matrix")
        if not isinstance(raw, list) or not 2 <= len(raw) <= 4:
            raise ValueError("Некорректная матрица для вычисления определителя.")
        matrix = parse_numeric_matrix(json.dumps(raw))
        if matrix.rows != matrix.cols or matrix.rows != len(raw):
            raise ValueError("Матрица определителя должна быть квадратной.")
        if any(value.free_symbols for value in matrix): raise ValueError("Матрица должна быть числовой.")
        if not _matrix_matches_prompt(matrix, question.prompt):
            raise ValueError("Условие не соответствует матрице из локальной проверки.")
        computed = sp.simplify(matrix.det())
    elif kind == "linear_equation":
        equation=verification.get("equation")
        if not isinstance(equation,str) or not equation.strip() or len(equation)>180:
            raise ValueError("Некорректное уравнение для проверки.")
        if _flat(equation) not in _flat(question.prompt) or not any(word in question.prompt.casefold() for word in ("решите", "решение", "корень")):
            raise ValueError("Условие не содержит уравнение из локальной проверки.")
        left,right=parse_equation(equation); x=sp.Symbol("x")
        if (left-right).free_symbols-{x}:raise ValueError("Поддерживается только уравнение с одной переменной x.")
        roots=sp.solveset(left-right,x,domain=sp.S.Reals)
        if not isinstance(roots,sp.FiniteSet) or len(roots)!=1:
            raise ValueError("Уравнение должно иметь ровно один действительный корень.")
        computed=sp.simplify(next(iter(roots)))
    elif kind == "expression_choice":
        target_source=verification.get("target")
        if not isinstance(target_source,str) or not target_source.strip() or _flat(target_source) not in _flat(question.prompt):
            raise ValueError("Целевое значение выбора не совпадает с условием.")
        if question.answer_type not in {"choice","multi_choice"} or not any(word in question.prompt.casefold() for word in ("равн", "значени")):
            raise ValueError("Задание на выбор ответа сформулировано некорректно.")
        target=_numeric_expression(target_source)
        if target.free_symbols:raise ValueError("Целевое значение должно быть числом.")
        correct=[]
        for option in question.options:
            value=_numeric_expression(option["text"])
            if value.free_symbols:raise ValueError("Проверяемые выражения должны быть числовыми.")
            if sp.simplify(value-target)==0:correct.append(option["id"])
        expected={part.strip() for part in question.expected_answer.split("|") if part.strip()}
        expected_correct={question.expected_answer} if question.answer_type=="choice" else expected
        if not correct or set(correct)!=expected_correct:
            raise ValueError("Правильные варианты не совпадают с локальным вычислением.")
        if len(expected)!=len(correct):raise ValueError("Варианты содержат неоднозначные эквивалентные ответы.")
        if question.answer_type=="multi_choice":
            if {part.strip() for part in question.final_answer.split("|") if part.strip()} != expected:
                raise ValueError("Итоговый ответ не совпадает с проверенным набором вариантов.")
        elif sp.simplify(_numeric_expression(question.final_answer)-target)!=0:
            raise ValueError("Итоговый ответ не совпадает с локальным вычислением.")
        return "|".join(sorted(correct))
    else:
        raise ValueError("Для этого типа нет локального проверяющего правила.")

    if question.answer_type == "numeric":
        if not equivalent(str(computed), question.expected_answer):
            raise ValueError("Ответ Gemini не совпадает с результатом локального вычисления.")
        if sp.simplify(_numeric_expression(question.final_answer)-computed)!=0:
            raise ValueError("Итоговый ответ в решении не совпадает с локальным вычислением.")
    else:
        expected_ids={part.strip() for part in question.expected_answer.split("|") if part.strip()}
        correct_ids=set()
        for option in question.options:
            if sp.simplify(_numeric_expression(option["text"])-computed)==0:
                correct_ids.add(option["id"])
        if question.answer_type=="multi_choice":
            if not correct_ids or correct_ids!=expected_ids:
                raise ValueError("Набор правильных вариантов не совпадает с локальным вычислением.")
        elif len(expected_ids)!=1 or correct_ids!=expected_ids:
            raise ValueError("Правильный вариант не совпадает с локально вычисленным ответом.")
        if sp.simplify(_numeric_expression(question.final_answer)-computed)!=0:
            raise ValueError("Итоговый ответ в разборе не совпадает с локальным вычислением.")
        if question.answer_type!="multi_choice" and len(correct_ids) != 1:
            raise ValueError("Варианты содержат несколько математически равных правильных ответов.")
    return str(computed)


def validate_generated_set(payload, *, subject, topic, minimum=1, maximum=10):
    result = GeneratedQuestionSet.from_dict(payload, subject=subject, topic=topic, minimum=minimum, maximum=maximum)
    for question in result.questions:
        verify_question(question, subject=subject, topic=topic)
    return result
