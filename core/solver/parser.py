"""Whitelisted parsers built on the project's safe AST expression parser."""

import ast
import re
import sympy as sp

from core.math_engine import parse_expression


MAX_INPUT_LENGTH = 300
MAX_AST_NODES = 100
MAX_MATRIX_SIDE = 6


def _check_source(source):
    if not isinstance(source, str) or not source.strip():
        raise ValueError("Введите математическое выражение.")
    if len(source) > MAX_INPUT_LENGTH:
        raise ValueError(f"Ввод ограничен {MAX_INPUT_LENGTH} символами.")


def _normalize(source):
    value=source.strip().replace("^","**")
    value=re.sub(r"(?<=[0-9)])\s*(?=[xyz(])","*",value)
    value=re.sub(r"(?<=[xyz)])\s*(?=[0-9])","*",value)
    return value


def parse_safe_expression(source):
    _check_source(source)
    try:
        normalized=_normalize(source)
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Не удалось разобрать математическое выражение.") from exc
    nodes=list(ast.walk(tree))
    if len(nodes) > MAX_AST_NODES:
        raise ValueError("Выражение слишком сложное для интерактивного решения.")
    def depth(node):
        children=list(ast.iter_child_nodes(node))
        return 1 + max((depth(child) for child in children), default=0)
    if depth(tree) > 24:
        raise ValueError("Вложенность выражения слишком велика для интерактивного решения.")
    for node in nodes:
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            exponent=parse_expression(ast.unparse(node.right))
            if exponent.free_symbols or exponent.is_number is not True or exponent.is_real is not True or abs(float(exponent)) > 50:
                raise ValueError("Показатель степени должен быть числовым и по модулю не больше 50.")
    value = parse_expression(normalized)
    if sp.count_ops(value) > 500:
        raise ValueError("Вычислительная сложность выражения превышает безопасный предел.")
    if value.has(sp.zoo,sp.nan,sp.S.ComplexInfinity):
        raise ValueError("Выражение содержит деление на ноль или неопределённость.")
    return value


def parse_equation(source):
    _check_source(source)
    if source.count("=") != 1:
        raise ValueError("Введите одно уравнение с одним знаком равенства.")
    left, right = source.split("=", 1)
    return parse_safe_expression(left), parse_safe_expression(right)


def parse_linear_system(source):
    _check_source(source)
    equations = [part.strip() for part in source.replace("\r", "").replace("\n", ";").split(";") if part.strip()]
    if not 2 <= len(equations) <= MAX_MATRIX_SIDE:
        raise ValueError(f"Введите от 2 до {MAX_MATRIX_SIDE} уравнений, разделённых точкой с запятой или новой строкой.")
    return [parse_equation(equation) for equation in equations]


def parse_numeric_matrix(source):
    _check_source(source)
    try:
        tree = ast.parse(source.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError("Матрицу задайте строками, например [[1, 2], [3, 4]].") from exc
    node = tree.body
    if not isinstance(node, (ast.List, ast.Tuple)) or not node.elts:
        raise ValueError("Ожидается непустая матрица вида [[1, 2], [3, 4]].")
    rows = []
    for row in node.elts:
        if not isinstance(row, (ast.List, ast.Tuple)) or not row.elts:
            raise ValueError("Каждая строка матрицы должна быть непустым списком чисел.")
        values = []
        for item in row.elts:
            expression = ast.unparse(item)
            value = parse_safe_expression(expression)
            if value.free_symbols or value.is_real is not True or value.is_finite is not True:
                raise ValueError("Элементы матрицы должны быть конечными действительными числами.")
            values.append(value)
        rows.append(values)
    width = len(rows[0])
    if len(rows) > MAX_MATRIX_SIDE or width > MAX_MATRIX_SIDE or any(len(row) != width for row in rows):
        raise ValueError(f"Матрица должна быть прямоугольной и иметь не более {MAX_MATRIX_SIDE} строк и столбцов.")
    return sp.Matrix(rows)
