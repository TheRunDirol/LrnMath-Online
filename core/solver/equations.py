"""Linear, quadratic and small-system solving with displayed valid steps."""

import sympy as sp

from .parser import parse_equation, parse_linear_system
from .solution_steps import Solution, SolutionStep
from .algebra import _source_divisions


def _step(action, why, rule, formula):
    return SolutionStep(action, why, rule, str(formula))


def _one_variable(left, right, requested):
    difference = sp.expand(left - right)
    symbols = difference.free_symbols
    if requested not in symbols:
        if len(symbols) == 1:
            requested = next(iter(symbols))
        else:
            raise ValueError("Выберите переменную, относительно которой решается уравнение.")
    if symbols - {requested}:
        raise ValueError("Для этой версии решателя уравнение должно содержать только одну переменную.")
    return requested, difference


def solve_equation(source, variable, degree):
    if source.count("=")!=1:
        raise ValueError("Введите одно уравнение с одним знаком равенства.")
    raw_left,raw_right=source.split("=",1)
    restrictions=_source_divisions(raw_left)[0]+_source_divisions(raw_right)[0]
    if restrictions:
        raise ValueError("Уравнения с переменной в знаменателе пока не поддерживаются: это сохраняет область допустимых значений без потери корней.")
    left, right = parse_equation(source)
    expression = sp.expand(left - right)
    if not expression.free_symbols:
        if sp.simplify(expression) == 0:
            answer = "Все действительные значения переменной"
            verification = "Левая и правая части совпадают при любом значении переменной."
        else:
            answer = "Уравнение не имеет решений"
            verification = "После упрощения получено неверное числовое равенство."
        step = _step("Сравним обе части уравнения.",
                     "После переноса переменных не осталось; проверяем полученное числовое равенство.",
                     "Проверка тождества", answer)
        return Solution("Решение уравнения", source, (step,), answer, verification)
    variable, expression = _one_variable(left, right, sp.Symbol(variable))
    try:
        polynomial = sp.Poly(expression, variable)
    except sp.PolynomialError as exc:
        raise ValueError("Поддерживаются только линейные и квадратные полиномиальные уравнения.") from exc
    actual_degree = polynomial.degree()
    if actual_degree < 1:
        if sp.simplify(expression) == 0:
            raise ValueError("Уравнение тождественно: ему удовлетворяют все значения переменной.")
        raise ValueError("Уравнение не имеет решений.")
    if actual_degree > degree:
        raise ValueError(f"Выбрана операция степени {degree}, а степень уравнения равна {actual_degree}.")
    steps = [_step("Перенесём все слагаемые в левую часть.",
                   "Тогда уравнение будет иметь стандартный вид, равный нулю.",
                   "Равносильное преобразование", f"{expression} = 0")]
    if actual_degree == 1:
        a = polynomial.coeff_monomial(variable)
        b = polynomial.coeff_monomial(1)
        if a == 0:
            raise ValueError("Коэффициент при переменной равен нулю.")
        steps.append(_step("Оставим слагаемое с переменной отдельно.",
                           "Свободный член переносится в правую часть со сменой знака.",
                           "Перенос слагаемого", f"{a}·{variable} = {-b}"))
        root = sp.simplify(-b/a)
        steps.append(_step("Разделим обе части на коэффициент при переменной.",
                           "Деление на ненулевой коэффициент изолирует неизвестную.",
                           "Обратная операция", f"{variable} = {root}"))
        answer = f"{variable} = {root}"
        check = sp.simplify((left-right).subs(variable, root))
        verification = f"Подстановка даёт разность левой и правой частей {check}; равенство подтверждено."
    else:
        a, b, c = polynomial.all_coeffs()
        discriminant = sp.simplify(b**2 - 4*a*c)
        steps.append(_step("Вычислим дискриминант.",
                           "Его знак показывает, сколько действительных корней имеет квадратное уравнение.",
                           "D = b² − 4ac", f"D = ({b})² − 4·({a})·({c}) = {discriminant}"))
        if discriminant.is_negative:
            roots = []
        else:
            roots = sp.solve(expression, variable)
        if not roots:
            answer = "Действительных корней нет"
        else:
            if any(sp.simplify(expression.subs(variable,root))!=0 for root in roots):
                raise ValueError("Найденные корни не прошли подстановочную проверку.")
            steps.append(_step("Подставим коэффициенты в формулу корней.",
                               "При D ≥ 0 квадратное уравнение имеет корни по общей формуле.",
                               "Формула корней квадратного уравнения", "; ".join(f"{variable} = {r}" for r in roots)))
            answer = "; ".join(f"{variable} = {root}" for root in roots)
        verification = "Каждый найденный корень проверен подстановкой в исходное уравнение."
    return Solution("Решение уравнения", source, tuple(steps), answer, verification)


def _matrix_text(matrix):
    return "[" + "; ".join("[" + ", ".join(map(str, matrix.row(i))) + "]" for i in range(matrix.rows)) + "]"


def solve_linear_system(source):
    equations = parse_linear_system(source)
    raw_equations=[part.strip() for part in source.replace("\r","").replace("\n",";").split(";") if part.strip()]
    for equation in raw_equations:
        left,right=equation.split("=",1)
        if _source_divisions(left)[0] or _source_divisions(right)[0]:
            raise ValueError("Системы с переменными в знаменателях пока не поддерживаются.")
    variables = sorted(set().union(*(left.free_symbols | right.free_symbols for left, right in equations)), key=str)
    if not variables or len(variables) > 6:
        raise ValueError("Система должна содержать от 1 до 6 неизвестных.")
    A, b = sp.linear_eq_to_matrix([left-right for left, right in equations], variables)
    if any(not sp.Poly(item, *variables).total_degree() <= 1 for item in A):
        raise ValueError("В системе найдены нелинейные слагаемые; поддерживаются линейные системы.")
    augmented = A.row_join(b)
    steps = [_step("Запишем расширенную матрицу системы.",
                   "Она компактно представляет коэффициенты при неизвестных и свободные члены.",
                   "Матричная запись линейной системы", _matrix_text(augmented))]
    row, pivot_columns = 0, []
    for column in range(len(variables)):
        pivot = next((candidate for candidate in range(row, augmented.rows) if augmented[candidate, column] != 0), None)
        if pivot is None:
            continue
        if pivot != row:
            augmented.row_swap(pivot, row)
            steps.append(_step(f"Поменяем местами строки {pivot+1} и {row+1}.",
                               "Перестановка уравнений не меняет множество решений.", "Элементарное преобразование строк", _matrix_text(augmented)))
        divisor = augmented[row, column]
        if divisor != 1:
            augmented.row_op(row, lambda value, j: sp.cancel(value / divisor))
            steps.append(_step(f"Разделим строку {row+1} на ведущий элемент {divisor}.",
                               "Нормируем ведущий коэффициент к единице.", "Элементарное преобразование строк", _matrix_text(augmented)))
        for other in range(augmented.rows):
            if other != row and augmented[other, column] != 0:
                factor = augmented[other, column]
                augmented.row_op(other, lambda value, j, f=factor: sp.cancel(value - f*augmented[row, j]))
                steps.append(_step(f"Обнулим коэффициент в строке {other+1} с помощью строки {row+1}.",
                                   "Линейная комбинация строк сохраняет множество решений и упрощает систему.",
                                   "Элементарное преобразование строк", _matrix_text(augmented)))
        pivot_columns.append(column); row += 1
        if row == augmented.rows:
            break
    coefficient_rank = A.rank()
    inconsistent = any(all(augmented[i, j] == 0 for j in range(len(variables))) and augmented[i, -1] != 0 for i in range(augmented.rows))
    if inconsistent:
        answer = "Решений нет: получено противоречивое равенство 0 = ненулевое число."
    else:
        solution_set = sp.linsolve((A, b), variables)
        values=next(iter(solution_set))
        if len(values)==len(variables) and any(sp.simplify(value)!=0 for value in A*sp.Matrix(values)-b):
            raise ValueError("Решение системы не прошло подстановочную проверку.")
        if coefficient_rank==len(variables) and len(values)==len(variables):
            answer=", ".join(f"{variable} = {value}" for variable,value in zip(variables,values))
        else:
            answer = str(solution_set)
        if coefficient_rank < len(variables):
            answer += " (бесконечно много решений с параметрами)"
    steps.append(_step("Считаем ранг и записываем множество решений.",
                       "Ранг сравнивается с числом неизвестных: это отличает единственное решение от семейства решений.",
                       "Теорема Кронекера — Капелли", answer))
    return Solution("Решение системы линейных уравнений", source, tuple(steps), answer,
                    "Решение проверено подстановкой в исходную систему." if not inconsistent else "Противоречие подтверждается приведённой матрицей.")
