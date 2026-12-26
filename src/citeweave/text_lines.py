"""Literal UTF-8 source lines with original byte coordinates.

The line number counts physical lines, including blank ones. Byte offsets refer
to the original bytes. Quote offsets remain segment-relative Unicode codepoints.
This module never renders markup or resolves a URL.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256

from citeweave.evidence import Scope
from citeweave.office_parsing import Builder, OfficeResult

REVISION = "utf8-source-lines-v1"
PART = {"TEXT": "source.txt", "MARKDOWN": "source.md"}
_END = re.compile(rb"\r\n?|\n")
_CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_ATX = re.compile(r"^ {0,3}(#{1,6})[ \t]+\S")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_HTML = re.compile(r"^\s*<(?:/?[a-zA-Z][\w:-]*(?:\s|/?>)|[!?])")


@dataclass(frozen=True, slots=True)
class TextLimits:
    max_bytes: int = 4 * 1024 * 1024
    physical_lines: int = 100_000
    blocks: int = 20_000
    text_characters: int = 4 * 1024 * 1024
    canonical_block_chars: int = 960


@dataclass(frozen=True, slots=True)
class Line:
    number: int
    start: int
    end: int
    text: str
    level: int
    role: str

    @property
    def path(self) -> str:
        return f"/line[{self.number}]"


class _Markdown:
    """Only assign explicit headings outside potentially literal regions."""

    fence = ""
    end = ""
    opaque = False

    def role(self, value: str) -> str:
        if self.fence:
            marker = value.lstrip(" ")
            close = marker.rstrip(" \t")
            if (
                len(value) - len(marker) <= 3
                and len(close) >= len(self.fence)
                and not close.strip(self.fence[0])
            ):
                self.fence = ""
            return "FENCED"
        if self.end:
            if self.end in value.lower():
                self.end = ""
            return "MARKUP"
        if not value.strip():
            self.opaque = False
            return "BODY"
        if self.opaque:
            return "QUOTED_OR_MARKUP"
        if opening := _FENCE.match(value):
            self.fence = opening[1]
            return "FENCED"
        if value.startswith(("    ", "\t")) or "\t" in value[: len(value) - len(value.lstrip())]:
            return "PREFORMATTED"
        if "<!--" in value:
            if "-->" not in value.partition("<!--")[2]:
                self.end = "-->"
            return "MARKUP"
        if raw := re.match(r"^\s*<(script|pre|style|textarea)\b", value, re.I):
            close = "</" + raw[1].lower() + ">"
            if close not in value.lower():
                self.end = close
            return "MARKUP"
        if value.lstrip().startswith(">") or _HTML.match(value):
            self.opaque = True
            return "QUOTED_OR_MARKUP"
        return "BODY"


def _ranges(raw: bytes) -> Iterator[tuple[int, int]]:
    start = 3 if raw.startswith(b"\xef\xbb\xbf") else 0
    for end in _END.finditer(raw):
        yield start, end.start()
        start = end.end()
    if start < len(raw):
        yield start, len(raw)


def lines(raw: bytes, kind: str, limits: TextLimits) -> Iterator[Line]:
    if kind not in PART or not 0 < len(raw) <= limits.max_bytes:
        raise ValueError("text_source_size_invalid")
    if raw.startswith((b"%PDF-", b"PK\x03\x04")):
        raise ValueError("text_source_format_invalid")
    md = _Markdown() if kind == "MARKDOWN" else None
    count = chars = usable = 0
    for number, (start, end) in enumerate(_ranges(raw), 1):
        if number > limits.physical_lines:
            raise ValueError("text_line_limit")
        try:
            value = raw[start:end].decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise ValueError("text_utf8_required") from None
        if _CONTROLS.search(value):
            raise ValueError("text_control_invalid")
        role = md.role(value) if md else "BODY"
        if not value.strip():
            continue
        chars += len(value)
        count += (len(value) + limits.canonical_block_chars - 1) // limits.canonical_block_chars
        if count > limits.blocks or chars > limits.text_characters:
            raise ValueError("text_block_limit")
        if role == "BODY" and len(value) > limits.canonical_block_chars:
            role = "FRAGMENTED"
        if role == "BODY":
            usable += 1
        heading = _ATX.match(value) if md and role == "BODY" else None
        yield Line(number, start, end, value, len(heading[1]) if heading else 0, role)
    if not usable:
        raise ValueError("text_no_complete_prose")


def check_text(raw: bytes, profile: dict, filename: str) -> None:
    kind = profile["source_format"]
    suffix = (".md", ".markdown") if kind == "MARKDOWN" else (".txt",)
    if not filename.lower().endswith(suffix):
        raise ValueError("text_extension_mismatch")
    for _ in lines(raw, kind, TextLimits(**profile["text_limits"])):
        pass


@dataclass(frozen=True, slots=True)
class _Payload:
    limits: TextLimits
    main_part: str
    payload_sha256: str

    @property
    def part_hashes(self) -> dict[str, str]:
        return {self.main_part: self.payload_sha256}


def parse_text(raw: bytes, scope: Scope, profile: dict) -> OfficeResult:
    kind = profile["source_format"]
    if kind not in PART or profile["parser_revision"] != REVISION:
        raise ValueError("text_source_profile_invalid")
    package = _Payload(TextLimits(**profile["text_limits"]), PART[kind], sha256(raw).hexdigest())
    builder = Builder(package, scope, kind, REVISION)
    for line in lines(raw, kind, package.limits):
        if line.role != "BODY":
            builder.gap("text_verbatim_only", package.main_part, line.path, dict(role=line.role))
        builder.add(
            line.text,
            package.main_part,
            line.path,
            kind="literal_line",
            role=line.role,
            line_number=line.number,
            line_byte_start=line.start,
            line_byte_end=line.end,
            paragraph_style=f"Heading{line.level}" if line.level else None,
        )
    return builder.result()


def verify_lines(raw: bytes, profile: dict, blocks: list[dict], details: dict) -> None:
    """Check line numbers, styles and byte ranges even when text repeats."""
    limits = TextLimits(**profile["text_limits"])
    kind = profile["source_format"]
    sha = sha256(raw).hexdigest()
    i = 0
    for line in lines(raw, kind, limits):
        for start in range(0, len(line.text), limits.canonical_block_chars):
            end = min(start + limits.canonical_block_chars, len(line.text))
            if i >= len(blocks):
                raise ValueError("text_source_missing_block")
            block = blocks[i]
            hint = details["native_locators"][block["block_id"]]
            loc = hint["native_locator"]
            if (
                loc["part"] != PART[kind]
                or loc["part_sha256"] != sha
                or loc["path"] != line.path
                or loc["line_number"] != line.number
                or loc["line_byte_start"] != line.start
                or loc["line_byte_end"] != line.end
                or loc["role"] != line.role
                or loc.get("paragraph_style") != (f"Heading{line.level}" if line.level else None)
                or bool(hint.get("excluded")) != (line.role != "BODY")
                or loc["representation_start"] != start
                or loc["representation_end"] != end
                or block["text"] != line.text[start:end]
                or block["normalizer_revision"] != REVISION
            ):
                raise ValueError("text_source_line_changed")
            i += 1
    if i != len(blocks):
        raise ValueError("text_source_extra_block")
