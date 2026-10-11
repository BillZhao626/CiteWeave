"""Agent lifecycle facts, sharing cw4 ProviderPhase reservations and outcomes."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from citeweave.domain import Base, Stamp


class AgentRunRow(Stamp, Base):
    __tablename__ = "cw6_agent_runs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "key"),
        CheckConstraint("status IN ('RUNNING','COMPLETED','REFUSED','FAILED','UNKNOWN','LIMIT')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(index=True)
    key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    request: Mapped[dict] = mapped_column(JSONB)
    configuration: Mapped[dict] = mapped_column(JSONB)
    owner: Mapped[UUID] = mapped_column(default=uuid4)
    status: Mapped[str] = mapped_column(String(24), default="RUNNING")
    stage: Mapped[str] = mapped_column(String(40), default="admitted")
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(80))
    trace: Mapped[list] = mapped_column(JSONB, default=list)
    max_yuan: Mapped[Decimal] = mapped_column(Numeric(12, 8))
