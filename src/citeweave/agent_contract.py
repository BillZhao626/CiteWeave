"""A0 read-only execution contracts; model proposals never confer authority."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from citeweave.conversation_contract import DurableDTO, Scope
from citeweave.schemas import Citation


class AgentScope(Scope):
    """Distinct OpenAPI name preserves the existing evidence Scope identity."""


class AgentRequest(DurableDTO):
    goal: str = Field(min_length=1, max_length=2000)
    scope: AgentScope


class SearchArguments(DurableDTO):
    query: str = Field(min_length=1, max_length=1000)


class MetadataArguments(DurableDTO):
    document_version_id: UUID


class SpanArguments(MetadataArguments):
    evidence_id: UUID


class ToolResult(DurableDTO):
    call_id: str
    tool: str
    status: Literal["OK", "INVALID_ARGUMENT", "DENIED", "ERROR", "TIMEOUT", "REPLAY"]
    validation: str
    side_effect: Literal["READ_ONLY"] = "READ_ONLY"
    data: dict = Field(default_factory=dict)
    error_code: str | None = None


class AgentView(DurableDTO):
    revision: Literal["agent-a0-v1"] = "agent-a0-v1"
    id: UUID
    request: AgentRequest
    status: Literal["RUNNING", "COMPLETED", "REFUSED", "FAILED", "UNKNOWN", "LIMIT"]
    stage: str
    created_at: datetime
    deadline: datetime
    final_answer: str | None
    citations: tuple[Citation, ...] = ()
    error_code: str | None
    trace: tuple[dict, ...]
    provider: tuple[dict, ...] = ()
    semantic_support: Literal["NOT_ASSESSED"] = "NOT_ASSESSED"
