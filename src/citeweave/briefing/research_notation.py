"""Reading-only projection of small, complete Word expressions, with the raw quote retained.

Accept letters, literal operators and one-level subscripts or superscripts. No
evaluation, TeX conversion, OCR or flattening of unknown expression types.
"""

from __future__ import annotations

import re
from collections import defaultdict
from hashlib import sha256

from citeweave.office_parsing import xml_tree
from citeweave.omml_source import PARSER_REVISION, REPRESENTATION, M, W, validate_math_source

from .contract import NotationPart

_M = "{" + M + "}"
_W = "{" + W + "}"
_PARAGRAPH = re.compile(r"/document/body/p\[(\d+)\]")
_HIDDEN = {
    _W + t
    for t in (
        "del",
        "ins",
        "moveFrom",
        "moveTo",
        "strike",
        "dstrike",
        "vanish",
        "webHidden",
        "specVanish",
        "rPrChange",
        "fldChar",
        "instrText",
        "sdt",
        "ruby",
        "vertAlign",
        "object",
        "drawing",
        "pict",
        "sym",
        "rStyle",
        "rtl",
        "bidi",
    )
}
_UNSAFE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_PREFIX = "\n" + REPRESENTATION + " "


def _atom(node) -> str | None:
    if node.tag != _M + "r":
        return None
    fragments = []
    for part in node:
        if part.tag == _M + "t" and len(part) == 0 and part.text:
            fragments.append(part.text)
        elif part.tag == _M + "rPr":
            # A changed math alphabet may change meaning (double-struck,
            # calligraphic, etc.). Never present it as a plain letter.
            if any(child.tag not in {_M + "sty", _M + "nor"} for child in part):
                return None
        elif part.tag != _W + "rPr":
            return None
    return "".join(fragments) or None


def _simple(node) -> tuple[NotationPart, ...]:
    parts = []
    for piece in node:
        if text := _atom(piece):
            parts.append(NotationPart(kind="symbol", value=text))
        elif piece.tag in {_M + "sSub", _M + "sSup"}:
            script = "sub" if piece.tag == _M + "sSub" else "sup"
            rest = list(piece)
            if rest and rest[0].tag == piece.tag + "Pr":
                if any(p.tag != _M + "ctrlPr" for p in rest[0]):
                    return ()
                rest = rest[1:]
            if [n.tag for n in rest] != [_M + "e", _M + script]:
                return ()
            for i, field in enumerate(rest):
                tokens = [_atom(r) for r in field]
                if not tokens or not all(tokens):
                    return ()
                parts.append(
                    NotationPart(kind=("symbol" if i == 0 else script), value="".join(t for t in tokens if t))
                )
        else:
            return ()
    if any(_UNSAFE.search(x.value) or not x.value.isprintable() for x in parts):
        return ()
    return tuple(parts)


def _project(paragraph, text: str, entries: list[dict]) -> tuple[NotationPart, ...]:
    if _UNSAFE.search(text) or any(el.tag in _HIDDEN for el in paragraph.iter()):
        return ()
    # Only direct children of an ordinary paragraph. Do not flatten fences,
    # fractions, nested scripts, field instructions, tracked edits or objects.
    formulae = [n for n in paragraph if n.tag == _M + "oMath"]
    if len(formulae) != len(entries) or len(list(paragraph.iter(_M + "oMath"))) != len(entries):
        return ()
    cursor = 0
    result = []
    for node, e in zip(formulae, entries, strict=True):
        if e["representation"] != REPRESENTATION:
            return ()
        if xml_tree(node) != e["tree"]:
            raise ValueError("research_equation_changed")
        source = validate_math_source(e)
        begin = e["expression_start"] - len(_PREFIX)
        end = e["expression_end"] + 1
        if not cursor <= begin < end <= len(text) or text[begin:end] != _PREFIX + source + "\n":
            raise ValueError("research_equation_source_mismatch")
        content = _simple(node)
        if not content:
            return ()
        if cursor < begin:
            result.append(NotationPart(kind="text", value=text[cursor:begin]))
        result.extend(content)
        cursor = end
    if cursor < len(text):
        result.append(NotationPart(kind="text", value=text[cursor:]))
    if any(REPRESENTATION in x.value for x in result):
        return ()
    return tuple(result)


def _decoded(tree):
    """Recreate an element from the bounded, lossless canonical representation."""
    from xml.etree.ElementTree import Element

    el = Element(tree["tag"], tree["attributes"])
    el.text = tree["text"]
    for item in tree["children"]:
        child = _decoded(item["value"])
        child.tail = item["tail"]
        el.append(child)
    return el


def replay_notation(text: str) -> tuple[NotationPart, ...]:
    """Replay only a previously verified paragraph, never admit a formula.

    The caller checks the native and canonical blobs, published structure,
    exact PG spans and the committed digest of the ordered, typed display.
    Literal marker text or older turns go through native verification.
    """
    from citeweave.omml_source import decode_math_tree

    if _PREFIX not in text:
        return ()
    if len(text) > 960 or text.count(_PREFIX) > 8 or _UNSAFE.search(text):
        raise ValueError("condition_equation_invalid")
    parts = []
    rest = text
    while _PREFIX in rest:
        before, _, body = rest.partition(_PREFIX)
        encoded, end, rest = body.partition("\n")
        if not end:
            raise ValueError("condition_equation_invalid")
        node = _decoded(decode_math_tree(encoded))
        if (
            node.tag != _M + "oMath"
            or any(el.tag in _HIDDEN for el in node.iter())
            or not (rendered := _simple(node))
        ):
            raise ValueError("condition_equation_invalid")
        if before:
            parts.append(NotationPart(kind="text", value=before))
        parts.extend(rendered)
    if rest:
        parts.append(NotationPart(kind="text", value=rest))
    return tuple(parts)


def inline_views(body, info: dict, blocks: list[dict], revision: str) -> dict[str, tuple[NotationPart, ...]]:
    if revision != PARSER_REVISION:
        return {}
    paras = body.findall(_W + "p")
    entries: dict[str, list[dict]] = defaultdict(list)
    for e in info["native_math"]:
        if e["part"] == "word/document.xml":
            entries[e["source_unit_path"]].append(e)
    views = {}
    for block in blocks:
        key = block["block_id"]
        hint = info["native_locators"][key]
        loc = hint["native_locator"]
        if not (
            loc.get("part") == "word/document.xml"
            and loc.get("kind") == "paragraph"
            and loc.get("role") == "BODY"
            and 0 < loc.get("math_count", 0) <= 8
            and loc.get("segmented") is False
            and loc.get("source_unit_segment_count") == 1
            and loc.get("quote_offset_basis") == "canonical_segment_codepoints"
            and loc.get("paragraph_style") in (None, "", "Normal", "正文")
            and not {"table_path", "cell", "sheet_state"}.intersection(loc)
            and hint.get("source_format") == "DOCX"
            and not hint.get("excluded")
            and hint.get("representation_complete") is True
            and hint.get("coverage_gap_indices") == []
            and hint.get("representation_scope") == "COMPLETE_SOURCE_UNIT"
            and (m := _PARAGRAPH.fullmatch(loc["path"]))
        ):
            continue
        n = int(m[1])
        text = block["text"]
        matches = entries[loc["path"]]
        if not (
            1 <= n <= len(paras)
            and len(matches) == loc["math_count"]
            and 0 < len(text) <= 960
            and loc["representation_start"] == 0
            and loc["representation_end"] == loc["source_unit_codepoint_length"] == len(text)
            and sha256(text.encode()).hexdigest() == loc["representation_sha256"]
        ):
            raise ValueError("research_equation_position_mismatch")
        if parts := _project(paras[n - 1], text, matches):
            views[key] = parts
    return views
