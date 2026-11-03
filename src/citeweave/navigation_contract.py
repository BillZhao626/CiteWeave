"""Scoped published locators and advisory search routes; no intent/evidence authority."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from citeweave.conversation_contract import DurableDTO, Scope
from citeweave.evaluation.foundation.contracts import digest
from citeweave.query_evidence import StructuralBinding
from citeweave.source_metadata import source_registration


class NavigationNode(DurableDTO):
    alias: str = Field(pattern=r"^N[1-9][0-9]{0,3}$")
    source_index: int = Field(ge=0)
    node_id: UUID
    kind: Literal["section", "clause", "annex", "native_section", "native_sheet", "native_part"]
    number: str | None
    title: str
    path: tuple[str, ...]
    content_ids_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class NavigationCatalogue(DurableDTO):
    revision: Literal["authorized-published-outline-v1"] = "authorized-published-outline-v1"
    authority: Literal["untrusted_locator_metadata_not_intent_or_answer_evidence"] = (
        "untrusted_locator_metadata_not_intent_or_answer_evidence"
    )
    workspace_id: UUID
    scope: Scope
    bindings: tuple[StructuralBinding, ...]
    nodes: tuple[NavigationNode, ...] = Field(max_length=512)
    omitted: dict[str, int]

    @model_validator(mode="after")
    def identities(self):
        if len({b.version_id for b in self.bindings}) != len(self.bindings) or {
            b.version_id for b in self.bindings
        } != {str(v) for v in self.scope.version_ids}:
            raise ValueError("navigation_catalogue_scope")
        if len({n.alias for n in self.nodes}) != len(self.nodes) or len(
            {(n.source_index, n.node_id) for n in self.nodes}
        ) != len(self.nodes):
            raise ValueError("navigation_catalogue_duplicate_node")
        if any(n.source_index >= len(self.bindings) for n in self.nodes) or any(
            n < 0 for n in self.omitted.values()
        ):
            raise ValueError("navigation_catalogue_binding")
        return self

    def model_payload(self):
        return dict(
            revision=self.revision,
            authority=self.authority,
            catalogue_sha256=digest(self),
            sources=[
                dict(
                    source_index=i,
                    filename=b.filename,
                    document_version_id=b.version_id,
                    **source_registration(b),
                )
                for i, b in enumerate(self.bindings)
            ],
            columns=["alias", "source_index", "section_path"],
            rows=[[n.alias, n.source_index, " > ".join(n.path)] for n in self.nodes],
            omitted=self.omitted,
            completeness="Only offered published locators; omitted locations and titles are not evidence of absence",
        )


class NavigationRoute(DurableDTO):
    alias: str = Field(pattern=r"^N[1-9][0-9]{0,3}$")
    query: str = Field(min_length=1, max_length=120, pattern=r"^[\x20-\x7e]+$")

    @model_validator(mode="after")
    def not_blank(self):
        if not self.query.strip():
            raise ValueError("navigation_query_blank")
        return self


class NavigationSelection(DurableDTO):
    revision: Literal["published-node-queries-v1"] = "published-node-queries-v1"
    authority: Literal["advisory_retrieval_routes_not_intent_or_evidence"] = (
        "advisory_retrieval_routes_not_intent_or_evidence"
    )
    catalogue: NavigationCatalogue
    routes: tuple[NavigationRoute, ...] = Field(max_length=3)

    @model_validator(mode="after")
    def offered_routes(self):
        available = {n.alias for n in self.catalogue.nodes}
        if any(r.alias not in available for r in self.routes):
            raise ValueError("navigation_alias_not_offered")
        if len({(r.alias, r.query) for r in self.routes}) != len(self.routes):
            raise ValueError("navigation_route_duplicate")
        return self


class NavigationCandidate(DurableDTO):
    candidate_id: str
    document_id: str
    version_id: str
    artifact_id: str
    parent_id: str
    evidence_ids: tuple[str, ...]
    selection_reason: str
    seed_rank: int | None = Field(default=None, ge=1)


class NavigationUnitCandidate(NavigationCandidate):
    unit_revision: Literal[
        "navigation-physical-units-v1",
        "navigation-conjunct-units-v1",
        "navigation-source-list-units-v1",
        "navigation-source-expression-units-v1",
    ] = "navigation-physical-units-v1"
    anchor_child_id: str
