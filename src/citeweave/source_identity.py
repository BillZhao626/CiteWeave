"""Literal source-identity lookup; no technical proposal/consensus inference."""

import hashlib
import json
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from citeweave.source_metadata import normalize_source_metadata

REVISION = "source-identity-literal-lookup-v1"
CORRECTION = "SOURCE_IDENTITY_LITERAL_LOOKUP"


class SourceIdentityFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    field: Literal["declared_title", "reported_meeting", "report_version", "draft_marker"]
    value: str = Field(min_length=1, max_length=400)
    document_version_id: UUID
    evidence_id: UUID
    label: str = Field(pattern=r"^E[1-9][0-9]*$")
    source_part: Literal["word/document.xml"] = "word/document.xml"
    source_role: Literal["BODY"] = "BODY"
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    quote_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def identity_facts(citations, registered_sources):
    """One registered meeting record; one explicit Title in opening body units.

    Filename, header/footer, case/Gold and model statements never supply values.
    More than one matching Title or source is ambiguous and stays unresolved.
    Callers validate the actual citations/scope before using this pure projection.
    """
    if not registered_sources or len(registered_sources) != 1:
        return None
    version, raw = next(iter(registered_sources.items()))
    metadata = normalize_source_metadata(raw)
    if metadata.get("kind") != "MEETING_RECORD":
        return None
    candidates = []
    for c in citations:
        span = c.span
        location = re.fullmatch(r"word/document.xml:/document/body/p\[([1-9][0-9]*)\]", span.block_id)
        if (
            str(c.document_version_id) != str(version)
            or not location
            or int(location[1]) > 16
            or not span.normalizer_revision.startswith("native-ooxml-source-locators-")
            or span.start_offset != 0
            or span.end_offset != len(span.quote)
            or span.canonical_text_sha256 != span.quote_sha256
            or span.locator_kind != "paragraph"
            or hashlib.sha256(span.quote.encode("utf8")).hexdigest() != span.quote_sha256
        ):
            continue
        title = re.fullmatch(r"\s*Title\s*:\s*(?P<title>[^\r\n]{1,400}?)\s*", span.quote)
        if title:
            candidates.append((c, title))
    if len(candidates) != 1:
        return None
    citation, title = candidates[0]
    text = title["title"]
    report = re.fullmatch(
        r"(?:(?P<draft>Draft)\s+)?Report\s+of\s+(?P<meeting>[^#\r\n]{1,100}#\s*[0-9]+(?:bis)?)"
        r"\s+(?P<version>v[0-9]+(?:\.[0-9]+){1,3})",
        text,
    )
    if report is None:
        return None
    ranges = [("declared_title", title.start("title"), title.end("title"))]
    for field, group in (
        ("reported_meeting", "meeting"),
        ("report_version", "version"),
        ("draft_marker", "draft"),
    ):
        if report[group] is not None:
            ranges.append(
                (field, title.start("title") + report.start(group), title.start("title") + report.end(group))
            )
    facts = tuple(
        SourceIdentityFact(
            field=field,
            value=citation.span.quote[start:end],
            document_version_id=citation.document_version_id,
            evidence_id=citation.evidence_id,
            label=citation.label,
            start_offset=start,
            end_offset=end,
            quote_sha256=citation.span.quote_sha256,
        )
        for field, start, end in ranges
    )
    return facts, metadata


def identity_query(question):
    """Conservative typed lookup intent; mixed technical tasks stay generative."""
    if re.search(r"上次|之前|上文|前面|刚才|\b(?:previous|earlier)\b", question, re.I):
        return None
    clauses = [c.strip() for c in re.split(r"[。！？?;；\n]+|\.(?=\s+[A-Z])", question) if c.strip()]
    identity, implication = False, False
    for clause in clauses:
        if (
            re.search(r"正文|报告|文档|\b(?:body|report|document)\b", clause, re.I)
            and re.search(r"会议号|标题|版本|草案|身份|\b(?:meeting|title|version|draft)\b", clause, re.I)
            and not re.search(
                r"LDPC|Polar|公式|算法|计算|推导|编码|原因|为什么|如何|怎样|步骤|机制|条件|页眉|页脚|对比|比较|所有|全部|\b(?:how|why|calculate|algorithm|header|footer|compare|difference)\b",
                clause,
                re.I,
            )
        ):
            identity = True
        elif all(
            re.search(pattern, clause, re.I)
            for pattern in (
                r"登记|catalogue|registration|registered",
                r"approved|状态|status",
                r"直接|单独|仅凭|alone|by itself",
                r"证明|推出|prove|imply",
                r"采纳|技术|adopt|consensus|technical",
            )
        ) and not re.search(
            r"计算|推导|公式|算法|步骤|机制|列举|\b(?:how|why|calculate|algorithm|explain)\b", clause, re.I
        ):
            implication = True
        else:
            return None
    return dict(identity=True, registration_implication=implication) if identity else None


def resolve_identity(question, citations, registered_sources):
    query = identity_query(question)
    projected = identity_facts(citations, registered_sources) if query else None
    if projected is None:
        return None
    facts, metadata = projected
    if query["registration_implication"] and metadata.get("catalogue_status") is None:
        return None
    values = {f.field: f.value for f in facts}
    label = facts[0].label
    draft = values.get("draft_marker", "Title字段未标注Draft")
    text = (
        f"正文 Title 字段为“{values['declared_title']}”。[{label}]\n\n"
        f"正文报告的会议为 **{values['reported_meeting']}**；报告版本为 **{values['report_version']}**；"
        f"草案标记为 **{draft}**。这些值均来自正文 Title，物理来源为 word/document.xml。[{label}]\n\n"
        "不可变来源登记记录："
        + json.dumps(
            {
                k: metadata[k]
                for k in ("kind", "version_label", "publisher", "catalogue_status")
                if metadata.get(k) is not None
            },
            ensure_ascii=False,
        )
        + "。登记标签与正文报告版本分列，登记标签不用于推断正文会议号或报告版本。"
    )
    if query["registration_implication"]:
        text += (
            "\n\n登记状态仅属于来源登记记录，不能单独证明某项技术提案已被正式采纳。"
            "具体采纳结论须由相应会议决定或规范条款支持；此身份查询不推断该提案实际是否已获采纳。"
        )
    return text, dict(
        revision=REVISION,
        query=query,
        facts=[f.model_dump(mode="json") for f in facts],
        registered_source_metadata=metadata,
        authority="LITERAL_IDENTITY_AND_REGISTERED_METADATA_ONLY_NOT_TECHNICAL_SUPPORT",
    )
