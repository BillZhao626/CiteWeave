"""Only durable facts required by M1. Schema lifecycle belongs to Alembic."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from citeweave.native_storage import NativeStructureDetailsJSONB


class Base(DeclarativeBase):
    pass


class Stamp:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnowledgeBaseRow(Stamp, Base):
    __tablename__ = "cw1_knowledge_bases"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="draft")
    key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))


class DocumentRow(Stamp, Base):
    __tablename__ = "cw1_documents"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kb_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_knowledge_bases.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    active_version_id: Mapped[UUID | None] = mapped_column(nullable=True)


class VersionRow(Stamp, Base):
    __tablename__ = "cw1_document_versions"
    __table_args__ = (UniqueConstraint("document_id", "sequence"), UniqueConstraint("kb_id", "key"))
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_documents.id"), index=True)
    kb_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_knowledge_bases.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    filename: Mapped[str] = mapped_column(String(200))
    license: Mapped[str] = mapped_column(String(40))
    source_sha256: Mapped[str] = mapped_column(String(64))
    blob_key: Mapped[str] = mapped_column(String(64))
    canonical_key: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    index_collection: Mapped[str | None] = mapped_column(String(120))
    chunk_count: Mapped[int] = mapped_column(default=0)
    page_count: Mapped[int] = mapped_column(default=0)
    profile: Mapped[dict] = mapped_column(JSONB)
    source_metadata: Mapped[dict] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    bm25: Mapped[dict | None] = mapped_column(JSONB)
    key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))


class IngestionJobRow(Stamp, Base):
    __tablename__ = "cw1_ingestion_jobs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="ingest", server_default="ingest")
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    attempt: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    fence: Mapped[int] = mapped_column(default=0)
    owner: Mapped[str | None] = mapped_column(String(80))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    absolute_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pipeline_version: Mapped[str] = mapped_column(String(100))
    events: Mapped[list] = mapped_column(JSONB, default=list)


class OutboxRow(Base):
    __tablename__ = "cw1_outbox"
    job_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_ingestion_jobs.id"), primary_key=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChunkRow(Base):
    __tablename__ = "cw1_chunks"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    block: Mapped[dict] = mapped_column(JSONB)
    evidence: Mapped[dict] = mapped_column(JSONB)


class QueryRunRow(Stamp, Base):
    __tablename__ = "cw1_query_runs"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(index=True)
    kb_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_knowledge_bases.id"))
    key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    absolute_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    owner: Mapped[UUID | None] = mapped_column()
    fence: Mapped[int | None] = mapped_column()
    runtime_policy: Mapped[str | None] = mapped_column(String(40))
    question: Mapped[str] = mapped_column(Text)
    trace_schema_revision: Mapped[str] = mapped_column(
        String(40), default="legacy-v1", server_default="legacy-v1"
    )
    structural_snapshot: Mapped[dict | None] = mapped_column(JSONB)
    evidence_pack: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(24), default="RUNNING")
    versions: Mapped[list] = mapped_column(JSONB, default=list)
    candidates: Mapped[list] = mapped_column(JSONB, default=list)
    result: Mapped[dict | None] = mapped_column(JSONB)
    usage: Mapped[dict | None] = mapped_column(JSONB)
    reserved_yuan: Mapped[Decimal] = mapped_column(Numeric(12, 8), default=Decimal("0.10"))
    estimated_yuan: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    error_code: Mapped[str | None] = mapped_column(String(80))
    index_bindings: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    runtime_config: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    stages: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    calls: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    error_category: Mapped[str | None] = mapped_column(String(24))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CitationRow(Base):
    __tablename__ = "cw1_citations"
    run_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_query_runs.id"), primary_key=True)
    evidence_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_chunks.id"), primary_key=True)


class IndexRow(Stamp, Base):
    __tablename__ = "cw2_indexes"
    name: Mapped[str] = mapped_column(String(120), primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column(index=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"), index=True)
    job_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_ingestion_jobs.id"))
    fence: Mapped[int] = mapped_column(default=0)
    state: Mapped[str] = mapped_column(String(24), default="BUILDING")
    unit_kind: Mapped[str] = mapped_column(String(24), default="legacy_span", server_default="legacy_span")
    artifact_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw3_structure_artifacts.id"))
    index_profile_hash: Mapped[str | None] = mapped_column(String(64))
    embedding_identity: Mapped[dict | None] = mapped_column(JSONB)
    bm25: Mapped[dict | None] = mapped_column(JSONB)
    bm25_hash: Mapped[str | None] = mapped_column(String(64))


class StructureArtifactRow(Base):
    __tablename__ = "cw3_structure_artifacts"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"), index=True)
    parser_revision: Mapped[str] = mapped_column(String(80))
    profile_hash: Mapped[str] = mapped_column(String(64))
    profile: Mapped[dict] = mapped_column(JSONB)
    canonical_sha: Mapped[str] = mapped_column(String(64))
    tree_hash: Mapped[str] = mapped_column(String(64))
    membership_hash: Mapped[str] = mapped_column(String(64))
    tokenizers: Mapped[dict] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(String(24), default="DRAFT")


class StructureNodeRow(Base):
    __tablename__ = "cw3_structure_nodes"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    artifact_id: Mapped[UUID] = mapped_column(ForeignKey("cw3_structure_artifacts.id"), index=True)
    parent_node_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw3_structure_nodes.id"))
    kind: Mapped[str] = mapped_column(String(24))
    number: Mapped[str | None] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(Text)
    heading_ids: Mapped[list] = mapped_column(JSONB)
    content_ids: Mapped[list] = mapped_column(JSONB)
    reading_order: Mapped[int] = mapped_column(Integer)
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[str] = mapped_column(String(24))
    reasons: Mapped[list] = mapped_column(JSONB)
    details: Mapped[dict] = mapped_column(NativeStructureDetailsJSONB())


class RetrievalChildRow(Base):
    __tablename__ = "cw3_retrieval_children"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"), index=True)
    artifact_id: Mapped[UUID] = mapped_column(ForeignKey("cw3_structure_artifacts.id"), index=True)
    parent_node_id: Mapped[UUID] = mapped_column(ForeignKey("cw3_structure_nodes.id"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    retrieval_text: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[str] = mapped_column(String(64))
    membership_hash: Mapped[str] = mapped_column(String(64))
    tokenizers: Mapped[dict] = mapped_column(JSONB)
    token_counts: Mapped[dict] = mapped_column(JSONB)
    details: Mapped[dict] = mapped_column(JSONB)


class ChildSpanRow(Base):
    __tablename__ = "cw3_child_spans"
    child_id: Mapped[UUID] = mapped_column(ForeignKey("cw3_retrieval_children.id"), primary_key=True)
    evidence_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_chunks.id"), primary_key=True)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"))
    position: Mapped[int] = mapped_column(Integer)


class OperationRow(Stamp, Base):
    __tablename__ = "cw2_operations"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(index=True)
    key: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(24))
    target: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), default="PENDING")
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


class ReadingTurnRow(Base):
    """An append-only local brief with frozen source references and a single successor."""

    __tablename__ = "cw1_reading_turns"
    __table_args__ = (
        UniqueConstraint("workspace_id", "key", name="uq_reading_request"),
        UniqueConstraint("parent_id", name="uq_reading_successor"),
        Index("ix_reading_history", "workspace_id", "kb_id", "created_at"),
        Index("ix_reading_thread", "thread_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    thread_id: Mapped[UUID] = mapped_column()
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_reading_turns.id"))
    workspace_id: Mapped[UUID] = mapped_column()
    kb_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_knowledge_bases.id"))
    key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONB)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchRevisionRow(Base):
    """One append-only local research decision. A topic has a single successor per revision."""

    __tablename__ = "cw1_research_revisions"
    __table_args__ = (
        UniqueConstraint("parent_id", name="uq_research_successor"),
        Index("ix_research_topics", "workspace_id", "topic_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    topic_id: Mapped[UUID] = mapped_column()
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_research_revisions.id"))
    workspace_id: Mapped[UUID] = mapped_column()
    fingerprint: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONB)
    page_navigation: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchPairRow(Base):
    """A private cross-reading, never a mutation of either referenced study."""

    __tablename__ = "cw1_research_pairs"
    __table_args__ = (
        UniqueConstraint("parent_id", name="uq_research_pair_successor"),
        Index("uq_research_pair_root", "topic_id", unique=True, postgresql_where=text("parent_id IS NULL")),
        Index("ix_research_pairs", "workspace_id", "topic_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    topic_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_research_revisions.id"))
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_research_pairs.id"))
    workspace_id: Mapped[UUID] = mapped_column()
    text_revision_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_research_revisions.id"))
    figure_revision_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_research_revisions.id"))
    payload: Mapped[dict] = mapped_column(JSONB)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ResearchFocusRow(Base):
    """Optional pointer to one collected physical label, never a quote or a finding."""

    __tablename__ = "cw1_research_focus"

    revision_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_research_revisions.id"), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))
    digest: Mapped[str] = mapped_column(String(64))


class ResearchProgressRow(Base):
    """An explicit reader position, ordered by writes under the topic lock."""

    __tablename__ = "cw1_research_progress"
    __table_args__ = (UniqueConstraint("revision_id", name="uq_research_progress_revision"),)

    position: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    revision_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_research_revisions.id"))
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReadingAnswerRow(Base):
    """An opt-in answer cannot change the original question, evidence, or thread head."""

    __tablename__ = "cw1_reading_answers"
    turn_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_reading_turns.id"), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    digest: Mapped[str] = mapped_column(String(64))


class ReadingGroupRow(Base):
    """One optional, version-only comparison group for a committed thread root."""

    __tablename__ = "cw1_reading_groups"
    thread_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_reading_turns.id"), primary_key=True)
    revision: Mapped[UUID] = mapped_column()
    payload: Mapped[dict] = mapped_column(JSONB)
    digest: Mapped[str] = mapped_column(String(64))


class ReadingNoteRow(Base):
    """One local machine interpretation of one immutable, ordered evidence group."""

    __tablename__ = "cw1_reading_notes"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column()
    kb_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_knowledge_bases.id"))
    version_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_document_versions.id"))
    turn_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_reading_turns.id"))
    binding: Mapped[str] = mapped_column(String(64), unique=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CircuitRow(Stamp, Base):
    __tablename__ = "cw2_circuits"
    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, default=dict)


class EvalRunRow(Stamp, Base):
    __tablename__ = "cw2_eval_runs"
    __table_args__ = (UniqueConstraint("workspace_id", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(index=True)
    kb_id: Mapped[UUID] = mapped_column(ForeignKey("cw1_knowledge_bases.id"))
    key: Mapped[str] = mapped_column(String(128))
    dataset_id: Mapped[str] = mapped_column(String(80))
    dataset_hash: Mapped[str] = mapped_column(String(64))
    split: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    versions: Mapped[dict] = mapped_column(JSONB)
    runtime_config: Mapped[dict] = mapped_column(JSONB)
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    runtime_policy: Mapped[str] = mapped_column(String(40), default="eval-durable-v1")
    total_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completeness: Mapped[dict] = mapped_column(JSONB, default=dict)


class EvalCaseRow(Stamp, Base):
    __tablename__ = "cw2_eval_cases"
    eval_run_id: Mapped[UUID] = mapped_column(ForeignKey("cw2_eval_runs.id"), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    query_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_query_runs.id"))
    owner: Mapped[UUID | None] = mapped_column()
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    judge: Mapped[dict] = mapped_column(JSONB, default=dict)
    human_review: Mapped[dict] = mapped_column(JSONB, default=dict)
    judge_reserved_yuan: Mapped[Decimal] = mapped_column(Numeric(12, 8), default=Decimal(0))
    judge_estimated_yuan: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    judge_reserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    execution_attempt: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    dispatch_generation: Mapped[int] = mapped_column(Integer, default=0)
    dispatch_count: Mapped[int] = mapped_column(Integer, default=0)
    dispatch_failures: Mapped[int] = mapped_column(Integer, default=0)
    admission_deferrals: Mapped[int] = mapped_column(Integer, default=0)
    max_admission_deferrals: Mapped[int] = mapped_column(Integer, default=12)
    fence: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    absolute_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phase: Mapped[str | None] = mapped_column(String(24))
    last_error_code: Mapped[str | None] = mapped_column(String(80))
    last_error_category: Mapped[str | None] = mapped_column(String(40))


class EvalOutboxRow(Stamp, Base):
    __tablename__ = "cw4_eval_outbox"
    eval_run_id: Mapped[UUID] = mapped_column(ForeignKey("cw2_eval_runs.id"), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    dispatch_generation: Mapped[int] = mapped_column(Integer, primary_key=True)
    state: Mapped[str] = mapped_column(String(24), default="PENDING")
    next_send_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    send_count: Mapped[int] = mapped_column(Integer, default=0)
    publish_fence: Mapped[int] = mapped_column(Integer, default=0)
    publish_lease: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    task_id: Mapped[str | None] = mapped_column(String(80))


class ProviderPhaseRow(Stamp, Base):
    __tablename__ = "cw4_provider_phases"
    __table_args__ = (
        CheckConstraint(
            "transport_limit BETWEEN 1 AND 3 AND transport_attempt BETWEEN 0 AND transport_limit",
            name="ck_provider_transport_attempt",
        ),
        CheckConstraint(
            "retry_classification IS NULL OR retry_classification IN ('BEFORE_DISPATCH','RETRYABLE_KNOWN','PERMANENT','UNKNOWN')",
            name="ck_provider_retry_classification",
        ),
        UniqueConstraint("logical_key", "phase_attempt"),
        CheckConstraint(
            "agent_run_id IS NULL OR (conversation_run_id IS NULL AND query_run_id IS NULL "
            "AND eval_run_id IS NULL AND case_id IS NULL AND phase IN ('agent-decision','agent-review') "
            "AND phase_attempt=1 AND transport_limit=1 AND authorization_id IS NOT NULL "
            "AND authorization_deadline IS NOT NULL AND request_hash IS NOT NULL "
            "AND input_tokens > 0 AND output_tokens > 0 AND ((provider IS DISTINCT FROM 'llama_cpp_local' AND reserved_yuan > 0) OR (provider='llama_cpp_local' AND reserved_yuan=0)))",
            name="ck_provider_agent_owner",
        ),
        Index(
            "uq_provider_agent_review_run",
            "agent_run_id",
            unique=True,
            postgresql_where=text("agent_run_id IS NOT NULL AND phase='agent-review'"),
        ),
        Index(
            "uq_provider_agent_review_authority",
            "authorization_id",
            unique=True,
            postgresql_where=text("agent_run_id IS NOT NULL AND phase='agent-review'"),
        ),
        # Existing 0008 constraints, now also represented in ORM metadata.
        ForeignKeyConstraint(
            ["eval_run_id", "case_id"], ["cw2_eval_cases.eval_run_id", "cw2_eval_cases.case_id"]
        ),
        CheckConstraint("phase_attempt BETWEEN 1 AND 2"),
        CheckConstraint(
            "conversation_run_id IS NULL OR (query_run_id IS NULL AND eval_run_id IS NULL AND case_id IS NULL)",
            name="ck_provider_conversation_owner",
        ),
        CheckConstraint(
            "conversation_run_id IS NULL OR ("
            "provider IS NOT NULL AND model IS NOT NULL AND price_revision IS NOT NULL AND "
            "authorization_id IS NOT NULL AND authorization_deadline IS NOT NULL AND "
            "input_tokens IS NOT NULL AND input_tokens > 0 AND "
            "output_tokens IS NOT NULL AND output_tokens > 0 AND ((provider IS DISTINCT FROM 'llama_cpp_local' AND reserved_yuan > 0) OR (provider='llama_cpp_local' AND reserved_yuan=0)) AND "
            "prompt_revision IS NOT NULL AND request_hash IS NOT NULL AND "
            "phase IN ('interpretation','generation','generation_review') AND phase_attempt = 1)",
            name="ck_provider_conversation_authorization",
        ),
        CheckConstraint(
            "provider IS DISTINCT FROM 'llama_cpp_local' OR (model IS NOT NULL AND "
            "model IN ('cw-local-qwen3-4b-q4km','cw-local-qwen3-8b-q4km','cw-local-qwen3-14b-q4km') AND "
            "price_revision IS NOT NULL AND price_revision='local-inference-zero-provider-fee-v1' AND reserved_yuan=0 AND "
            "(estimated_yuan IS NULL OR estimated_yuan=0) AND transport_limit=1 AND "
            "(conversation_run_id IS NOT NULL OR agent_run_id IS NOT NULL) AND "
            "query_run_id IS NULL AND eval_run_id IS NULL AND prompt_revision IS NOT NULL AND prompt_revision LIKE 'local:%')",
            name="ck_local_provider_identity",
        ),
        Index(
            "uq_provider_conversation_purpose",
            "conversation_run_id",
            "phase",
            unique=True,
            postgresql_where=text("conversation_run_id IS NOT NULL"),
        ),
        Index(
            "uq_provider_conversation_authorization",
            "authorization_id",
            unique=True,
            postgresql_where=text("conversation_run_id IS NOT NULL"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    eval_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw2_eval_runs.id"))
    case_id: Mapped[str | None] = mapped_column(String(80))
    query_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw1_query_runs.id"))
    conversation_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw5_runs.id"))
    agent_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw6_agent_runs.id"))
    provider: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(160))
    price_revision: Mapped[str | None] = mapped_column(String(100))
    authorization_id: Mapped[UUID | None] = mapped_column()
    authorization_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    prompt_revision: Mapped[str | None] = mapped_column(String(160))
    request_hash: Mapped[str | None] = mapped_column(String(64))
    logical_key: Mapped[str] = mapped_column(String(200))
    phase: Mapped[str] = mapped_column(String(24))
    phase_attempt: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(24), default="PREPARED")
    owner: Mapped[UUID] = mapped_column()
    fence: Mapped[int] = mapped_column(Integer)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reserved_yuan: Mapped[Decimal] = mapped_column(Numeric(12, 8))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_id: Mapped[str | None] = mapped_column(String(200))
    usage: Mapped[dict | None] = mapped_column(JSONB)
    estimated_yuan: Mapped[Decimal | None] = mapped_column(Numeric(12, 8))
    result_hash: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[list | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(80))
    outcome: Mapped[str] = mapped_column(String(24), default="not_dispatched")
    transport_limit: Mapped[int] = mapped_column(Integer, server_default="1", default=1)
    transport_attempt: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    retry_classification: Mapped[str | None] = mapped_column(String(24))
    retry_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProviderEventRow(Base):
    __tablename__ = "cw4_provider_events"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    phase_id: Mapped[UUID] = mapped_column(ForeignKey("cw4_provider_phases.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    kind: Mapped[str] = mapped_column(String(40))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
