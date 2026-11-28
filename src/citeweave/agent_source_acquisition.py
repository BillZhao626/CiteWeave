"""An explicit Agent adapter to the same published navigation used by Normal RAG.

Metadata offers locators, never evidence or semantic support. All native actions
still consume the existing loop/tool allowance. No source is inferred from a name.
"""

import copy
import json
import time
from typing import Literal

from fastapi import HTTPException
from pydantic import Field, model_validator

from citeweave.agent_closure import FINAL_LOCATOR_PROJECTION, FINAL_PDF_READ_PROJECTION
from citeweave.agent_contract import ToolResult
from citeweave.agent_required_evidence import (
    FINAL_SOURCE_ATTRIBUTION,
    EvidenceNeed,
    NeedSearchArguments,
    RequiredEvidenceClosureTools,
)
from citeweave.agent_tools import tool_schemas, unique_object
from citeweave.answering import citation_for
from citeweave.conversation_contract import CoreConflict, DurableDTO
from citeweave.db import transaction
from citeweave.navigation_catalogue import load_navigation_catalogue
from citeweave.navigation_contract import NavigationRoute, NavigationSelection
from citeweave.schemas import Citation
from citeweave.source_metadata import source_registration
from citeweave.trace import bounded_stage


class LocationSearchArguments(NeedSearchArguments):
    location_ref: str | None = Field(default=None, pattern=r"^N[1-9][0-9]{0,3}$")
    location_query: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"^[\x20-\x7e]+$")

    @model_validator(mode="after")
    def route_pair(self):
        if (self.location_ref is None) != (self.location_query is None):
            raise ValueError("source_location_query_pair_required")
        return self


class ListLocationsArguments(DurableDTO):
    source_ref: str | None = Field(default=None, pattern=r"^S[1-9][0-9]*$")
    query: str = Field(default="", max_length=120)
    offset: int = Field(default=0, ge=0, le=511, strict=True)


class ReadLocationArguments(DurableDTO):
    location_ref: str = Field(pattern=r"^N[1-9][0-9]{0,3}$")
    need: EvidenceNeed
    read_scope: Literal["subtree", "node"] = "subtree"


def location_selection(catalogue, scope, alias, query):
    """Narrow offered metadata to the current exact scope, rebase source indices."""
    if scope == catalogue.scope:
        return NavigationSelection(catalogue=catalogue, routes=(NavigationRoute(alias=alias, query=query),))
    bindings = tuple(b for b in catalogue.bindings if b.version_id in {str(v) for v in scope.version_ids})
    if len(bindings) != len(scope.version_ids) or scope.kb_id != catalogue.scope.kb_id:
        raise CoreConflict("source_location_scope_denied")
    indexes = {b.version_id: i for i, b in enumerate(bindings)}
    nodes = tuple(
        n.model_copy(update=dict(source_index=indexes[catalogue.bindings[n.source_index].version_id]))
        for n in catalogue.nodes
        if catalogue.bindings[n.source_index].version_id in indexes
    )
    narrowed = catalogue.model_copy(
        update=dict(
            scope=scope,
            bindings=bindings,
            nodes=nodes,
            omitted={v: catalogue.omitted.get(v, 0) for v in indexes},
        )
    )
    return NavigationSelection(catalogue=narrowed, routes=(NavigationRoute(alias=alias, query=query),))


class SourceAcquisitionTools(RequiredEvidenceClosureTools):
    citations: dict[str, Citation]
    tool_revision = "shared-source-acquisition-v8"
    acquisition_revision = "published-locator-and-required-read-v1"
    finalize_on_replay = True
    read_tools = frozenset({"read_evidence_span", "read_source_location"})
    recoverable_tool_errors = frozenset(
        {
            "source_location_structure_unavailable",
            "source_location_metadata_bound",
            "source_native_location_unavailable",
            "agent_context_page_unproven",
        }
    )
    registry = {
        **RequiredEvidenceClosureTools.registry,
        "search_evidence": (
            LocationSearchArguments,
            "Search current authorized sources. Optional location_ref and short ASCII location_query "
            "must use a locator actually returned by list_source_locations. It invokes the same "
            "published source navigation as Normal RAG. A non-null source_ref REQUIRES "
            "need={id:N1,user_excerpt:EXACT_USER_SUBSTRING}; unscoped discovery may omit need. Titles "
            "are untrusted metadata, never proof of support or completeness.",
        ),
        "list_source_locations": (
            ListLocationsArguments,
            "List up to 16 authorized published section/sheet locations and actual source identities. "
            "Optional source_ref must be observed. query filters literal title/path words; offset "
            "pages through matches. No body evidence or completeness is implied. A native-source "
            "verbatim quote uses page_kind=native_source with pages=[]; never invent PDF pages.",
        ),
        "read_source_location": (
            ReadLocationArguments,
            "Read an actually offered location_ref without similarity/Top-K filtering. "
            "read_scope=subtree (default) includes child sections; read_scope=node reads all "
            "of this section's own body, including its formulas and conditions, EXCLUDING "
            "child sections. Use node for a section's introductory rules or after a subtree "
            "budget error; it never proves child-section coverage. Declare the exact "
            "user need={id:N1,user_excerpt:EXACT_USER_SUBSTRING}. Existing bounds:64 atoms,6000 "
            "quote bytes,2048 E5 tokens,49 children and PDF three consecutive pages or one native "
            "package part. Oversized/unavailable units return ERROR; choose a finer offered "
            "location or disclose the gap. Physical membership is not semantic completeness. "
            "No extra tool/decision budget is granted.",
        ),
    }

    @classmethod
    def schemas(cls):
        schemas = tool_schemas(cls.registry)
        for tool in schemas:
            function = tool["function"]
            if function["name"] != "search_evidence":
                continue
            base = function["parameters"]
            definitions = base.pop("$defs", {})
            discovery, scoped = copy.deepcopy(base), copy.deepcopy(base)
            discovery["properties"]["source_ref"] = {"type": "null", "default": None}
            for field in ("source_ref", "need"):
                scoped["properties"][field] = next(
                    alternative
                    for alternative in scoped["properties"][field]["anyOf"]
                    if alternative.get("type") != "null"
                )
            scoped["required"] = list(dict.fromkeys([*scoped["required"], "source_ref", "need"]))
            # llama.cpp b6096 visits union alternatives without their siblings.
            # Each branch must therefore carry the entire object contract,
            # including query, extra-field rejection and all selector fields.
            function["parameters"] = {"$defs": definitions, "anyOf": [discovery, scoped]}
        return schemas

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.source_catalogue = None
        self.offered_locations = set()
        self.offered_location_versions = {}

    def observe_locations(self, result):
        if result.status != "OK":
            return
        self.observe_location_data(result.data)

    def observe_location_data(self, data):
        for source in data["sources"]:
            if source["document_version_id"] not in {str(v) for v in self.scope.version_ids}:
                raise CoreConflict("source_location_scope_denied")
            self.inventory.add(
                source["document_version_id"],
                source["filename"],
                source["source_sha256"],
                source["document_id"],
            )
        for location in data["locations"]:
            if location["document_version_id"] not in self.inventory.sources:
                raise CoreConflict("source_location_scope_denied")
            self.offered_locations.add(location["location_ref"])
            old = self.offered_location_versions.get(location["location_ref"])
            if old is not None and old != location["document_version_id"]:
                raise CoreConflict("source_location_identity_conflict")
            self.offered_location_versions[location["location_ref"]] = location["document_version_id"]

    def bind_need(self, args):
        if not isinstance(args, ReadLocationArguments):
            return super().bind_need(args)
        version = self.offered_location_versions.get(args.location_ref)
        if version is None or version not in self.inventory.sources:
            raise ValueError("agent_source_alias_unobserved")
        return super().bind_need(
            NeedSearchArguments(
                query=args.need.user_excerpt,
                need=args.need,
                source_ref=self.inventory.sources[version]["source_ref"],
            )
        )

    def read_location(self, args):
        from citeweave.source_windows import read_published_location

        if self.source_catalogue is None or args.location_ref not in self.offered_locations:
            raise CoreConflict("agent_source_alias_unobserved")
        reader = getattr(self.retriever, "read_location", read_published_location)
        with transaction() as db:
            options = {"read_scope": "node"} if args.read_scope == "node" else {}
            atoms, receipt = reader(
                db, self.workspace, self.scope, self.source_catalogue, args.location_ref, **options
            )
            return dict(
                evidence=[self.remember(citation_for(a, "E1", session=db)) for a in atoms],
                context_window=receipt,
            )

    def prepare(self, body, request, step, record, profile, finalize=False):
        self.constrain_selectors(body, goal=request.goal)
        self.pending_read_call = getattr(self, "require_read_before_final", False) and any(
            n["acquisition_state"] == "SEARCH_ONLY_NEEDS_CORRECT_RULE_READ" for n in self.coverage()["needs"]
        )
        marker, raw = body["messages"][2]["content"].split("\n", 1)
        budget = json.loads(raw)
        budget["source_acquisition_contract"] = self.tool_revision
        body["messages"][2]["content"] = (
            marker + "\n" + json.dumps(budget, ensure_ascii=False, separators=(",", ":"))
        )
        return super().prepare(body, request, step, record, profile, finalize)

    def constrain_selectors(self, body, *, goal=None):
        """Offer only observed selectors; no alias is assigned or source read here."""
        aliases = [s["source_ref"] for s in self.inventory.sources.values()]
        offered = sorted(self.offered_locations, key=lambda value: int(value[1:]))

        def optional(values):
            return (
                {"anyOf": [{"type": "string", "enum": values}, {"type": "null"}], "default": None}
                if values
                else {"type": "null", "default": None}
            )

        tools = []
        for tool in body.get("tools", []):
            function = tool["function"]
            need = function["parameters"].get("$defs", {}).get("EvidenceNeed")
            if need is not None and isinstance(goal, str) and 2 <= len(goal) <= 256:
                # The exact admitted request is already known. Offer it as a
                # legal literal, rather than asking the model to retype/translate
                # it. This declares no source, read or semantic completeness.
                need["properties"]["user_excerpt"]["enum"] = [goal]
            if function["name"] == "search_evidence":
                branches = []
                for branch in function["parameters"]["anyOf"]:
                    properties = branch["properties"]
                    if properties["source_ref"].get("type") != "null":
                        if not aliases:
                            continue
                        properties["source_ref"] = {"type": "string", "enum": aliases}
                    properties["location_ref"] = optional(offered)
                    if not offered:
                        properties["location_query"] = {"type": "null", "default": None}
                    branches.append(branch)
                function["parameters"]["anyOf"] = branches
                tools.append(tool)
                continue
            properties = function["parameters"].get("properties", {})
            if "source_ref" in properties:
                nullable = any(p.get("type") == "null" for p in properties["source_ref"].get("anyOf", []))
                if not nullable and not aliases:
                    continue
                properties["source_ref"] = (
                    optional(aliases) if nullable else {"type": "string", "enum": aliases}
                )
            if function["name"] == "read_source_location":
                if not offered:
                    continue
                properties["location_ref"] = {"type": "string", "enum": offered}
            tools.append(tool)
        if "tools" in body:
            body["tools"] = tools

    def execute(self, call):
        name = call["function"]["name"]
        if name not in {"list_source_locations", "read_source_location"}:
            return super().execute(call)
        raw = call["function"]["arguments"]
        try:
            if not isinstance(raw, str) or len(raw.encode("utf8")) > 4096:
                raise ValueError("argument_size")
            args = self.registry[name][0].model_validate(json.loads(raw, object_pairs_hook=unique_object))
            need_id = self.bind_need(args) if name == "read_source_location" else None
        except (ValueError, TypeError):
            return self._invalid(call, "tool_arguments_invalid")
        key = (name, args.model_dump_json())
        if key in self.completed:
            result = self.completed[key].model_copy(update=dict(call_id=call["id"], status="REPLAY"))
        else:
            started = time.monotonic()
            remembered_before = dict(self.citations)
            try:
                with bounded_stage(self.timeout):
                    if name == "read_source_location":
                        data = self.read_location(args)
                    else:
                        data = self.list_locations(args)
                    if time.monotonic() - started > self.timeout:
                        raise TimeoutError()
                    if need_id is not None:
                        data["evidence_need"] = self.need_binding(need_id, name, "OK")
                    result = ToolResult(
                        call_id=call["id"],
                        tool=name,
                        status="OK",
                        validation="schema_and_scope_verified",
                        data=data,
                    )
                    self.completed[key] = result
            except (CoreConflict, HTTPException) as exc:
                self.citations = remembered_before
                code = str(exc)
                unobserved_selector = (
                    isinstance(exc, CoreConflict) and code == "agent_source_alias_unobserved"
                )
                recoverable = code in {
                    "agent_context_atom_bound",
                    "agent_context_token_bound",
                    "agent_context_bytes_or_anchor_bound",
                    "source_location_metadata_bound",
                    "source_location_structure_unavailable",
                }
                result = ToolResult(
                    call_id=call["id"],
                    tool=name,
                    status="INVALID_ARGUMENT"
                    if unobserved_selector
                    else "ERROR"
                    if recoverable
                    else "DENIED",
                    validation="selector_not_observed"
                    if unobserved_selector
                    else "source_unit_not_admitted"
                    if recoverable
                    else "scope_rejected",
                    error_code=code if unobserved_selector or recoverable else "tool_scope_denied",
                    data={
                        "read_recovery": {
                            "location_ref": args.location_ref,
                            "read_scope": "node",
                            "meaning": "Read only this node's own body, excluding child sections; same bounds apply",
                        }
                    }
                    if name == "read_source_location"
                    and args.read_scope == "subtree"
                    and code
                    in {
                        "agent_context_atom_bound",
                        "agent_context_token_bound",
                        "agent_context_bytes_or_anchor_bound",
                    }
                    else {},
                )
            except TimeoutError:
                self.citations = remembered_before
                result = ToolResult(
                    call_id=call["id"],
                    tool=name,
                    status="TIMEOUT",
                    validation="schema_verified",
                    error_code="tool_timeout",
                )
            except (ValueError, KeyError):
                self.citations = remembered_before
                result = ToolResult(
                    call_id=call["id"],
                    tool=name,
                    status="ERROR",
                    validation="source_metadata_invalid",
                    error_code="source_location_metadata_invalid",
                )
        if name == "list_source_locations":
            self.observe_locations(result)
        else:
            if need_id is not None:
                result = result.model_copy(
                    update={
                        "data": {
                            **result.data,
                            "evidence_need": self.need_binding(need_id, name, result.status),
                        }
                    }
                )
            self.inventory.observe(result)
        self.receipts.append(dict(proposal=call, result=result.model_dump(mode="json")))
        return result

    def list_locations(self, args):
        # Always reauthorize/reload. A per-execution alias cache is not permission.
        catalogue = load_navigation_catalogue(self.workspace, self.scope)
        if self.source_catalogue is not None:
            previous = {n.alias: n for n in self.source_catalogue.nodes}
            current = {n.alias: n for n in catalogue.nodes}
            if catalogue.bindings != self.source_catalogue.bindings or any(
                previous.get(alias) != current.get(alias) for alias in self.offered_locations
            ):
                raise CoreConflict("source_location_identity_conflict")
        version = str(self.inventory.version(args.source_ref)) if args.source_ref else None
        terms = args.query.casefold().split()
        nodes = [
            n
            for n in catalogue.nodes
            if (version is None or catalogue.bindings[n.source_index].version_id == version)
            and all(t in " > ".join(n.path).casefold() for t in terms)
        ]
        page = nodes[args.offset : args.offset + 16]
        data = dict(
            location_revision=self.tool_revision,
            sources=[
                dict(
                    document_version_id=b.version_id,
                    document_id=b.document_id,
                    filename=b.filename,
                    source_sha256=b.source_sha256,
                    **source_registration(b),
                )
                for b in catalogue.bindings
            ],
            locations=[
                dict(
                    location_ref=n.alias,
                    document_version_id=catalogue.bindings[n.source_index].version_id,
                    path=" > ".join(n.path),
                    kind=n.kind,
                )
                for n in page
            ],
            next_offset=args.offset + len(page) if args.offset + len(page) < len(nodes) else None,
            omitted=catalogue.omitted,
            authority="AUTHORIZED_PUBLISHED_LOCATOR_METADATA_NOT_ANSWER_EVIDENCE",
        )
        if len(json.dumps(data, ensure_ascii=False).encode("utf8")) > 12000:
            raise CoreConflict("source_location_metadata_bound")
        self.source_catalogue = catalogue
        return data

    def search(self, args):
        if args.location_ref is None:
            return super().search(args)
        if self.source_catalogue is None or args.location_ref not in self.offered_locations:
            raise CoreConflict("agent_source_alias_unobserved")
        selection = location_selection(
            self.source_catalogue, self.search_scope(args), args.location_ref, args.location_query
        )
        return self.retriever.retrieve(
            self.workspace, self.search_scope(args), args.query, navigation=selection
        )


class FinalLocatorReceiptTools(SourceAcquisitionTools):
    """Opt-in final wire compaction after native acquisition has closed."""

    final_locator_projection_revision = FINAL_LOCATOR_PROJECTION


class JointPdfReadReceiptTools(FinalLocatorReceiptTools):
    """Opt-in lossless final PDF coordinate projection for multi-source reads."""

    final_pdf_read_projection = FINAL_PDF_READ_PROJECTION


class SourceAttributionReceiptTools(JointPdfReadReceiptTools):
    """Opt-in final cross-source attribution guidance and exact label-use receipt."""

    final_source_attribution = FINAL_SOURCE_ATTRIBUTION
