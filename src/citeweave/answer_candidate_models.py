"""Immutable native candidate receipts, separate from accepted product answers."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from citeweave.domain import Base


class NativeCandidateRow(Base):
    __tablename__ = "cw7_native_candidates"
    __table_args__ = (
        UniqueConstraint("conversation_run_id"),
        UniqueConstraint("agent_run_id"),
        UniqueConstraint("provider_phase_id"),
        CheckConstraint(
            "(conversation_run_id IS NOT NULL)::int + (agent_run_id IS NOT NULL)::int = 1",
            name="ck_native_candidate_owner",
        ),
        CheckConstraint("payload_sha256 ~ '^[0-9a-f]{64}$'", name="ck_native_candidate_hash"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    workspace_id: Mapped[UUID] = mapped_column()
    conversation_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw5_runs.id"))
    agent_run_id: Mapped[UUID | None] = mapped_column(ForeignKey("cw6_agent_runs.id"))
    provider_phase_id: Mapped[UUID] = mapped_column(ForeignKey("cw4_provider_phases.id"))
    request_wire: Mapped[str] = mapped_column(Text)
    raw_output: Mapped[str] = mapped_column(Text)
    candidate_text: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
    payload_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CandidateValidationRow(Base):
    __tablename__ = "cw7_candidate_validations"
    __table_args__ = (
        UniqueConstraint("candidate_id", "revision"),
        CheckConstraint("revision = 'bounded-source-validation-v1'", name="ck_candidate_validation_revision"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("cw7_native_candidates.id"))
    revision: Mapped[str] = mapped_column(String(80))
    owner: Mapped[UUID] = mapped_column()
    fence: Mapped[int | None] = mapped_column()
    native_sha256: Mapped[str] = mapped_column(String(64))
    text: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB)
    payload_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RunValidationPolicyRow(Base):
    __tablename__ = "cw7_run_validation_policies"
    conversation_run_id: Mapped[UUID] = mapped_column(ForeignKey("cw5_runs.id"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(80))
    owner: Mapped[UUID] = mapped_column()
    fence: Mapped[int] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
