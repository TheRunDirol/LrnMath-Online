"""Operation dispatch for the safe, local Math Lab solution service."""

import sympy as sp

from .algebra import expand_expression, factor_expression, simplify_expression
from .calculus import (definite_integral_solution, derivative_solution, indefinite_integral_solution,
                       limit_solution, substitution_solution)
from .equations import solve_equation, solve_linear_system
from .matrices import matrix_solution


OPERATIONS = {
    "simplify": "Упростить выражение",
    "expand": "Раскрыть скобки",
    "factor": "Разложить на множители",
    "linear_equation": "Решить линейное уравнение",
    "quadratic_equation": "Решить квадратное уравнение",
    "linear_system": "Решить систему линейных уравнений",
    "derivative": "Найти производную",
    "integral": "Найти неопределённый интеграл",
    "definite_integral": "Вычислить определённый интеграл",
    "limit": "Найти предел",
    "substitution": "Подставить значение",
    "determinant": "Найти определитель",
    "inverse": "Найти обратную матрицу",
    "rank": "Найти ранг матрицы",
}


def solve(operation, source, *, variable="x", value="2", lower="0", upper="1", point="0", direction="оба направления"):
    """Return a structured result; raw input is only sent to safe AST parsers."""
    if operation not in OPERATIONS:
        raise ValueError("Выберите поддерживаемую математическую операцию.")
    source = source.strip()
    if not source:
        raise ValueError("Введите выражение или матрицу.")
    if len(source) > 300:
        raise ValueError("Ввод ограничен 300 символами.")
    if operation == "simplify": return simplify_expression(source)
    if operation == "expand": return expand_expression(source)
    if operation == "factor": return factor_expression(source)
    if operation == "linear_equation": return solve_equation(source, variable, 1)
    if operation == "quadratic_equation": return solve_equation(source, variable, 2)
    if operation == "linear_system": return solve_linear_system(source)
    if operation == "derivative": return derivative_solution(source, variable)
    if operation == "integral": return indefinite_integral_solution(source, variable)
    if operation == "definite_integral": return definite_integral_solution(source, variable, lower, upper)
    if operation == "limit": return limit_solution(source, variable, point, direction)
    if operation == "substitution": return substitution_solution(source, variable, value)
    return matrix_solution(source, operation)
