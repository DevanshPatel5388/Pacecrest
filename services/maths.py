"""Works out a typed sum. Only numbers and arithmetic are understood; nothing is executed."""
import ast
import operator
import re

DOES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def value_of(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in DOES:
        return DOES[type(node.op)](value_of(node.operand))
    if isinstance(node, ast.BinOp):
        left, right = value_of(node.left), value_of(node.right)
        if isinstance(node.op, ast.Pow):
            if abs(right) > 64 or abs(left) > 1e6:
                raise ValueError("Too large")
            return left ** right
        if type(node.op) in DOES:
            return DOES[type(node.op)](left, right)
    raise ValueError("Not a sum")


def answer(text):
    """@return the result as text, or "" when this is not a sum. Knows 15% of 80, x, \u00d7, \u00f7 and ^."""
    text = text.strip().rstrip("=").strip()
    if not text or len(text) > 120 or not re.search(r"\d\D*[-+*/x\u00d7\u00f7^%]", text):
        return ""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"%\s*of\b", "/100*", text, flags=re.I)
    text = re.sub(r"%(?!\s*[\d(.])", "/100", text)
    text = re.sub(r"(?<=[\d)\s])x(?=[\d(\s])", "*", text, flags=re.I)
    text = text.replace("\u00d7", "*").replace("\u00f7", "/").replace("^", "**")
    if not re.fullmatch(r"[\d\s.+\-*/%()]+", text):
        return ""
    try:
        result = value_of(ast.parse(text.strip(), mode="eval").body)
        if isinstance(result, complex) or abs(result) > 1e300:
            return ""
        if isinstance(result, float):
            result = float(f"{result:.12g}")
            result = int(result) if result.is_integer() and abs(result) < 1e15 else result
        return str(result)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError, MemoryError):
        return ""
