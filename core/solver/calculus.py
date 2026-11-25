"""Step builders for polynomial calculus and honest fallback results."""

import sympy as sp

from core.math_engine import parse_real_number
from .parser import parse_safe_expression
from .algebra import _source_divisions
from .solution_steps import Solution, SolutionStep


def _step(action, why, rule, formula):
    return SolutionStep(action, why, rule, str(formula))


def _symbol(name):
    if name not in {"x", "y", "z"}:
        raise ValueError("Переменная должна быть x, y или z.")
    return sp.Symbol(name)


def derivative_solution(source, variable):
    symbol = _symbol(variable); expr = parse_safe_expression(source); result = sp.diff(expr, symbol)
    restrictions,_=_source_divisions(source)
    try:
        polynomial = sp.Poly(expr, symbol)
    except sp.PolynomialError:
        polynomial = None
    if polynomial is not None:
        steps = []
        for (power,), coefficient in polynomial.terms():
            term = coefficient * symbol**power
            derived = sp.Integer(0) if power == 0 else coefficient * power * symbol**(power-1)
            rule = "constant_derivative" if power == 0 else "power_derivative"
            action = "Возьмём производную слагаемого." if power else "Уберём постоянное слагаемое при дифференцировании."
            why = "Для степени коэффициент умножается на показатель, а показатель уменьшается на единицу." if power else "Число не меняется при изменении переменной."
            steps.append(_step(action, why, rule, f"d/d{symbol} ({term}) = {derived}"))
        if sp.simplify(sum((sp.diff(coef*symbol**power,symbol) for (power,),coef in polynomial.terms()),sp.Integer(0))-result)!=0:
            raise ValueError("Шаги разложения производной не прошли символьную проверку.")
        steps.append(_step("Сложим производные слагаемых.",
                           "Производная суммы равна сумме производных.", "sum", result))
        answer=str(result)+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
        return Solution("Нахождение производной", source, tuple(steps), answer,
                        "Результат проверен сравнением с символьной производной SymPy.")
    steps = (_step("Вычислим производную допустимым правилом.",
                   "Результат вычислен точно; подробная цепочка для этого сочетания функций пока не описана.",
                   "Символьное дифференцирование", result),)
    answer=str(result)+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
    return Solution("Нахождение производной", source, steps, answer,
                    "Результат проверен символьным дифференцированием.",
                    "Для этого типа композиции пока не построено проверенное пошаговое объяснение.")


def _polynomial_antiderivative(expr, symbol):
    polynomial = sp.Poly(expr, symbol)
    result_terms = []
    steps = []
    for (power,), coefficient in polynomial.terms():
        if power == -1:
            raise ValueError("Для члена x⁻¹ используется ln|x|; этот случай требует отдельного разбора.")
        antiderivative = coefficient * symbol**(power+1) / (power+1)
        result_terms.append(antiderivative)
        steps.append(_step("Интегрируем слагаемое по правилу степени.",
                           "К показателю прибавляем единицу и делим на новый показатель.",
                           "power_integral", f"∫({coefficient*symbol**power}) d{symbol} = {antiderivative}"))
    return sp.expand(sum(result_terms, sp.Integer(0))), steps


def indefinite_integral_solution(source, variable):
    symbol = _symbol(variable); expr = parse_safe_expression(source)
    restrictions,_=_source_divisions(source)
    try:
        result, steps = _polynomial_antiderivative(expr, symbol)
    except sp.PolynomialError:
        result = sp.integrate(expr, symbol)
        if result.has(sp.Integral) or sp.simplify(sp.diff(result,symbol)-expr)!=0:
            raise ValueError("Не удалось получить и проверить первообразную для этого выражения.")
        steps = [_step("Найдём первообразную.",
                       "Интеграл вычислен символически; подробная цепочка для этого вида функции пока не поддерживается.",
                       "Символьное интегрирование", result)]
        answer=f"{result} + C"+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
        return Solution("Неопределённый интеграл", source, tuple(steps), answer,
                        "Проверка выполнена дифференцированием первообразной.",
                        "Для этого типа функции пока нет проверенного пошагового объяснения.")
    steps.append(_step("Добавим произвольную константу C.",
                       "Производная любой постоянной равна нулю, поэтому все первообразные отличаются на константу.",
                       "Семейство первообразных", f"{result} + C"))
    if sp.simplify(sp.diff(result,symbol)-expr)!=0:
        raise ValueError("Найденная первообразная не прошла символьную проверку.")
    answer=f"{result} + C"+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
    return Solution("Неопределённый интеграл", source, tuple(steps), answer,
                    "Производная найденной первообразной совпадает с подынтегральной функцией.")


def definite_integral_solution(source, variable, lower, upper):
    symbol = _symbol(variable); expr = parse_safe_expression(source)
    a, b = parse_real_number(lower), parse_real_number(upper)
    restrictions,_fraction=_source_divisions(source)
    for restricted_symbol,root in restrictions:
        if restricted_symbol == symbol and root.is_real is True and bool(min(a,b)<root<max(a,b)):
            raise ValueError(f"Подынтегральное выражение не определено внутри интервала: {symbol} = {root}.")
    try:
        primitive, steps = _polynomial_antiderivative(expr, symbol)
    except sp.PolynomialError:
        primitive = sp.integrate(expr, symbol)
        if primitive.has(sp.Integral) or sp.simplify(sp.diff(primitive,symbol)-expr)!=0:
            raise ValueError("Не удалось получить и проверить первообразную для вычисления интеграла.")
        steps = [_step("Найдём первообразную символически.",
                       "После этого определённый интеграл вычисляется подстановкой верхней и нижней границ.",
                       "Первообразная", primitive)]
    at_upper, at_lower = sp.simplify(primitive.subs(symbol, b)), sp.simplify(primitive.subs(symbol, a))
    value = sp.simplify(at_upper-at_lower)
    direct=sp.integrate(expr,(symbol,a,b))
    if direct.has(sp.Integral) or direct.has(sp.zoo,sp.nan,sp.S.ComplexInfinity) or direct.is_finite is False:
        raise ValueError("Определённый интеграл расходится или не вычислен на выбранных пределах.")
    if sp.simplify(value-direct)!=0:
        raise ValueError("Вычисление по первообразной не совпало с прямой проверкой.")
    steps.append(_step("Подставим пределы интегрирования.",
                       "Вычтем значение первообразной на нижнем пределе из значения на верхнем.",
                       "fundamental_theorem", f"F({b}) − F({a}) = ({at_upper}) − ({at_lower}) = {value}"))
    return Solution("Определённый интеграл", source, tuple(steps), str(value),
                    "Значение проверено прямым вычислением определённого интеграла.",
                    "Для несобственных и разрывных интегралов нужна отдельная проверка сходимости.")


def limit_solution(source, variable, point, direction="оба направления"):
    symbol = _symbol(variable); expr = parse_safe_expression(source); point_value = parse_real_number(point)
    dir_map = {"оба направления": "+-", "справа": "+", "слева": "-"}
    if direction not in dir_map:
        raise ValueError("Выберите двухсторонний предел, предел справа или слева.")
    value = sp.limit(expr, symbol, point_value, dir=dir_map[direction])
    if value is sp.nan:
        raise ValueError("Предел не определён для указанного выражения и направления.")
    step = _step("Исследуем поведение функции при приближении к точке.",
                 "Предел зависит от значений в проколотой окрестности, а не только от значения в точке.",
                 "limit", f"lim({symbol} → {point_value}) = {value}")
    return Solution("Вычисление предела", source, (step,), str(value),
                    "Предел вычислен символьным методом SymPy.",
                    "Для сложных разрывных функций пошаговое преобразование может быть не поддержано.")


def substitution_solution(source, variable, value):
    symbol = _symbol(variable); expr = parse_safe_expression(source); number = parse_real_number(value)
    restrictions,_=_source_divisions(source)
    if any(restricted_symbol==symbol and sp.simplify(number-root)==0 for restricted_symbol,root in restrictions):
        raise ValueError(f"Подстановка x={number} попадает в точку, исключённую исходным знаменателем.")
    result = sp.simplify(expr.subs(symbol, number))
    if result.has(sp.zoo, sp.nan, sp.S.ComplexInfinity) or result.is_finite is False:
        raise ValueError("Подстановка приводит к делению на ноль или неопределённому значению.")
    step = _step("Подставим значение переменной.",
                 "Заменяем только выбранную переменную и выполняем числовые действия.",
                 "substitution", f"{symbol} = {number} ⇒ {expr.subs(symbol, number)} = {result}")
    answer=str(result)+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
    return Solution("Подстановка значения", source, (step,), answer, "Подстановка проверена символьной подстановкой.")
