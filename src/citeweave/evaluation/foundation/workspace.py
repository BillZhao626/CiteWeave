"""Explicit, authenticated, workspace-bound read projection. Never browse raw archives."""

import json
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import Field

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Score
from citeweave.evaluation.foundation.core import MetricDefinition
from citeweave.evaluation.foundation.development_projection import (
    DevelopmentDiagnosticView,
    DevelopmentJudgeView,
)
from citeweave.evaluation.foundation.expert_projection import AnswerReviewView, CampaignView, ExpertReviewView
from citeweave.evaluation.foundation.quality_workspace import QualityWorkspaceView


class EvidenceView(Contract):
    source_id: str
    source_version: str
    document_version_id: str
    block_id: str
    start: int
    end: int
    sha256: str


class TraceView(Contract):
    stage: str
    complete: bool
    candidate_count: int
    necessary_groups: tuple[str, ...] = ()
    lost_groups: tuple[str, ...] = ()
    trace_sha256: str


class ProvisionalDiagnostic(Contract):
    metric: str
    numerator: int
    denominator: int
    origin: Literal["PROVISIONAL_AI_REVIEW"] = "PROVISIONAL_AI_REVIEW"
    formal: Literal[False] = False


class TaskView(Contract):
    id: str
    family: str
    kind: Literal["RAG", "AGENT"]
    question: str = Field(max_length=4000)
    dimensions: tuple[str, ...]
    source_clusters: tuple[str, ...]
    difficulty: str
    execution_status: str
    evidence_level: Literal[
        "REAL_E2",
        "REAL_E4BC",
        "REAL_DEVELOPMENT",
        "GOLD_ONLY",
        "SYNTHETIC_AGENT_ENGINEERING",
        "SYNTHETIC_RAG_ENGINEERING",
    ]
    gold_status: str
    review_status: Literal["PENDING", "IMPORTED_HUMAN", "DISAGREEMENT_PENDING", "ADJUDICATED"] = "PENDING"
    output_available: bool
    execution: ArtifactRef | None
    score_revision: ArtifactRef | None
    rubric: ArtifactRef | None
    scores: tuple[Score, ...]
    failure_categories: tuple[str, ...]
    trace: tuple[TraceView, ...] = ()
    evidence: tuple[EvidenceView, ...] = ()
    elapsed_ms: float | None = None
    estimated_cny: float | None = None
    provider_calls: int | None = None
    provisional: tuple[ProvisionalDiagnostic, ...] = ()
    review_imports: tuple[ArtifactRef, ...] = ()
    task: ArtifactRef | None = None
    dataset: ArtifactRef | None = None
    experiment: ArtifactRef | None = None
    gold: ArtifactRef | None = None
    score_gold: ArtifactRef | None = None
    expert_review: ExpertReviewView | None = None
    answer_review: AnswerReviewView | None = None
    development: DevelopmentDiagnosticView | None = None


class ComparisonView(Contract):
    id: str
    baseline: ArtifactRef
    candidate: ArtifactRef
    planned: int
    common: int
    compatible: int
    measured_pairs: int
    reason: str
    basis: Literal["LEGACY", "CONTROLLED_RETRIEVAL"] = "LEGACY"


class CalibrationView(Contract):
    human_gold: int
    human_assessments: int
    judge_calls: int | None
    judge_results: tuple[ArtifactRef, ...] = ()
    judge_diagnostics: tuple[DevelopmentJudgeView, ...] = ()
    status: Literal["NOT_MEASURED", "OBSERVED_INPUT_LABELS"]
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    critical_miss_rate: float | None = None
    human_agreement: float | None = None
    protocol: ArtifactRef
    blind_queue: tuple[str, ...]
    certification: Literal["PENDING"] = "PENDING"


class WorkspaceSnapshot(Contract):
    revision: Literal["evaluation-workspace-v1"] = "evaluation-workspace-v1"
    workspace_id: UUID
    id: str
    version: str
    dataset: ArtifactRef
    experiment: ArtifactRef
    real_planned: int
    real_families: int
    real_statuses: dict[str, int]
    scientific_status: Literal["PROVISIONAL_DIAGNOSTICS_ONLY"]
    tasks: tuple[TaskView, ...]
    comparisons: tuple[ComparisonView, ...]
    calibration: CalibrationView
    provider_calls_this_run: Literal[0] = 0
    metrics: tuple[MetricDefinition, ...] = ()
    campaigns: tuple[CampaignView, ...] = ()
    quality: QualityWorkspaceView | None = None


def read_snapshot(root: Path | None, workspace: UUID):
    if root is None:
        raise ValueError("evaluation_workspace_unconfigured")
    root = Path(root).absolute()
    path = root / "workspace.json"
    if any(p.is_symlink() or p.is_junction() for p in (path, root, *root.parents)):
        raise ValueError("evaluation_workspace_unsafe_path")
    if not path.is_file() or path.stat().st_size > 4_000_000:
        raise ValueError("evaluation_workspace_unavailable")
    try:
        value = WorkspaceSnapshot.model_validate(json.loads(path.read_bytes()))
    except (ValueError, OSError):
        raise ValueError("evaluation_workspace_invalid") from None
    if value.workspace_id != workspace:
        raise ValueError("evaluation_workspace_scope_mismatch")
    return value
