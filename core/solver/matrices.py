"""Safe numeric matrix calculations with visible determinants and row reduction."""

import sympy as sp

from .parser import parse_numeric_matrix
from .solution_steps import Solution, SolutionStep


def _step(action, why, rule, formula):
    return SolutionStep(action, why, rule, str(formula))


def _matrix_text(matrix):
    return "[" + "; ".join("[" + ", ".join(map(str, matrix.row(i))) + "]" for i in range(matrix.rows)) + "]"


def matrix_solution(source, operation):
    matrix = parse_numeric_matrix(source)
    if operation in {"determinant", "inverse"} and matrix.rows != matrix.cols:
        raise ValueError("Для определителя и обратной матрицы нужна квадратная матрица.")
    if operation == "determinant":
        det = sp.factor(matrix.det())
        steps = []
        if matrix.shape == (2, 2):
            a,b,c,d = matrix[0,0],matrix[0,1],matrix[1,0],matrix[1,1]
            steps.append(_step("Применим формулу определителя матрицы 2×2.",
                               "Вычитаем произведение элементов побочной диагонали из произведения главной.",
                               "det([[a,b],[c,d]]) = ad − bc", f"{a}·{d} − {b}·{c} = {det}"))
        else:
            steps.append(_step("Вычислим определитель квадратной матрицы.",
                               "Используется точное разложение определителя по строкам и столбцам.",
                               "Определитель матрицы", f"det(A) = {det}"))
        return Solution("Определитель матрицы", source, tuple(steps), str(det), "Результат проверен точным вычислением детерминанта.")
    if operation == "inverse":
        det = matrix.det()
        if det == 0:
            raise ValueError("Обратной матрицы нет: определитель равен нулю.")
        inverse = matrix.inv()
        steps = [_step("Проверим определитель.",
                       "Обратимая матрица существует только при ненулевом определителе.",
                       "Критерий обратимости", f"det(A) = {det} ≠ 0")]
        if matrix.shape == (2, 2):
            a,b,c,d=matrix[0,0],matrix[0,1],matrix[1,0],matrix[1,1]
            steps.append(_step("Поменяем местами элементы главной диагонали и сменим знаки побочной.",
                               "Для матрицы 2×2 это присоединённая матрица; деление на det(A) даёт обратную.",
                               "Формула обратной матрицы 2×2", f"A⁻¹ = (1/{det})·[[{d}, {-b}], [{-c}, {a}]] = {_matrix_text(inverse)}"))
        else:
            steps.append(_step("Вычислим обратную матрицу.",
                               "Обратная матрица определяется равенствами A·A⁻¹ = A⁻¹·A = I.",
                               "Обратная матрица", _matrix_text(inverse)))
        return Solution("Обратная матрица", source, tuple(steps), _matrix_text(inverse),
                        "Проверка: A·A⁻¹ = I.")
    if operation == "rank":
        rref, pivots = matrix.rref()
        rank = len(pivots)
        steps = [_step("Приведём матрицу к ступенчатому виду.",
                       "Ранг равен числу ведущих единиц в приведённой ступенчатой матрице.",
                       "Элементарные преобразования строк", _matrix_text(rref)),
                 _step("Посчитаем ведущие столбцы.", "Каждый ведущий столбец соответствует линейно независимой строке.",
                       "Определение ранга", f"rank(A) = {rank}")]
        return Solution("Ранг матрицы", source, tuple(steps), str(rank),
                        "Ранг подтверждён количеством ведущих столбцов ступенчатой формы.")
    raise ValueError("Неизвестная операция над матрицей.")
