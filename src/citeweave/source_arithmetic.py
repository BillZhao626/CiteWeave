"""Bounded arithmetic from an actual source assignment and literal current inputs.

This verifies substitution and units, never rule applicability or answer truth.
No eval, inferred defaults, protocol names, model proposals or Gold inputs.
"""

import ast
import math
import re
from dataclasses import dataclass
from fractions import Fraction

UNITS = {
    "": (Fraction(1), (0, 0)),
    "ns": (Fraction(1, 10**9), (1, 0)),
    "us": (Fraction(1, 10**6), (1, 0)),
    "ms": (Fraction(1, 1000), (1, 0)),
    "s": (Fraction(1), (1, 0)),
    "bytes": (Fraction(1), (0, 1)),
    "bits": (Fraction(1, 8), (0, 1)),
}
REVISION = "literal-source-arithmetic-v1"


class UnverifiableCalculation(ValueError):
    pass


@dataclass(frozen=True)
class Quantity:
    value: Fraction
    dimension: tuple[int, int] = (0, 0)


def assignment(text):
    if not isinstance(text, str) or len(text) > 1600 or "#" in text:
        raise UnverifiableCalculation("formula_not_bounded_assignment")
    try:
        body = ast.parse(text.strip(), mode="exec").body
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise UnverifiableCalculation("formula_not_assignment") from exc
    if (
        len(body) != 1
        or not isinstance(body[0], ast.Assign)
        or len(body[0].targets) != 1
        or not isinstance(body[0].targets[0], ast.Name)
        or len(list(ast.walk(body[0]))) > 128
    ):
        raise UnverifiableCalculation("formula_not_single_named_assignment")
    for node in ast.walk(body[0]):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            literal = ast.get_source_segment(text.strip(), node)
            if literal is None or not re.fullmatch(r"\d+(?:\.\d*)?(?:[eE][+-]?\d+)?", literal):
                raise UnverifiableCalculation("unsupported_numeric_literal")
            setattr(node, "exact_literal", literal)
    return body[0]


def _bounded(q):
    if max(q.value.numerator.bit_length(), q.value.denominator.bit_length()) > 256:
        raise UnverifiableCalculation("calculation_magnitude_bound")
    return q


def _calculate(node, values):
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        if isinstance(node.value, float) and not math.isfinite(node.value):
            raise UnverifiableCalculation("calculation_nonfinite_literal")
        return _bounded(Quantity(Fraction(getattr(node, "exact_literal"))))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        q = _calculate(node.operand, values)
        return Quantity(q.value if isinstance(node.op, ast.UAdd) else -q.value, q.dimension)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id not in {"min", "max"} or node.keywords or not 2 <= len(node.args) <= 8:
            raise UnverifiableCalculation("unsupported_calculation_call")
        args = [_calculate(n, values) for n in node.args]
        if len({q.dimension for q in args}) != 1:
            raise UnverifiableCalculation("calculation_unit_mismatch")
        return (min if node.func.id == "min" else max)(args, key=lambda q: q.value)
    if isinstance(node, ast.BinOp):
        a, b = _calculate(node.left, values), _calculate(node.right, values)
        if isinstance(node.op, (ast.Add, ast.Sub)):
            if a.dimension != b.dimension:
                raise UnverifiableCalculation("calculation_unit_mismatch")
            return _bounded(
                Quantity(
                    a.value + b.value if isinstance(node.op, ast.Add) else a.value - b.value, a.dimension
                )
            )
        if isinstance(node.op, (ast.Mult, ast.Div)):
            divide = isinstance(node.op, ast.Div)
            if divide and not b.value:
                raise UnverifiableCalculation("calculation_zero_divisor")
            dims = tuple(x - y if divide else x + y for x, y in zip(a.dimension, b.dimension, strict=True))
            return _bounded(Quantity(a.value / b.value if divide else a.value * b.value, dims))
        if isinstance(node.op, ast.Pow):
            if b.dimension != (0, 0) or b.value.denominator != 1 or abs(b.value) > 16:
                raise UnverifiableCalculation("calculation_exponent_bound")
            power = int(b.value)
            if not a.value and power < 0:
                raise UnverifiableCalculation("calculation_zero_divisor")
            return _bounded(Quantity(a.value**power, tuple(x * power for x in a.dimension)))
    raise UnverifiableCalculation("unsupported_calculation_expression")


def calculate_source_assignment(question, quote):
    """Require a unique explicit assignment for every source variable, with units."""
    tree = assignment(quote)
    function_names = {
        n.func.id for n in ast.walk(tree.value) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    }
    names = sorted({n.id for n in ast.walk(tree.value) if isinstance(n, ast.Name)} - function_names)
    if not names or len(names) > 16 or len(question) > 8192:
        raise UnverifiableCalculation("calculation_input_bound")
    values, bindings = {}, []
    binding_units = []
    for name in names:
        pattern = rf"(?<![\w.]){re.escape(name)}\s*=\s*(-?(?:\d{{1,16}}(?:\.\d{{1,9}})?))\s*(ns|us|ms|s|bytes|bits)?"
        matches = list(re.finditer(pattern, question))
        if len(matches) != 1:
            raise UnverifiableCalculation("missing_or_repeated_literal_parameter:" + name)
        match = matches[0]
        suffix = question[match.end() :].lstrip()
        if suffix and (suffix[0].isalnum() or suffix[0] in "_.+-*/±"):
            raise UnverifiableCalculation("parameter_is_not_literal_assignment:" + name)
        unit = match.group(2) or ""
        binding_units.append(unit)
        factor, dimension = UNITS[unit]
        values[name] = _bounded(Quantity(Fraction(match.group(1)) * factor, dimension))
        if dimension != (0, 0) and values[name].value < 0:
            raise UnverifiableCalculation("negative_physical_parameter")
        bindings.append(
            dict(name=name, literal=match.group(), start=match.start(), end=match.end(), unit=unit)
        )
    result = _calculate(tree.value, values)
    unit = next((u for u in binding_units if UNITS[u][1] == result.dimension), None)
    if unit is None:
        raise UnverifiableCalculation("unsupported_result_dimension")
    number = result.value / UNITS[unit][0]
    return dict(
        revision=REVISION,
        authority="DETERMINISTIC_ARITHMETIC_ONLY_NOT_RULE_APPLICABILITY",
        source_assignment=quote,
        target=tree.targets[0].id,
        input_bindings=bindings,
        premise_status="LITERAL_ASSIGNMENTS_ONLY; negation, applicability and intended scenario not inferred",
        result=dict(numerator=number.numerator, denominator=number.denominator, unit=unit),
        applicability="NOT_INFERRED; source conditions, exceptions and normative strength remain mandatory",
    )


def source_arithmetic_witnesses(question, prompt_json, citations):
    """Only actual final Pack quotes equal to authorized citation identities."""
    import json

    by_label = {c.label: c for c in citations}
    witnesses = []
    for row in json.loads(prompt_json)["evidence"]:
        citation = by_label.get(row["label"])
        if citation is None or citation.span.quote != row["text"]:
            raise UnverifiableCalculation("calculation_context_citation_mismatch")
        try:
            witness = calculate_source_assignment(question, row["text"])
        except UnverifiableCalculation:
            # Incomplete inputs/unsupported source syntax confer no computation
            # authority. Existing evidence remains intact for normal generation.
            continue
        witness.update(
            label=citation.label,
            evidence_id=str(citation.evidence_id),
            document_version_id=str(citation.document_version_id),
        )
        witnesses.append(witness)
        if len(witnesses) == 4:
            break
    return witnesses
