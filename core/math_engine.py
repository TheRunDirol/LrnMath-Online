"""Safe symbolic calculations used by practice and Math Lab."""
import ast
import sympy as sp

X, Y, Z = sp.symbols("x y z")
_ALLOWED = {"x": X, "y": Y, "z": Z, "pi": sp.pi, "E": sp.E,
            "sin": sp.sin, "cos": sp.cos, "tan": sp.tan,
            "asin": sp.asin, "acos": sp.acos, "atan": sp.atan,
            "sqrt": sp.sqrt, "log": sp.log, "exp": sp.exp,
            "abs": sp.Abs}

def parse_expression(source: str):
    """Parse arithmetic and common functions without eval or arbitrary Python."""
    source = source.strip().replace("^", "**")
    if not source or len(source) > 300:
        raise ValueError("Введите выражение длиной до 300 символов.")
    try:
        tree = ast.parse(source, mode="eval")
    except SyntaxError as exc:
        raise ValueError("Не удалось разобрать выражение.") from exc
    def convert(node):
        if isinstance(node, ast.Expression): return convert(node.body)
        if isinstance(node, ast.Constant) and type(node.value) is int: return sp.Integer(node.value)
        if isinstance(node, ast.Constant) and type(node.value) is float: return sp.Float(node.value)
        if isinstance(node, ast.Name) and node.id in _ALLOWED:
            item = _ALLOWED[node.id]
            if callable(item): raise ValueError(f"Функцию {node.id} нужно вызвать с аргументом.")
            return item
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow)):
            a, b = convert(node.left), convert(node.right)
            return {ast.Add: lambda: a+b, ast.Sub: lambda: a-b, ast.Mult: lambda: a*b,
                    ast.Div: lambda: a/b, ast.Pow: lambda: a**b}[type(node.op)]()
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            a = convert(node.operand); return a if isinstance(node.op, ast.UAdd) else -a
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED and callable(_ALLOWED[node.func.id]) and len(node.args) == 1 and not node.keywords:
            return _ALLOWED[node.func.id](convert(node.args[0]))
        raise ValueError("Допустимы числа, x/y/z, арифметика и функции sin, cos, sqrt, log, exp.")
    return convert(tree)

def parse_real_number(source: str):
    """Parse one finite real number using the same restricted AST grammar.

    Variables and all Python syntax outside ``parse_expression``'s explicit
    whitelist are rejected. This is suitable for values entered in Math Lab.
    """
    value = parse_expression(source)
    if value.free_symbols:
        raise ValueError("Введите числовое значение без переменных.")
    if value.is_number is not True or value.is_real is not True or value.is_finite is not True:
        raise ValueError("Введите конечное действительное число.")
    return value

def calculate(source: str) -> str:
    return str(sp.simplify(parse_expression(source)))

def derivative(source: str, variable: str = "x") -> str:
    symbol = {"x": X, "y": Y, "z": Z}.get(variable)
    if symbol is None: raise ValueError("Переменная должна быть x, y или z.")
    return str(sp.diff(parse_expression(source), symbol))

def integrate(source: str, variable: str = "x") -> str:
    symbol = {"x": X, "y": Y, "z": Z}.get(variable)
    if symbol is None: raise ValueError("Переменная должна быть x, y или z.")
    return str(sp.integrate(parse_expression(source), symbol))

def equivalent(left: str, right: str) -> bool:
    def excluded_factors(source):
        tree=ast.parse(source.strip().replace("^","**"),mode="eval")
        factors=set()
        for node in ast.walk(tree):
            if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
                denominator=parse_expression(ast.unparse(node.right))
                if not denominator.free_symbols:
                    if denominator == 0:return None
                    continue
                _,parts=sp.factor_list(denominator)
                for factor,_power in parts:
                    symbols=sorted(factor.free_symbols,key=str)
                    if len(symbols)==1:
                        zeros=sp.solveset(factor,symbols[0],domain=sp.S.Reals)
                        if zeros is sp.EmptySet:
                            continue
                    try:
                        poly=sp.Poly(factor,*symbols)
                        factor=sp.cancel(factor/poly.LC())
                    except (sp.PolynomialError,ValueError,ZeroDivisionError):
                        factor=sp.factor(factor)
                    factors.add(sp.srepr(sp.factor(factor)))
        return frozenset(factors)
    try:
        left_domain=excluded_factors(left)
        right_domain=excluded_factors(right)
        if left_domain is None or right_domain is None or left_domain != right_domain:
            return False
        return sp.simplify(parse_expression(left) - parse_expression(right)) == 0
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError): return False
