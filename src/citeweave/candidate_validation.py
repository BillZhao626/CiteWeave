"""Finite objective answer checks and auditable literal-source corrections.

No case IDs, Gold, filenames, model calls or inferred domain rules. Eligibility
means these declared checks passed, not general semantic support certification.
An advisory model response neither grants eligibility nor edits candidate text.
"""

import ast
import hashlib
import re
from fractions import Fraction
from typing import Literal

from pydantic import Field

from citeweave.answering import validate_citations
from citeweave.conversation_contract import DurableDTO
from citeweave.source_arithmetic import UnverifiableCalculation, _calculate, assignment

REVISION: Literal["bounded-source-validation-v1"] = "bounded-source-validation-v1"
NUMBER = r"-?\d{1,12}(?:\.\d{1,9})?"
# Only explicit numeric operations. Variable substitution/applicability is not inferred.
SIGNED_GROUPS_CHECK = "literal-signed-groups-v1"


def _equation(sign):
    return re.compile(
        rf"(?<![\w.])(?P<expression>{sign}(?:(?:max|min)\([^\n=]{{1,96}}\)|"
        rf"\(?{NUMBER}(?:\s*[+*×/÷−-]\s*\(?{NUMBER}\)?)+\)?))\s*=\s*"
        rf"(?P<emphasis>\*\*|__)?(?P<result>{NUMBER})(?P<unit>\s*(?:ms|us|ns|s|bytes))?"
        rf"(?(emphasis)(?P=emphasis))(?![A-Za-z0-9_]|\.\d)"
    )


EQUATION = _equation("")
# A separated hyphen can be a Markdown bullet. Preserve an attached unary
# sign on the *whole* operand, with its original offset and no text edit.
SIGNED_EQUATION = _equation(r"(?P<sign>[-−+](?=(?:max|min)?\())?")
COMPARISON = re.compile(rf"(?P<left>{NUMBER})\s*(?P<op>>=|<=|>|<|≥|≤)\s*(?P<right>{NUMBER})")


class CandidateIssue(DurableDTO):
    code: str
    severity: Literal["BLOCKING", "REVIEW_REQUIRED"]
    excerpt: str
    basis: str
    start: int = Field(ge=0)
    end: int = Field(ge=0)


class CandidateCheck(DurableDTO):
    name: str
    status: Literal["PASS", "FAIL", "NOT_APPLICABLE", "UNKNOWN"]
    detail: str


class CandidateAssessment(DurableDTO):
    revision: Literal["bounded-source-validation-v1"] = REVISION
    original_sha256: str
    candidate_sha256: str
    question_sha256: str
    text: str
    checks: tuple[CandidateCheck, ...]
    issues: tuple[CandidateIssue, ...]
    corrections: tuple[dict, ...] = ()
    eligible: bool
    semantic_support: Literal["NOT_CERTIFIED"] = "NOT_CERTIFIED"
    review_role: Literal["ADVISORY_NO_EDIT_OR_PUBLICATION_AUTHORITY"] = (
        "ADVISORY_NO_EDIT_OR_PUBLICATION_AUTHORITY"
    )


def text_hash(value):
    return hashlib.sha256(value.encode("utf8")).hexdigest()


def literal_value(expression):
    expression = expression.replace("×", "*").replace("÷", "/").replace("−", "-")
    tree = assignment("value = " + expression)
    if any(isinstance(n, ast.Name) and n.id not in {"value", "min", "max"} for n in ast.walk(tree)):
        raise UnverifiableCalculation("non_literal_calculation")
    return _calculate(tree.value, {}).value


def assess_candidate(
    question,
    draft,
    citations,
    *,
    allow_arithmetic_correction=False,
    registered_sources=None,
    tex_arithmetic=False,
    signed_groups=False,
    refusal_protocol=None,
):
    checks, issues, corrections = [], [], []
    text = draft
    if registered_sources is not None:
        from citeweave.source_identity import CORRECTION, resolve_identity

        resolved = resolve_identity(question, citations, registered_sources)
        if resolved is not None:
            text, proof = resolved
            corrections.append(
                dict(
                    kind=CORRECTION,
                    applied=text != draft,
                    before_sha256=text_hash(draft),
                    after_sha256=text_hash(text),
                    proof=proof,
                )
            )
            checks.append(
                CandidateCheck(
                    name="literal_source_identity",
                    status="PASS",
                    detail="Typed literal identity and immutable registration only; no technical proposal status inferred",
                )
            )
    try:
        # Empty is a successful protocol refusal. Missing labels otherwise raise.
        validate_citations(text, citations, refusal_protocol=refusal_protocol)
        checks.append(
            CandidateCheck(
                name="citation_identity", status="PASS", detail="Observed labels only; not entailment"
            )
        )
    except ValueError:
        checks.append(
            CandidateCheck(
                name="citation_identity", status="FAIL", detail="Invalid or missing observed labels"
            )
        )
        issues.append(
            CandidateIssue(
                code="CITATION_INVALID",
                severity="BLOCKING",
                excerpt=text[:256],
                basis="Existing citation contract",
                start=0,
                end=min(256, len(text)),
            )
        )
    replacements = []
    arithmetic_count = 0
    # In a chain, the RHS may begin the next complete LHS. Consuming even
    # its first operand here would let a later match validate a suffix alone.
    scanned = text
    if tex_arithmetic:
        from citeweave.delimited_arithmetic import CHECK, delimited_equations

        revision = CHECK if tex_arithmetic is True else tex_arithmetic
        audit = []
        failed = False
        for frame, ok, proof in delimited_equations(text, literal_value, revision=revision):
            # Do not let the legacy decimal grammar parse just a suffix. Span
            # lengths and newline positions outside the equation stay exact.
            scanned = scanned[: frame.start()] + re.sub(r"[^\r\n]", "·", frame[0]) + scanned[frame.end() :]
            audit.append(f"{frame.start()}-{frame.end()} {proof}")
            if not ok:
                failed = True
                issues.append(
                    CandidateIssue(
                        code="ARITHMETIC_TEX_INVALID",
                        severity="BLOCKING",
                        excerpt=frame[0],
                        basis=proof,
                        start=frame.start(),
                        end=frame.end(),
                    )
                )
        if audit:
            checks.append(
                CandidateCheck(name=revision, status="FAIL" if failed else "PASS", detail="\n".join(audit))
            )
    cursor = 0
    grammar = SIGNED_EQUATION if signed_groups else EQUATION
    signed_seen = False
    while match := grammar.search(scanned, cursor):
        cursor = match.end()
        if re.match(r"[ \t]*[+*×/÷−-]", text[cursor:]):
            cursor = match.start("result")
            continue
        prefix = text[text.rfind("\n", 0, match.start()) + 1 : match.start()].rstrip()
        # Do not infer the value of a partial expression after a variable,
        # call, or grouped operand the finite literal grammar did not parse.
        if re.search(r"[\w)\]]\s*[+*×/÷−-]$", prefix):
            continue
        attached = signed_groups and bool(match["sign"])
        if attached:
            # A grouped suffix of e.g. "x -(...) = ..." is not a literal LHS.
            if re.search(r"[\w)\]]$", prefix):
                continue
            signed_seen = True
        try:
            actual = literal_value(match["expression"])
            claimed = Fraction(match["result"])
        except UnverifiableCalculation as exc:
            if str(exc) == "calculation_zero_divisor":
                issues.append(
                    CandidateIssue(
                        code="ARITHMETIC_UNDEFINED",
                        severity="BLOCKING",
                        excerpt=match.group(),
                        basis="Displayed numeric division by zero has no finite result",
                        start=match.start(),
                        end=match.end(),
                    )
                )
            continue
        except (ValueError, ArithmeticError, RecursionError):
            continue
        arithmetic_count += 1
        if actual == claimed:
            continue
        excerpt = match.group()
        # Never change a quotation, code/source block or a fractional rendering.
        quoted = any(mark in text for mark in ('"', "“", "”", "```", "逐字", "verbatim"))
        # Replacing one result cannot silently leave a dependent conclusion or
        # a supplied premise at its old value. Such dependencies need an actual
        # supported correction strategy, not a global numeric substitution.
        reused = re.search(
            rf"(?<![A-Za-z0-9_.]){re.escape(match['result'])}(?![A-Za-z0-9_]|\.\d)",
            question + "\n" + text[: match.start()] + "\n" + text[match.end() :],
        )
        replacement = str(actual.numerator) if actual.denominator == 1 else None
        if (
            allow_arithmetic_correction
            and not attached
            and not quoted
            and reused is None
            and replacement is not None
        ):
            replacements.append((match.start("result"), match.end("result"), replacement))
            corrections.append(
                dict(
                    kind="LITERAL_ARITHMETIC_RESULT_ONLY",
                    before=match["result"],
                    after=replacement,
                    start=match.start("result"),
                    end=match.end("result"),
                    expression=match["expression"],
                    exact_result=str(actual),
                    limitation="No rule applicability or source interpretation inferred",
                )
            )
        else:
            issues.append(
                CandidateIssue(
                    code="ARITHMETIC_EQUALITY_FALSE",
                    severity="BLOCKING",
                    excerpt=excerpt,
                    basis="Exact literal arithmetic result=" + str(actual),
                    start=match.start(),
                    end=match.end(),
                )
            )
    if signed_seen:
        checks.append(
            CandidateCheck(
                name=SIGNED_GROUPS_CHECK,
                status="FAIL"
                if any(i.code in {"ARITHMETIC_EQUALITY_FALSE", "ARITHMETIC_UNDEFINED"} for i in issues)
                else "PASS",
                detail="Literal equalities checked with attached signs on grouped operands. Signed results are never rewritten.",
            )
        )
    for start, end, value in reversed(replacements):
        text = text[:start] + value + text[end:]
    for match in COMPARISON.finditer(text):
        left, right = Fraction(match["left"]), Fraction(match["right"])
        valid = {
            ">": left > right,
            "<": left < right,
            ">=": left >= right,
            "<=": left <= right,
            "≥": left >= right,
            "≤": left <= right,
        }[match["op"]]
        if not valid:
            issues.append(
                CandidateIssue(
                    code="NUMERIC_COMPARISON_FALSE",
                    severity="BLOCKING",
                    excerpt=match.group(),
                    basis="Exact comparison of displayed operands",
                    start=match.start(),
                    end=match.end(),
                )
            )
        # An unqualified denial about the same displayed left-hand quantity and
        # a later explicit greater-than comparison needs resolution. This is a
        # conservative consistency issue, never certification of domain premises.
        if valid and match["op"] in {">", "≥", ">="}:
            denial = re.search(
                rf"(?<![A-Za-z0-9_.]){re.escape(match['left'])}(?:\s*(?:ms|us|ns|s|bytes))?"
                rf"[^。！？\n]{{0,32}}?(?:并未超过|没有超过|未超过|不超过)(?P<target>[^，,。！？\n]{{1,32}})",
                text,
            )
            if denial and denial.start() != match.start():
                target = denial["target"]
                # A different explicit bound is not a contradiction (e.g. 300<500 and 300>255).
                if re.search(NUMBER, target):
                    continue
                issues.append(
                    CandidateIssue(
                        code="COMPARISON_DENIAL_UNRESOLVED",
                        severity="BLOCKING",
                        excerpt=denial.group(),
                        basis="Potential internal contradiction with "
                        + match.group()
                        + "; ambiguous threshold references require resolution, not automatic repair",
                        start=denial.start(),
                        end=denial.end(),
                    )
                )
    checks.append(
        CandidateCheck(
            name="literal_arithmetic",
            status="FAIL"
            if any(
                i.code
                in {
                    "ARITHMETIC_EQUALITY_FALSE",
                    "ARITHMETIC_UNDEFINED",
                    "ARITHMETIC_TEX_INVALID",
                    "NUMERIC_COMPARISON_FALSE",
                    "COMPARISON_DENIAL_UNRESOLVED",
                }
                for i in issues
            )
            else "PASS"
            if arithmetic_count
            else "NOT_APPLICABLE",
            detail="Only displayed literal computations and unqualified comparison consistency; no inferred premises",
        )
    )
    checks.append(
        CandidateCheck(
            name="general_claim_support",
            status="UNKNOWN",
            detail="Not measured by substring, citation hit, arithmetic or an advisory review",
        )
    )
    if corrections and issues:
        # Atomic correction: an otherwise blocked candidate remains the exact
        # native text. Issue offsets therefore always refer to the returned text.
        return assess_candidate(
            question,
            draft,
            citations,
            allow_arithmetic_correction=False,
            tex_arithmetic=tex_arithmetic,
            signed_groups=signed_groups,
            refusal_protocol=refusal_protocol,
        )
    return CandidateAssessment(
        original_sha256=text_hash(draft),
        candidate_sha256=text_hash(text),
        question_sha256=text_hash(question),
        text=text,
        checks=tuple(checks),
        issues=tuple(issues),
        corrections=tuple(corrections),
        eligible=not any(i.severity == "BLOCKING" for i in issues),
    )


def advisory_review(raw):
    """Keep real review provenance; strict parser errors cannot confer authority."""
    from citeweave.grounded_answer_review import parse_review

    try:
        proposal = parse_review(raw)
    except ValueError as exc:
        return dict(
            response_sha256=text_hash(raw),
            status="PROTOCOL_REJECTED",
            error_code=str(exc),
            applied=False,
            authority="NONE",
        )
    return dict(
        response_sha256=text_hash(raw),
        status="ISSUES_ONLY",
        proposed_action=proposal.action,
        finding_count=len(proposal.findings),
        applied=False,
        authority="NONE",
    )


def advisory_response(response):
    """The same bounded response-envelope interpretation in runtime and replay."""
    choices = response.get("choices")
    if (
        not isinstance(choices, list)
        or len(choices) != 1
        or not isinstance(choices[0], dict)
        or choices[0].get("finish_reason") != "stop"
        or not isinstance(choices[0].get("message"), dict)
        or choices[0]["message"].get("role") != "assistant"
        or choices[0]["message"].get("tool_calls")
        or not isinstance(choices[0]["message"].get("content"), str)
    ):
        return dict(
            status="PROTOCOL_REJECTED",
            error_code="generation_review_protocol_invalid",
            applied=False,
            authority="NONE",
        )
    return advisory_review(choices[0]["message"]["content"])
