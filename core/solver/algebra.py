"""Explicit algebra transformation steps for supported expression patterns."""

import ast
import sympy as sp

from .parser import parse_safe_expression, _normalize
from .solution_steps import Solution, SolutionStep


def _step(action, why, rule, formula):
    return SolutionStep(action, why, rule, str(formula))


def _source_divisions(source):
    tree=ast.parse(_normalize(source),mode="eval")
    divisions=[node for node in ast.walk(tree) if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div)]
    result=[]
    for node in divisions:
        denominator=parse_safe_expression(ast.unparse(node.right))
        symbols=sorted(denominator.free_symbols,key=str)
        if len(symbols)==1:
            for root in sp.solve(denominator,symbols[0]): result.append((symbols[0],root))
    top=tree.body
    fraction=None
    if isinstance(top,ast.BinOp) and isinstance(top.op,ast.Div):
        fraction=(parse_safe_expression(ast.unparse(top.left)),parse_safe_expression(ast.unparse(top.right)))
    return list(dict.fromkeys(result)),fraction


def simplify_expression(source):
    expr = parse_safe_expression(source)
    restrictions,fraction = _source_divisions(source)
    symbols = sorted(expr.free_symbols, key=str)
    numerator, denominator = fraction if fraction is not None else sp.fraction(sp.together(expr))
    factored_num, factored_den = sp.factor(numerator), sp.factor(denominator)
    steps = []
    if factored_num != numerator or factored_den != denominator:
        steps.append(_step("Разложим числитель и знаменатель на множители.",
                           "Общие множители станут заметны после факторизации.",
                           "Разложение на множители", f"({factored_num}) / ({factored_den})"))
    result = sp.cancel(expr)
    common=sp.gcd(factored_num,factored_den) if fraction is not None else sp.Integer(1)
    if common != 1 and fraction is not None:
        reduced=sp.cancel(factored_num/factored_den)
        roots=" and ".join(f"{symbol} ≠ {root}" for symbol,root in restrictions) or "на исходной области определения"
        steps.append(_step(f"Сократим общий множитель {common}.",
                           "Сокращение упрощает дробь, но запрещённое значение знаменателя нужно сохранить.",
                           "Сокращение дроби", f"({factored_num})/({factored_den}) = {reduced}; {roots}"))
    elif result != expr:
        steps.append(_step("Сократим общий множитель.",
                           "Сокращение упрощает запись, сохраняя значение при ненулевом сокращаемом множителе.",
                           "Сокращение дроби", result))
    if restrictions:
        condition = ", ".join(f"{symbol} ≠ {root}" for symbol,root in restrictions)
        steps.append(_step("Сохраним ограничение области определения.",
                           "Исходный знаменатель обращался в ноль в исключённой точке, даже если множитель сократился.",
                           "Область определения исходного выражения", condition))
    if not steps:
        steps.append(_step("Проверим каноническую форму выражения.",
                           "Ввод уже находится в упрощённой форме.", "Алгебраическое упрощение", result))
    answer = str(result) + (f", при {', '.join(f'{symbol} ≠ {root}' for symbol,root in restrictions)}" if restrictions else "")
    return Solution("Упрощение", source, tuple(steps), answer,
                    "Преобразование проверено символьным упрощением разности на исходной области определения.")


def expand_expression(source):
    expr = parse_safe_expression(source)
    expanded = sp.expand(expr)
    restrictions,_=_source_divisions(source)
    steps=[_step("Раскроем скобки.", "Умножим каждый член на каждый член и соберём подобные слагаемые.",
                 "Распределительный закон", expanded)]
    if restrictions:
        steps.append(_step("Сохраним область определения исходного ввода.",
                           "Алгебраическая форма не отменяет точки, где исходный знаменатель был нулём.",
                           "Ограничения области определения", ", ".join(f"{s} ≠ {r}" for s,r in restrictions)))
    answer=str(expanded)+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
    return Solution("Раскрытие скобок", source, tuple(steps), answer, "Раскрытие проверено SymPy.")


def factor_expression(source):
    expr = parse_safe_expression(source)
    factored = sp.factor(expr)
    restrictions,_=_source_divisions(source)
    steps=[_step("Найдём общий множитель или стандартную факторизацию.",
                 "Произведение множителей удобнее для анализа корней и сокращения дробей.",
                 "Разложение на множители", factored)]
    if restrictions:
        steps.append(_step("Сохраним область определения исходного ввода.",
                           "Факторизация не делает определёнными значения, при которых исходный знаменатель был нулём.",
                           "Ограничения области определения", ", ".join(f"{s} ≠ {r}" for s,r in restrictions)))
    answer=str(factored)+(f", при {', '.join(f'{s} ≠ {r}' for s,r in restrictions)}" if restrictions else "")
    return Solution("Разложение на множители", source, tuple(steps), answer, "Разложение проверено раскрытием множителей.")
