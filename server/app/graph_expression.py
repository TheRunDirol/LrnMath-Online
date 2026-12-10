"""Small, non-eval mathematical expression evaluator for question graphs."""
import ast
import math
import operator


_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.Pow: operator.pow}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {name: getattr(math, name) for name in ("sin", "cos", "tan", "sqrt", "log", "exp")}
_FUNCTIONS["abs"] = abs


def evaluate(expression, x):
    if not isinstance(expression, str) or len(expression) > 300:
        raise ValueError("Некорректное выражение графика")
    source = expression.strip().replace("^", "**")
    if not source:
        raise ValueError("Введите выражение y=f(x)")
    tree = ast.parse(source, mode="eval")

    def visit(node, depth=0):
        if depth > 32:
            raise ValueError("Слишком сложное выражение")
        if isinstance(node, ast.Expression):
            return visit(node.body, depth + 1)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id == "x": return float(x)
            if node.id == "pi": return math.pi
            if node.id == "e": return math.e
            raise ValueError("Допустимы только x, pi и e")
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            left, right = visit(node.left, depth + 1), visit(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("Степень должна быть от −12 до 12")
            result = _BINARY[type(node.op)](left, right)
            if not math.isfinite(result) or abs(result) > 1e12:
                raise ValueError("График выходит за числовой диапазон")
            return result
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](visit(node.operand, depth + 1))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS and len(node.args) == 1 and not node.keywords:
            result = _FUNCTIONS[node.func.id](visit(node.args[0], depth + 1))
            if not math.isfinite(result): raise ValueError("Функция не определена в выбранном диапазоне")
            return result
        raise ValueError("Используйте числа, x, арифметические действия и sin/cos/tan/sqrt/abs/log/exp")

    return visit(tree)
