"""Offline preparation over Core Task/Gold; no execution, provider or business authority."""

import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    Contract,
    Dataset,
    Gold,
    Source,
    Task,
    canonical,
    digest,
)
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup


class TextBlock(Contract):
    id: str = Field(min_length=1)
    page: int = Field(ge=1)
    text: str = Field(min_length=1)


class Material(Contract):
    source: Source
    parser_revision: str
    canonical_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    text_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    blocks: tuple[TextBlock, ...] = Field(min_length=1)
    authority: Literal["FILE_ONLY", "HISTORICAL_BINDING_REPLAY"]
    document_version_id: str | None = None
    rights: str = Field(min_length=1)

    @model_validator(mode="after")
    def integrity(self):
        if (
            len({b.id for b in self.blocks}) != len(self.blocks)
            or digest([b.model_dump(mode="json") for b in self.blocks]) != self.text_sha256
        ):
            raise ValueError("material_text_identity_mismatch")
        return self


class InputTurn(Contract):
    id: str
    role: Literal["user", "assistant", "tool"]
    content: str = Field(min_length=1)
    depends_on: tuple[str, ...] = ()
    source_ids: tuple[str, ...] = ()
    evidence_authority: Literal["NONE"] = "NONE"


class ToolExpectation(Contract):
    name: Literal["search_evidence", "read_source_metadata", "read_evidence_spans"]
    arguments: dict
    depends_on: tuple[int, ...] = ()
    outcome: Literal["OK", "EMPTY", "DENIED", "ERROR", "TIMEOUT"] = "OK"


class PreparedCase(Contract):
    task: Task
    version: str = Field(min_length=1)
    split: Literal["Development", "Regression", "Safety", "TestCandidate"]
    category: Literal["A", "B", "C", "D", "E", "F", "G"]
    case_kind: Literal["SEMANTIC", "CONVERSATION", "AGENT", "ENGINEERING"]
    objective: str = Field(min_length=1)
    difficulty_reason: str = Field(min_length=1)
    origin: ArtifactRef
    reused: bool
    original_case_id: str | None = None
    previous_case: ArtifactRef | None = None
    revision_reason: str = "New candidate in a separate exposed preparation dataset"
    usage_history: tuple[str, ...] = ()
    historical_execution_status: Literal["NOT_RECONCILED", "NEW_NOT_RUN"] = "NEW_NOT_RUN"
    history: tuple[InputTurn, ...] = ()
    tools: tuple[ToolExpectation, ...] = ()
    fixture_inputs: dict = Field(default_factory=dict)
    tool_policy: Literal["OPTIONAL", "REQUIRED", "FORBIDDEN"] = "OPTIONAL"
    gold: Gold
    groups: tuple[SupportGroup, ...] = ()
    aspects: tuple[Aspect, ...] = ()
    aspect_reasons: dict[str, str]
    alternatives: tuple[str, ...] = Field(min_length=1)
    forbidden_claims: tuple[str, ...] = Field(min_length=1)
    answerability: Literal["ANSWERABLE", "PARTIAL", "UNANSWERABLE", "CLARIFY", "RULE_ONLY"]
    refusal_boundary: str = Field(min_length=1)
    review_status: Literal["HUMAN_REVIEW_PENDING"] = "HUMAN_REVIEW_PENDING"
    semantic_support: Literal["AI_PROPOSED_NOT_HUMAN_VERIFIED"] = "AI_PROPOSED_NOT_HUMAN_VERIFIED"
    exposure: Literal["DEVELOPMENT_EXPOSED"] = "DEVELOPMENT_EXPOSED"
    legacy_human_approval: ArtifactRef | None = None
    review_risks: tuple[str, ...] = Field(min_length=1)
    # Related variants remain visible, never independent samples.
    correlation_note: str = Field(min_length=1)

    @model_validator(mode="after")
    def consistency(self):
        if self.gold.task_id != self.task.id or self.gold.status != "PROVISIONAL":
            raise ValueError("candidate_cannot_self_approve")
        if self.task.split == "SealedConfirmation":
            raise ValueError("protected_content_not_preparation_input")
        expected_split = (
            "Challenge"
            if self.split == "Safety"
            else ("Diagnostic" if self.split == "TestCandidate" else self.split)
        )
        if self.task.split != expected_split:
            raise ValueError("preparation_core_split_mismatch")
        if self.task.history_turns != len(self.history):
            raise ValueError("history_count_mismatch")
        seen: set[str] = set()
        for turn in self.history:
            if turn.id in seen or not set(turn.depends_on) <= seen:
                raise ValueError("history_order_or_dependency_invalid")
            seen.add(turn.id)
        ids = {g.group_id for g in self.groups}
        aspects = {a.aspect_id for a in self.aspects}
        if len(ids) != len(self.groups) or len(aspects) != len(self.aspects):
            raise ValueError("duplicate_group_or_aspect")
        if set(self.gold.required_aspects) != aspects or set(self.aspect_reasons) != aspects:
            raise ValueError("gold_aspect_membership_mismatch")
        if any(not set(a.required_groups) <= ids for a in self.aspects):
            raise ValueError("aspect_without_evidence")
        if self.answerability in {"ANSWERABLE", "PARTIAL"} and not self.aspects:
            raise ValueError("answerable_without_aspects")
        if self.gold.evidence_refs != tuple(digest(g) for g in self.groups):
            raise ValueError("gold_evidence_identity_mismatch")
        if (
            self.tool_policy == "FORBIDDEN"
            and self.tools
            or self.tool_policy == "REQUIRED"
            and not self.tools
        ):
            raise ValueError("tool_policy_mismatch")
        for i, tool in enumerate(self.tools):
            if any(j < 0 or j >= i for j in tool.depends_on):
                raise ValueError("tool_dependency_invalid")
            _check_tool(tool)
        if self.case_kind == "ENGINEERING":
            if (
                self.fixture_inputs.get("kind") != "DETERMINISTIC_ENGINEERING_CONTROL"
                or self.fixture_inputs.get("provider_calls_allowed") != 0
                or any(not self.fixture_inputs.get(k) for k in ("initial", "events", "expected", "tests"))
            ):
                raise ValueError("engineering_control_fixture_required_provider_free")
        return self


def _check_tool(tool):
    # The public runtime's Pydantic schema remains authoritative.
    from citeweave.agent_contract import MetadataArguments, SearchArguments, SpanArguments

    models = {
        "search_evidence": SearchArguments,
        "read_source_metadata": MetadataArguments,
        "read_evidence_spans": SpanArguments,
    }
    models[tool.name].model_validate(tool.arguments)


class Preparation(Contract):
    revision: Literal["evaluation-preparation-v1"] = "evaluation-preparation-v1"
    id: str
    version: str
    source_commit: str
    materials: tuple[Material, ...]
    cases: tuple[PreparedCase, ...] = Field(min_length=1)
    excluded: tuple[dict, ...] = ()
    historical_inventory: tuple[dict, ...]
    independent_test_capacity: int = Field(default=70, ge=60, le=80)
    independent_test_content: Literal["ABSENT_CUSTODIAN_REQUIRED"] = "ABSENT_CUSTODIAN_REQUIRED"
    provider_calls: Literal[0] = 0


def material_key(material):
    return (material.source.id, material.parser_revision, material.canonical_sha256)


def validate_preparation(value):
    data = Preparation.model_validate(
        value.model_dump(mode="json") if isinstance(value, Preparation) else value
    )
    materials = {material_key(m): m for m in data.materials}
    if len(materials) != len(data.materials):
        raise ValueError("duplicate_material")
    ids = [c.task.id for c in data.cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate_case")
    source_ids = {m.source.id for m in data.materials}
    source_versions: dict[str, str] = {}
    for material in data.materials:
        old = source_versions.setdefault(material.source.id, material.source.sha256)
        if old != material.source.sha256:
            raise ValueError("source_id_reused_for_different_bytes")
    evidence_count = 0
    for case in data.cases:
        if not set(case.task.source_ids) <= source_ids:
            raise ValueError("case_source_missing")
        seen_ranges = set()
        for group in case.groups:
            for alternative in group.alternatives:
                current = set()
                for span in alternative:
                    if span.source_id not in case.task.source_ids:
                        raise ValueError("out_of_scope_evidence")
                    key = (span.source_id, span.parser_revision, span.canonical_sha256)
                    if key not in materials:
                        raise ValueError("source_material_missing_or_version_changed")
                    material = materials[key]
                    blocks = {b.id: b for b in material.blocks}
                    block = blocks.get(span.block_id)
                    if (
                        (material.source.sha256, material.source.version)
                        != (span.source_sha256, span.source_version)
                        or block is None
                        or block.page != span.page_number
                    ):
                        raise ValueError("source_version_page_or_block_mismatch")
                    quote = block.text[span.start_offset : span.end_offset]
                    if (
                        span.end_offset > len(block.text)
                        or hashlib.sha256(quote.encode()).hexdigest() != span.quote_sha256
                    ):
                        raise ValueError("source_span_or_quote_mismatch")
                    identity = digest(span)
                    if identity in current:
                        raise ValueError("duplicate_evidence_in_alternative")
                    current.add(identity)
                    seen_ranges.add(identity)
        evidence_count += len(seen_ranges)
    flags = contamination(data.cases)
    if any(f["kind"] == "DUPLICATE_QUESTION" for f in flags):
        raise ValueError("duplicate_question")
    if any(f["blocks_test_independence"] for f in flags):
        raise ValueError("test_candidate_contamination")
    return data, dict(
        case_count=len(data.cases),
        families=len({c.task.family_id for c in data.cases}),
        input_turns=sum(1 + len(c.history) for c in data.cases),
        conversation_units=sum(c.case_kind == "CONVERSATION" for c in data.cases),
        conversation_families=len({c.task.family_id for c in data.cases if c.case_kind == "CONVERSATION"}),
        conversation_prefix_turns=sum(len(c.history) for c in data.cases if c.case_kind == "CONVERSATION"),
        agent_tasks=sum(c.case_kind == "AGENT" for c in data.cases),
        engineering_cases=sum(c.case_kind == "ENGINEERING" for c in data.cases),
        reused=sum(c.reused for c in data.cases),
        new=sum(not c.reused for c in data.cases),
        legacy_human_approved_views=sum(c.legacy_human_approval is not None for c in data.cases),
        new_human_approved=0,
        pending=len(data.cases),
        categories=dict(Counter(c.category for c in data.cases)),
        kinds=dict(Counter(c.case_kind for c in data.cases)),
        splits=dict(Counter(c.split for c in data.cases)),
        difficulties=dict(Counter(c.task.difficulty for c in data.cases)),
        evidence_occurrences=evidence_count,
        source_files=len(source_ids),
        fixed_pdf_sources=len(
            {
                m.source.id
                for m in data.materials
                if m.source.structure == "fixed_pdf" or m.source.structure == "normative_text_pdf"
            }
        ),
        synthetic_source_materials=len(
            {m.source.id for m in data.materials if m.source.domain == "synthetic_mechanism"}
        ),
        physical_text="VERIFIED_AGAINST_FIXED_LOCAL_MATERIALS",
        semantic_support="AI_PROPOSED_HUMAN_PENDING",
        contamination=flags,
        independent_test_frozen=0,
        independent_test_capacity=data.independent_test_capacity,
    )


def contamination(cases):
    """Deterministic screening, not a semantic deduplication oracle."""
    rows = []
    for i, left in enumerate(cases):
        lq = re.sub(r"\W+", "", left.task.question.casefold())
        le = {digest(r) for g in left.groups for a in g.alternatives for r in a}
        for right in cases[i + 1 :]:
            rq = re.sub(r"\W+", "", right.task.question.casefold())
            revidence = {digest(r) for g in right.groups for a in g.alternatives for r in a}
            overlap = le & revidence
            shared = set(left.task.correlation_keys) & set(right.task.correlation_keys)
            family = left.task.family_id == right.task.family_id
            similar = SequenceMatcher(None, lq, rq).ratio() >= 0.88
            same_input = left.history == right.history and left.task.source_ids == right.task.source_ids
            if lq == rq or similar or overlap or shared or family:
                rows.append(
                    dict(
                        left=left.task.id,
                        right=right.task.id,
                        kind="DUPLICATE_QUESTION"
                        if lq == rq and same_input
                        else "CONTEXT_VARIANT"
                        if lq == rq
                        else ("NEAR_QUESTION" if similar else "CORRELATED_SUPPORT_OR_FAMILY"),
                        shared_ranges=len(overlap),
                        shared_keys=sorted(shared),
                        disposition="EXPOSED_CORRELATED_REVIEW_UNITS_NOT_INDEPENDENT_SAMPLES",
                        blocks_test_independence="TestCandidate" in {left.split, right.split},
                    )
                )
    return rows


def core_inputs(data, *, purpose="development"):
    data, _ = validate_preparation(data)
    if purpose not in {"development", "regression", "safety", "engineering"}:
        raise ValueError("protected_test_admission_unavailable")
    allowed = {
        "development": {"Development"},
        "regression": {"Regression"},
        "safety": {"Safety"},
        "engineering": {"Safety"},
    }[purpose]
    selected = tuple(
        c
        for c in data.cases
        if c.split in allowed and (c.case_kind == "ENGINEERING") == (purpose == "engineering")
    )
    if not selected:
        raise ValueError("split_empty")
    sources = {m.source.id: m.source for m in data.materials}
    dataset = Dataset(
        id=data.id,
        version=data.version,
        exposure="DEVELOPMENT_EXPOSED",
        license="Per-source rights; raw materials excluded from publication",
        provenance="Offline preparation; execution and formal semantic labels absent",
        sources=tuple(sources[k] for k in sorted(sources)),
        tasks=tuple(c.task for c in selected),
        limitations=("Not an independent blind benchmark", "No provider execution grant"),
    )
    return dataset, tuple(c.gold for c in selected)


def load_preparation(path, *, purpose="development"):
    # Custody check precedes content read. No generic existing Holdout loader is called.
    if purpose not in {"development", "regression", "safety", "engineering", "review"}:
        raise ValueError("protected_test_admission_unavailable")
    path = Path(path)
    admission = json.loads(path.with_suffix(".admission.json").read_bytes())
    if admission.get("custody") != "DEVELOPMENT_EXPOSED" or admission.get("dataset_filename") != path.name:
        raise ValueError("protected_or_wrong_dataset_custody")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != admission.get("sha256"):
        raise ValueError("preparation_bytes_changed")
    return validate_preparation(json.loads(raw))[0]


def planned_inputs(data, *, purpose="development"):
    """Whitelist future user input; Gold and fixture expectations never enter model_input."""
    core, _ = core_inputs(data, purpose=purpose)
    selected = {t.id for t in core.tasks}
    rows = []
    for case in data.cases:
        if case.task.id not in selected:
            continue
        history = [{"role": h.role, "content": h.content} for h in case.history]
        environment = dict(case.fixture_inputs)
        if case.origin.id == "citeweave-v02a-development-v3":
            original_prefix = [json.loads(h.content) for h in case.history]
            environment["original_prefix_seed_metadata"] = original_prefix
            history = [{"role": "user", "content": p["question"]} for p in original_prefix]
        model_input = (
            None
            if case.case_kind == "ENGINEERING"
            else dict(
                question=case.task.question,
                history=history,
                scope_source_ids=case.task.source_ids,
            )
        )
        rows.append(
            dict(
                case_id=case.task.id,
                case_version=case.version,
                case_sha256=digest(case),
                case_kind=case.case_kind,
                model_input=model_input,
                fixture_environment=environment,
                fixture_environment_is_model_prompt=False,
                provider_authorization="NONE",
                status="NOT_RUN",
                actual_generation_context=None,
                actual_output=None,
            )
        )
    return rows


class HumanDecision(Contract):
    revision: Literal["preparation-human-decision-v1"] = "preparation-human-decision-v1"
    dataset_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    case_id: str
    case_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    decision: Literal["APPROVE", "REVISE", "REJECT", "UNSURE"]
    reviewer_id: str | None = None
    reviewer_class: Literal["HUMAN"] | None = None
    timestamp: str | None = None
    attestation: ArtifactRef | None = None
    checked_items: tuple[str, ...] = ()
    comment: str = Field(min_length=1)
    revised_gold_text: str | None = None
    revised_aspects: tuple[str, ...] | None = None
    supersedes: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    source_record: str = Field(min_length=1)


def _review_event(data, cases, decision, attestations):
    from citeweave.evaluation.foundation.gold_workflow import REQUIRED_CHECKS

    case = cases.get(decision.case_id)
    if case is None or decision.dataset_sha256 != digest(data) or decision.case_sha256 != digest(case):
        raise ValueError("review_case_or_dataset_mismatch")
    if decision.decision == "APPROVE":
        if (
            not decision.reviewer_id
            or not decision.reviewer_id.strip()
            or decision.reviewer_class != "HUMAN"
            or not decision.timestamp
            or not decision.attestation
        ):
            raise ValueError("human_approval_attestation_missing")
        timestamp = datetime.fromisoformat(decision.timestamp)
        if timestamp.tzinfo is None or not set(REQUIRED_CHECKS) <= set(decision.checked_items):
            raise ValueError("human_approval_checks_or_timezone_missing")
        if decision.revised_gold_text or decision.revised_aspects:
            raise ValueError("gold_revision_requires_new_candidate_and_review")
        proof = attestations.get(decision.attestation.sha256)
        if (
            proof is None
            or not proof.strip()
            or hashlib.sha256(proof).hexdigest() != decision.attestation.sha256
        ):
            raise ValueError("human_attestation_bytes_missing_or_changed")
    status = {
        "APPROVE": "HUMAN_APPROVED",
        "REVISE": "HUMAN_REVISE",
        "REJECT": "HUMAN_REJECTED",
        "UNSURE": "HUMAN_REVIEW_PENDING",
    }[decision.decision]
    if decision.decision in {"REVISE", "REJECT"} and (
        decision.reviewer_class != "HUMAN" or not decision.reviewer_id
    ):
        status = "DECLARED_" + decision.decision + "_UNATTESTED"
    return dict(
        revision="preparation-review-event-v1",
        decision=decision.model_dump(mode="json"),
        status=status,
        authenticity="EXPLICIT_HUMAN_DECLARATION_OWNER_ATTESTATION_NOT_CRYPTOGRAPHIC_IDENTITY",
        original_gold=case.gold.model_dump(mode="json"),
    )


def import_decisions(data, values, directory, *, attestations=None):
    data, _ = validate_preparation(data)
    cases = {c.task.id: c for c in data.cases}
    decisions = [HumanDecision.model_validate(v) for v in values]
    events = {}
    directory = Path(directory)
    attestations = dict(attestations or {})
    if (directory / "attestations").exists():
        for path in sorted((directory / "attestations").glob("*.txt")):
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != path.stem:
                raise ValueError("human_attestation_archive_tampered")
            attestations[path.stem] = raw
    if directory.exists():
        for path in sorted(directory.glob("*.json")):
            event = json.loads(path.read_bytes())
            identity = digest(event)
            if path.stem != identity or event["decision"]["dataset_sha256"] != digest(data):
                raise ValueError("review_event_tampered_or_wrong_dataset")
            if event != _review_event(
                data, cases, HumanDecision.model_validate(event["decision"]), attestations
            ):
                raise ValueError("review_event_status_or_gold_forged")
            events[identity] = event
    for decision in decisions:
        event = _review_event(data, cases, decision, attestations)
        identity = digest(event)
        if identity in events:
            continue
        prior = [
            (k, e)
            for k, e in events.items()
            if e["decision"]["case_id"] == decision.case_id
            and e["decision"]["reviewer_id"] == decision.reviewer_id
        ]
        superseded = {e["decision"].get("supersedes") for e in events.values()}
        active_for_reviewer = [k for k, _ in prior if k not in superseded]
        if decision.supersedes:
            if active_for_reviewer != [decision.supersedes]:
                raise ValueError("review_supersession_not_current_same_reviewer")
        elif active_for_reviewer:
            raise ValueError("changed_review_requires_explicit_supersedes")
        events[identity] = event
    # Validate the full batch before writing any events; immutable per-event files.
    directory.mkdir(parents=True, exist_ok=True)
    for event in events.values():
        if event["status"] == "HUMAN_APPROVED":
            identity = event["decision"]["attestation"]["sha256"]
            path = directory / "attestations" / (identity + ".txt")
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(attestations[identity])
    for identity, event in events.items():
        path = directory / (identity + ".json")
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(canonical(event))
    superseded = {e["decision"].get("supersedes") for e in events.values()}
    active = {k: e for k, e in events.items() if k not in superseded}
    approved = []
    for case_id, case in cases.items():
        reviews = [(k, e) for k, e in active.items() if e["decision"]["case_id"] == case_id]
        if reviews and all(e["status"] == "HUMAN_APPROVED" for _, e in reviews):
            approved.append(
                Gold.model_validate(
                    {
                        **case.gold.model_dump(mode="json"),
                        "status": "HUMAN_REVIEWED",
                        "version": case.gold.version + "-human-" + digest(reviews)[:12],
                        "review_receipt": ArtifactRef(
                            id=case_id + "-human-declarations", version="1", sha256=digest(reviews)
                        ),
                    }
                ).model_dump(mode="json")
            )
    return dict(
        events=len(events),
        active_decisions=len(active),
        approved_golds=approved,
        statuses=dict(Counter(e["status"] for e in active.values())),
        source_dataset_sha256=digest(data),
        candidate_modified=False,
    )
