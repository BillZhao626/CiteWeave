"""Compact physical source identity, independent of source claims or approval."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

PART_IDENTITY_REVISION = "native_part_identity_v1"
PART_IDENTITY_RECEIPT = dict(reason=PART_IDENTITY_REVISION, authority="SOURCE_LOCATION_NOT_TECHNICAL_SUPPORT")


class SourcePart(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source: str
    part: str
    role: Literal["BODY", "HEADER", "FOOTER", "FOOTNOTES", "ENDNOTES", "COMMENTS", "SHEET", "OTHER"]
    # Inclusive ranges of the existing E labels; no new citation identities.
    labels: list[tuple[str, str]]


def prompt_source_parts(rows):
    """Rows carry (label, source label, block id, normalizer) from bound spans.

    No filename/title/text interpretation and no fact extraction. The parser's
    immutable XML path defines a physical role, never technical authority.
    PDF-only packs keep their exact existing representation.
    """
    groups = {}
    seen = set()
    for label, source, block_id, normalizer in rows:
        if not normalizer.startswith("native-ooxml-source-locators-"):
            continue
        part, separator, path = block_id.partition(":")
        match = re.fullmatch(r"E([1-9][0-9]*)", label)
        if not separator or not part or not path.startswith("/") or not match or label in seen:
            raise ValueError("native_prompt_part_identity_invalid")
        seen.add(label)
        role = {
            "document/body": "BODY",
            "hdr": "HEADER",
            "ftr": "FOOTER",
            "footnotes": "FOOTNOTES",
            "endnotes": "ENDNOTES",
            "comments": "COMMENTS",
            "worksheet": "SHEET",
        }.get("document/body" if path.startswith("/document/body/") else path.split("/")[1], "OTHER")
        groups.setdefault((source, part, role), []).append(int(match[1]))
    parts = []
    for (source, part, role), labels in groups.items():
        ranges = []
        for n in sorted(labels):
            if ranges and ranges[-1][1] + 1 == n:
                ranges[-1][1] = n
            else:
                ranges.append([n, n])
        parts.append(
            SourcePart(
                source=source, part=part, role=role, labels=[(f"E{a}", f"E{b}") for a, b in ranges]
            ).model_dump(mode="json")
        )
    return {"source_parts": parts} if parts else {}
