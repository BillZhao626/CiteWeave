"""Exportable human evidence packets and explicit, independently attested reviews.

Files reference PG evidence; they are not a new business authority. Hashes bind
declarations, not signatures. The owner must establish each human's identity.
"""

from html import escape
from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Gold, Source, Task, digest
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup


class EvidenceExcerpt(Contract):
    source_id: str
    source_version: str
    source_sha256: str
    document_version_id: str
    canonical_sha256: str
    index_name: str
    block_id: str
    page_number: int
    start_offset: int
    end_offset: int
    quote: str
    context: str
    attribution: str
    source_url: str


class ReviewPacket(Contract):
    revision: str = "human-gold-packet-v1"
    id: str
    task: Task
    dataset: ArtifactRef
    proposed_gold: Gold
    groups: tuple[SupportGroup, ...]
    aspects: tuple[Aspect, ...]
    answerability: Literal["ANSWERABLE", "PARTIAL", "UNANSWERABLE", "UNCERTAIN"]
    scope_limitations: str
    evidence: tuple[EvidenceExcerpt, ...]
    source_catalogue: tuple[Source, ...]
    # Full authorized parsed source is local-only, for absence/alternative review.
    full_source_text: dict[str, str]
    rubric: ArtifactRef
    instructions: str
    author_id: str
    exposure: Literal["DEVELOPMENT_EXPOSED", "PUBLIC"]
    previous_gold: ArtifactRef | None = None
    revision_reason: str | None = None

    @model_validator(mode="after")
    def identity(self):
        if self.task.split == "SealedConfirmation" or self.proposed_gold.status != "PROVISIONAL":
            raise ValueError("sealed_or_already_approved_packet_not_allowed")
        if set(self.task.source_ids) != {s.id for s in self.source_catalogue} or set(
            self.full_source_text
        ) != set(self.task.source_ids):
            raise ValueError("packet_full_scope_sources_required")
        if self.proposed_gold.task_id != self.task.id:
            raise ValueError("packet_gold_task_mismatch")
        if set(self.proposed_gold.required_aspects) != {a.aspect_id for a in self.aspects}:
            raise ValueError("packet_aspect_mismatch")
        groups = {g.group_id for g in self.groups}
        if len(groups) != len(self.groups) or any(not set(a.required_groups) <= groups for a in self.aspects):
            raise ValueError("packet_support_group_mismatch")
        if self.answerability in {"ANSWERABLE", "PARTIAL"} and not self.aspects:
            raise ValueError("answerable_packet_without_aspects")
        if self.previous_gold is not None and (
            not self.revision_reason or self.previous_gold.version == self.proposed_gold.version
        ):
            raise ValueError("gold_revision_requires_new_version_and_reason")
        return self


def build_packet(
    *,
    resolver,
    task,
    dataset,
    gold,
    groups,
    aspects,
    rubric,
    instructions,
    author_id,
    answerability,
    scope_limitations,
    packet_id,
    **revision,
):
    if set(task.source_ids) != set(resolver.by_source):
        raise ValueError("packet_task_source_scope_mismatch")
    evidence, seen = [], set()
    for group in groups:
        for alternative in group.alternatives:
            for original in alternative:
                resolved = resolver.resolve(original)
                if digest(original) in seen:
                    continue
                seen.add(digest(original))
                binding = resolver.by_source[original.source_id]
                block = next(b for b in binding.blocks if b.block_id == original.block_id)
                evidence.append(
                    EvidenceExcerpt(
                        source_id=original.source_id,
                        source_version=original.source_version,
                        source_sha256=original.source_sha256,
                        document_version_id=resolved.document_version_id,
                        canonical_sha256=original.canonical_sha256,
                        index_name=resolved.index_name,
                        block_id=original.block_id,
                        page_number=original.page_number,
                        start_offset=original.start_offset,
                        end_offset=original.end_offset,
                        quote=block.text[original.start_offset : original.end_offset],
                        context=block.text,
                        attribution=binding.source.license,
                        source_url=binding.source.provenance,
                    )
                )
    return ReviewPacket(
        id=packet_id,
        task=task,
        dataset=dataset,
        proposed_gold=gold,
        groups=groups,
        aspects=aspects,
        answerability=answerability,
        scope_limitations=scope_limitations,
        evidence=tuple(evidence),
        source_catalogue=tuple(b.source for b in resolver.bindings),
        full_source_text={
            b.source.id: "\n".join(f"{block.block_id} | {block.text}" for block in b.blocks)
            for b in resolver.bindings
        },
        rubric=rubric,
        instructions=instructions,
        author_id=author_id,
        exposure="DEVELOPMENT_EXPOSED",
        **revision,
    )


class HumanReviewer(Contract):
    id: str = Field(min_length=1)
    role: Literal["HUMAN"] = "HUMAN"
    owner_attestation: ArtifactRef


class ReviewDecision(Contract):
    revision: str = "human-gold-decision-v1"
    packet_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    gold_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    rubric_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    reviewer_id: str = Field(min_length=1)
    method: Literal["HUMAN"] = "HUMAN"
    decision: Literal["APPROVE", "REVISE", "DISAGREE", "UNCERTAIN"]
    checked_items: tuple[str, ...]
    rationale: str = Field(min_length=1)
    timestamp: str = Field(min_length=1)
    minutes: float | None = Field(default=None, ge=0)
    independent_blind: bool = False
    # A third human must reference exactly the disputed decisions they inspected.
    adjudicates: tuple[str, ...] = ()


REQUIRED_CHECKS = (
    "physical_ranges",
    "semantic_support",
    "necessary_aspects",
    "alternatives",
    "scope_answerability",
    "source_entity_version",
    "family_exposure",
    "rubric",
)


def approve_gold(packet, decisions, reviewers, *, independent_required=False, adjudication=None):
    packet = ReviewPacket.model_validate(packet.model_dump(mode="json"))
    roster = {r.id: HumanReviewer.model_validate(r.model_dump(mode="json")) for r in reviewers}
    decisions = tuple(ReviewDecision.model_validate(d.model_dump(mode="json")) for d in decisions)
    if len(roster) != len(reviewers) or len({d.reviewer_id for d in decisions}) != len(decisions):
        raise ValueError("duplicate_human_reviewer")

    def check(decision):
        if (
            decision.packet_sha256 != digest(packet)
            or decision.gold_sha256 != digest(packet.proposed_gold)
            or decision.rubric_sha256 != packet.rubric.sha256
        ):
            raise ValueError("review_binding_mismatch")
        if decision.reviewer_id not in roster or decision.reviewer_id == packet.author_id:
            raise ValueError("independent_human_attestation_required")
        if decision.decision == "APPROVE" and not set(REQUIRED_CHECKS) <= set(decision.checked_items):
            raise ValueError("review_checks_incomplete")

    for decision in decisions:
        check(decision)
    if not decisions or (
        independent_required and (len(decisions) < 2 or not all(d.independent_blind for d in decisions))
    ):
        raise ValueError("independent_blind_reviews_required")
    status = "HUMAN_REVIEWED"
    if any(d.decision != "APPROVE" for d in decisions):
        if adjudication is None:
            raise ValueError("gold_disagreement_unresolved")
        adjudication = ReviewDecision.model_validate(adjudication.model_dump(mode="json"))
        check(adjudication)
        if (
            adjudication.reviewer_id in {d.reviewer_id for d in decisions}
            or set(adjudication.adjudicates) != {digest(d) for d in decisions}
            or adjudication.decision != "APPROVE"
        ):
            raise ValueError("independent_adjudication_required")
        status = "ADJUDICATED"
    receipt = dict(
        revision="human-gold-approval-v1",
        packet_sha256=digest(packet),
        gold_sha256=digest(packet.proposed_gold),
        rubric_sha256=packet.rubric.sha256,
        decisions=[d.model_dump(mode="json") for d in decisions],
        adjudication=adjudication.model_dump(mode="json") if adjudication else None,
        reviewers=[roster[k].model_dump(mode="json") for k in sorted(roster)],
        independent_required=independent_required,
    )
    gold = Gold.model_validate(
        {
            **packet.proposed_gold.model_dump(mode="json"),
            "status": status,
            "version": packet.proposed_gold.version + "-" + status.lower(),
            "review_receipt": ArtifactRef(id=packet.id + "-approval", version="1", sha256=digest(receipt)),
        }
    )
    return gold, receipt


def render_packet(packet: ReviewPacket, *, blind=False):
    """Offline HTML without JS, remote requests, output/model/arm or peer decisions.

    Blind source annotation omits proposed Gold/answerability/support grouping.
    Independent confirmation packets require separate custody authority, absent here.
    """
    parts = [
        "<!doctype html><html lang='zh'><meta charset='utf-8'><title>Human Gold Review</title>",
        "<style>body{font:17px/1.6 system-ui;max-width:1000px;margin:40px auto;padding:20px}"
        "pre{white-space:pre-wrap;background:#f4f5f7;padding:16px}table{border-collapse:collapse}"
        "td,th{border:1px solid #bbb;padding:8px}</style>",
        "<h1>Human Gold 审核包 · 待审核</h1>",
        f"<p>Packet SHA256: {digest(packet)}</p><h2>问题</h2><p>{escape(packet.task.question)}</p>",
        f"<p>范围：{escape(', '.join(packet.task.source_ids))}</p>",
        f"<p>{escape(packet.scope_limitations)}</p><h2>审核规则</h2><pre>{escape(packet.instructions)}</pre>",
    ]
    if not blind:
        parts.extend(
            [
                f"<p>Answerability proposal: {escape(packet.answerability)}</p>",
                f"<h2>候选答案（AI 提案）</h2><pre>{escape(packet.proposed_gold.reference or '')}</pre>",
                "<h2>必要方面与支持组</h2><ul>",
            ]
        )
        parts.extend(
            f"<li>{escape(a.aspect_id)}: {escape(a.description)}; AND groups: {escape(', '.join(a.required_groups))}</li>"
            for a in packet.aspects
        )
        parts.append("</ul>")
        for g in packet.groups:
            parts.append(f"<p>{escape(g.group_id)}: OR alternatives</p><ol>")
            for alt in g.alternatives:
                parts.append(
                    "<li>AND: "
                    + escape(
                        "; ".join(f"{r.source_id}/{r.block_id}[{r.start_offset}:{r.end_offset}]" for r in alt)
                    )
                    + "</li>"
                )
            parts.append("</ol>")
    parts.append("<h2>原文、定位与许可</h2>")
    for source in packet.source_catalogue:
        parts.append(
            f"<p>{escape(source.id)} / {escape(source.version)} / SHA256 {source.sha256}<br>"
            f"{escape(source.license)}<br>Source: {escape(source.provenance)}</p>"
            f"<details><summary>查看授权范围内完整解析文本（人工核对遗漏与不可回答性）</summary>"
            f"<pre>{escape(packet.full_source_text[source.id])}</pre></details>"
        )
    for e in packet.evidence:
        parts.extend(
            [
                f"<h3>{escape(e.source_id)} · {escape(e.source_version)} · physical page {e.page_number}</h3>",
                f"<p>{escape(e.block_id)} [{e.start_offset}:{e.end_offset}]</p><pre>{escape(e.context)}</pre>",
                f"<p>核验范围：{escape(e.quote)}</p><p>{escape(e.attribution)}</p>",
                f"<p>Source: {escape(e.source_url)}</p><p>DV: {escape(e.document_version_id)} / Index: {escape(e.index_name)}</p>",
                f"<p>source SHA: {e.source_sha256}<br>canonical SHA: {e.canonical_sha256}</p>",
            ]
        )
    parts.extend(
        [
            "<h2>人工提交</h2><p>逐项检查范围、语义支持、必要方面、替代证据、范围内可回答性、来源版本、独立性、Rubric。",
            "填写 APPROVE / REVISE / DISAGREE / UNCERTAIN、理由、真实审核者身份、时间和实际工作量。",
            "缺少独立第二位人类或仲裁时保持待审核；此页面不会自动批准。</p></html>",
        ]
    )
    return "\n".join(parts)
