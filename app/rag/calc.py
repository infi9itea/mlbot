"""Deterministic calculations. The language model never does arithmetic.

Every handler returns a sentence that already contains the result, so the
number the user sees came from Python. Handlers are deliberately narrow: a
calculation is attempted only when the question matches a known shape, and the
pipeline falls back to normal retrieval otherwise.

Supported shapes
----------------
* the book's fitted house-price model (intercept, area weight, age weight)
* mean / sum / median / min / max of an explicit list of numbers
* MSE and RMSE of a list of residuals
* mean / sum / max / ... of a numeric column of a retrieved table
* percentages ("15% of 240")
* sigmoid(z)
* plain arithmetic expressions ("40 + 2.1 * 120")
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass

NUMBER = r"-?\d+(?:\.\d+)?"
MINUS = "\u2212"

AGGREGATES = {
    "mean": "mean",
    "average": "mean",
    "avg": "mean",
    "sum": "sum",
    "total": "sum",
    "median": "median",
    "max": "max",
    "maximum": "max",
    "min": "min",
    "minimum": "min",
}

# An aggregate is a calculation only when the numbers follow it directly.
# "Total number of tables in chapters 3 and 4" is a counting question, not
# a request to add 3 and 4.
LIST_STAT_RE = re.compile(
    r"\b(mean|average|avg|sum|total|median|max|maximum|min|minimum)\b"
    r"(?:\s+(?:of|the|a|an|value|values|numbers?|given|listed|following|provided))*"
    r"\s*(?:is\s+)?"
    r"((?:-?\d+(?:\.\d+)?\s*[,;]\s*){1,}-?\d+(?:\.\d+)?)",
    re.I,
)
EXPRESSION_QUESTION_RE = re.compile(
    r"^(?:(?:what is|what's|calculate|compute|evaluate|result of|value of)\s+)?"
    r"(" + NUMBER + r"(?:\s*[+\-*/^]\s*" + NUMBER + r")+)"
    r"\s*(?:please)?\??\.?$",
    re.I,
)

CALC_WORDS_RE = re.compile(
    r"\b(calculate|compute|evaluate|what is|what's|how much|mean|average|avg|"
    r"sum|total|median|maximum|minimum|mse|rmse|percent|percentage|sigmoid|"
    r"predict|predicted|prediction|price|cost|costs)\b",
    re.I,
)
NON_CALC_WORDS_RE = re.compile(
    r"\b(why|explain|describe|compare|number of|count of)\b", re.I
)
BARE_EXPRESSION_RE = re.compile(
    r"(?<![\w.])-?\d+(?:\.\d+)?\s*[+\-*/^]\s*-?\d+(?:\.\d+)?(?![\w.])"
)
EXPLICIT_TABLE_RE = re.compile(r"\btable\s+[A-Za-z]?\d+(?:\.\d+)*\b", re.I)
# An unfiltered aggregate leaves only neutral filler behind once the table
# label, aggregate word and column name are removed. Anything else is a
# qualifier ("larger than 100 m2", "built after 2010", "first three houses")
# and this handler must fall through to retrieval.
ALLOWED_FILLER = {
    "a", "an", "the", "all", "of", "in", "from", "for", "by", "on", "is", "what",
    "every", "each", "over", "five", "5", "four", "4", "three", "3", "two", "2", "one",
    "houses", "house", "rows", "row", "entries", "entry", "available", "listed",
    "given", "above", "shown", "column", "values", "value", "it", "me", "tell",
}

NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def is_calculation_request(question: str) -> bool:
    """Gate the handlers so ordinary questions never become arithmetic."""
    text = normalise(question)
    if NON_CALC_WORDS_RE.search(text):
        return False
    return bool(CALC_WORDS_RE.search(text) or BARE_EXPRESSION_RE.search(text))


@dataclass
class CalcResult:
    answer: str
    expression: str
    value: float | None
    chunk: dict | None = None


def normalise(text: str) -> str:
    text = (
        text.replace(MINUS, "-")
        .replace("\u00d7", "*")
        .replace("\u00f7", "/")
        .replace("\u00b2", "^2")
        .strip()
    )
    # A comma between digits followed by three more digits is a thousands
    # separator ("1,200"), not a list separator ("1, 2"). Strip it before any
    # handler parses numbers, and repeat for values like "1,234,567".
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"(?<=\d),(?=\d{3}(?:[^\d]|$))", "", text)
    return text


def fmt(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value)):,}"
    return f"{value:,.4f}".rstrip("0").rstrip(".")


def parse_numbers(text: str) -> list[float]:
    text = normalise(text)
    found = re.findall(r"-?\d+(?:\.\d+)?", text)
    values = []
    for item in found:
        try:
            values.append(float(item))
        except ValueError:
            continue
    return values


def median(values: list[float]) -> float:
    """Middle value, or the mean of the two middle values for an even count."""
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


def has_ambiguous_commas(question: str) -> bool:
    """True when a list mixes digit-grouped and ungrouped numbers.

    "100,200 and 300" could be two values or three; "1,000 and 3,000" is
    consistently grouped and is not ambiguous.
    """
    text = question.replace(" and ", ", ")
    if not re.search(r"(?<=\d),(?=\d{3}(?:[^\d]|$))", text):
        return False
    tokens = [
        t.rstrip(",")
        for t in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?", text)
    ]
    grouped = [t for t in tokens if re.fullmatch(r"-?\d{1,3}(?:,\d{3})+", t)]
    plain = [t for t in tokens if re.fullmatch(r"-?\d+(?:\.\d+)?", t)]
    return bool(grouped and plain)


# --- safe arithmetic -----------------------------------------------------

_ALLOWED = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Pow,
    ast.USub,
    ast.UAdd,
    ast.Mod,
)


def evaluate(expression: str) -> float:
    expression = normalise(expression).replace("^", "**")
    tree = ast.parse(expression, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED):
            raise ValueError(f"unsupported expression element: {type(node).__name__}")
    value = _eval_node(tree.body)
    if not math.isfinite(value) or abs(value) > 1e12:
        raise ValueError("result out of range")
    return float(value)


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.BinOp):
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.Pow):
            if abs(right) > 12:
                raise ValueError("exponent too large")
            return left**right
        if isinstance(node.op, ast.Mod):
            return left % right
    raise ValueError("unsupported node")


# --- handlers ------------------------------------------------------------

def house_linear(question: str, chunks: list[dict]) -> CalcResult | None:
    """The fitted model in Section 3.2: price = 40 + 2.1*area - 1.5*age."""
    source = next((c for c in chunks if "intercept of" in c["text"] and "weight of" in c["text"]), None)
    if source is None:
        return None
    text = normalise(source["text"])
    intercept = re.search(r"intercept of (" + NUMBER + ")", text)
    area_w = re.search(r"weight of (" + NUMBER + r") on area", text)
    age_w = re.search(r"weight of (" + NUMBER + r") on age", text)
    if not (intercept and area_w and age_w):
        return None

    area = re.search(r"(" + NUMBER + r")\s*(?:m2|m\^2|square\s*met)", normalise(question))
    age = re.search(r"(" + NUMBER + r")\s*(?:years?|yrs?|year-old)\b", normalise(question), re.I)
    if not age:
        age = re.search(r"aged\s*(" + NUMBER + ")", normalise(question), re.I)
    if not area and not age:
        return None
    # Treating a missing input as zero would produce a confident but wrong
    # prediction, so ask for it instead of computing.
    if area and not age:
        return CalcResult(
            answer=(
                f"The model in {source['section']} needs both the area and the age; "
                "only the area was given. Please provide the age."
            ),
            expression="",
            value=None,
            chunk=source,
        )
    if age and not area:
        return CalcResult(
            answer=(
                f"The model in {source['section']} needs both the area and the age; "
                "only the age was given. Please provide the area."
            ),
            expression="",
            value=None,
            chunk=source,
        )
    area_value = float(area.group(1))
    age_value = float(age.group(1))
    a, b, c = float(intercept.group(1)), float(area_w.group(1)), float(age_w.group(1))
    value = a + b * area_value + c * age_value

    if c < 0:
        expression = f"{fmt(a)} + {fmt(b)} * {fmt(area_value)} - {fmt(abs(c))} * {fmt(age_value)}"
    else:
        expression = f"{fmt(a)} + {fmt(b)} * {fmt(area_value)} + {fmt(c)} * {fmt(age_value)}"

    dollars = value * 1000
    answer = (
        f"Using the model in {source['section']} (price in thousands of dollars): "
        f"{expression} = {fmt(value)}, i.e. ${fmt(dollars)}."
    )
    return CalcResult(answer=answer, expression=expression, value=value, chunk=source)


def error_metrics(question: str, chunks: list[dict]) -> CalcResult | None:
    q = normalise(question).replace(" and ", ", ")
    match = re.search(
        r"\b(mse|mean squared error|rmse|root mean squared error)\b"
        r"[^0-9\-]{0,40}((?:-?\d+(?:\.\d+)?[\s,;]+){1,}-?\d+(?:\.\d+)?)",
        q,
        re.I,
    )
    if not match:
        return None
    kind = match.group(1).lower()
    values = parse_numbers(match.group(2))
    if len(values) < 2:
        return None
    mse = sum(v * v for v in values) / len(values)
    value = math.sqrt(mse) if kind.startswith("rmse") or kind.startswith("root") else mse
    label = "RMSE" if kind.startswith("rmse") or kind.startswith("root") else "MSE"
    source = next((c for c in chunks if "squared error" in c["text"].lower() or "MSE" in c["text"]), None)
    answer = f"The {label} of the residuals {values} is {fmt(value)}."
    return CalcResult(answer=answer, expression=f"{label}{values}", value=value, chunk=source)


def list_stat(question: str) -> CalcResult | None:
    match = LIST_STAT_RE.search(normalise(question).replace(" and ", ", "))
    if not match:
        return None
    if has_ambiguous_commas(question):
        return CalcResult(
            answer=(
                "The commas in that list are ambiguous: they could be thousands "
                "separators or separate values. Please clarify the numbers."
            ),
            expression="",
            value=None,
        )
    op = AGGREGATES[match.group(1).lower()]
    values = parse_numbers(match.group(2))
    if len(values) < 2:
        return None
    value = {
        "mean": sum(values) / len(values),
        "sum": sum(values),
        "median": median(values),
        "max": max(values),
        "min": min(values),
    }[op]
    word = "average" if op == "mean" else op
    answer = f"The {word} of {values} is {fmt(value)}."
    return CalcResult(answer=answer, expression=f"{word}{values}", value=value)


def table_column(question: str, chunks: list[dict]) -> CalcResult | None:
    q = question.lower()
    # A retrieved example table must not answer an unqualified question like
    # "average price of a house in London". Require the question to name one.
    table_match = EXPLICIT_TABLE_RE.search(q)
    if not table_match:
        return None
    op_match = re.search(
        r"\b(mean|average|avg|sum|total|median|max|maximum|min|minimum)\b", q
    )
    if not op_match:
        return None
    op = AGGREGATES[op_match.group(1)]
    tail = q[op_match.end() : op_match.end() + 80]
    # Remove the table label, the aggregate word and the column name. What
    # remains must be filler only; otherwise it is a filter this handler does
    # not apply and the question should be answered by retrieval instead.
    def allowed_residue(column_name: str | None) -> bool:
        spans = sorted(
            [(table_match.start(), table_match.end()), (op_match.start(), op_match.end())]
        )
        residue = ""
        cursor = 0
        for start, end in spans:
            residue += q[cursor:start]
            cursor = max(cursor, end)
        residue += q[cursor:]
        if column_name:
            for word in re.findall(r"[a-zA-Z]+", column_name.lower()):
                residue = re.sub(rf"\b{re.escape(word)}\b", " ", residue)
        tokens = [t for t in re.findall(r"[a-z]+|\d+(?:\.\d+)?", residue.lower()) if t]
        count = sum(
            1 for t in tokens if t.isdigit() or NUMBER_WORDS.get(t) is not None or t in {"five"}
        )
        if count > 1:
            return False
        if column_name is None:
            return True
        return all(t in ALLOWED_FILLER or NUMBER_WORDS.get(t) is not None for t in tokens)

    if not allowed_residue(None):
        return None
    tables = [
        c
        for c in chunks
        if c["type"] == "table" and not re.search(r"-r\d+$", c.get("id", ""))
    ]
    for chunk in tables:
        lines = [line.strip() for line in chunk["text"].splitlines() if line.strip().startswith("|")]
        if len(lines) < 3:
            continue
        header = [cell.strip() for cell in lines[0].strip("|").split("|")]
        best = None
        for index, name in enumerate(header):
            words = re.findall(r"[a-zA-Z]+", name.lower())
            for word in words:
                if len(word) < 3 or word not in tail:
                    continue
                # Prefer the column named closest to the aggregate keyword:
                # "average price of the five houses" must pick Price, not House.
                score = (tail.find(word), -len(word))
                if best is None or score < best[0]:
                    best = (score, index, name)
        if best is None:
            continue
        _, index, name = best
        if not allowed_residue(name):
            return None
        values = []
        for line in lines[2:]:
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if index >= len(cells):
                continue
            number = re.search(NUMBER, cells[index].replace(",", ""))
            if number:
                values.append(float(number.group(0)))
        if len(values) < 2:
            continue
        value = {
            "mean": sum(values) / len(values),
            "sum": sum(values),
            "median": median(values),
            "max": max(values),
            "min": min(values),
        }[op]
        word = "average" if op == "mean" else op
        answer = (
            f"The {word} of the \"{name}\" column in {chunk['label']} is {fmt(value)} "
            f"(from {values})."
        )
        return CalcResult(answer=answer, expression=f"{word} {name}{values}", value=value, chunk=chunk)
    return None


def percent(question: str) -> CalcResult | None:
    match = re.search(
        r"(" + NUMBER + r")\s*(?:%|percent)\s*(?:of)\s*\$?(" + NUMBER + r")",
        normalise(question),
        re.I,
    )
    if not match:
        return None
    part, whole = float(match.group(1)), float(match.group(2))
    value = part / 100.0 * whole
    answer = f"{fmt(part)}% of {fmt(whole)} is {fmt(value)}."
    return CalcResult(answer=answer, expression=f"{fmt(part)}% of {fmt(whole)}", value=value)


def sigmoid(question: str) -> CalcResult | None:
    match = re.search(
        r"sigmoid(?:\s+function)?\s*(?:of|at|for)?\s*(?:z\s*=\s*)?\(?\s*(" + NUMBER + r")",
        normalise(question),
        re.I,
    )
    if not match:
        return None
    z = float(match.group(1))
    value = 1.0 / (1.0 + math.exp(-z))
    answer = f"sigmoid({fmt(z)}) = 1 / (1 + e^(-{fmt(z)})) = {fmt(value)}."
    return CalcResult(answer=answer, expression=f"sigmoid({fmt(z)})", value=value)


def expression(question: str) -> CalcResult | None:
    match = EXPRESSION_QUESTION_RE.fullmatch(normalise(question))
    if not match:
        return None
    expr = match.group(1).replace(",", "")
    try:
        value = evaluate(expr)
    except (ValueError, ZeroDivisionError, SyntaxError):
        return None
    answer = f"The result of {expr.strip()} is {fmt(value)}."
    return CalcResult(answer=answer, expression=expr.strip(), value=value)


def calculate(question: str, chunks: list[dict]) -> CalcResult | None:
    if not is_calculation_request(question):
        return None
    for handler in (house_linear, error_metrics, list_stat, table_column, percent, sigmoid, expression):
        try:
            result = handler(question, chunks) if handler.__code__.co_argcount == 2 else handler(question)
        except (ValueError, ZeroDivisionError, OverflowError, re.error):
            result = None
        if result is not None:
            return result
    return None
