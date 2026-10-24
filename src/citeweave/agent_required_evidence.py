"""Opt-in source-bound acquisition needs and whole-read retention.

The model explains which literal part of the user request it is researching;
the application binds that need to an observed source and actual tool receipts.
Neither a model declaration nor presence of any same-source text proves support.
No extra searches, reads, counters or semantic Judge are hidden here.
"""

import copy
import json

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from citeweave.agent_closure import GuidedBoundedClosureTools
from citeweave.agent_contract import ToolResult
from citeweave.agent_research import RESEARCH_REGISTRY, ResearchSearchArguments, ResearchSpanArguments
from citeweave.agent_tools import tool_schemas, unique_object
from citeweave.provider_accounting import serialize_request

REVISION = "source-bound-required-evidence-v2"


class EvidenceNeed(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^N[1-9][0-9]?$", max_length=3)
    user_excerpt: str = Field(min_length=2, max_length=256)


class NeedSearchArguments(ResearchSearchArguments):
    need: EvidenceNeed | None = None


class NeedSpanArguments(ResearchSpanArguments):
    need_id: str = Field(pattern=r"^N[1-9][0-9]?$", max_length=3)


REGISTRY = {
    **RESEARCH_REGISTRY,
    "search_evidence": (
        NeedSearchArguments,
        "Search authorized evidence. For a specific requested source, use an observed source_ref "
        "and need={id:N1,user_excerpt:EXACT_USER_SUBSTRING}. State a focused rule question in query, "
        "including the action, actor and conditions of that need. A broad unscoped search may "
        "declare a literal user need and discover source identities, leaving that need unbound; "
        "it does not complete a requested source need. Do not infer "
        "source_ref from scope order or certify support from a related header/topic match.",
    ),
    "read_evidence_span": (
        NeedSpanArguments,
        "Read an actually observed anchor for an already declared need_id, in that need's immutable "
        "source version. Request adjacent_children or forward_children large enough to include "
        "the rule's predicate, conditions, exceptions and continuation. Existing limits remain: "
        "64 whole atoms,6000 quote bytes,2048 E5 tokens,one adjacent page. A read is physical "
        "context, never semantic completeness. If limited or incomplete, continue from a real "
        "observed anchor if counters permit; otherwise report the precise gap.",
    ),
}


class RequiredEvidenceClosureTools(GuidedBoundedClosureTools):
    """Separate candidate. Existing tools and four-decision/six-call budgets only."""

    registry = REGISTRY
    tool_revision = REVISION
    # Actual A3 retained a whole need-read but discarded already observed
    # predicate/mapping lines despite spare final wire capacity. Reuse the
    # existing fitter: every baseline row is mandatory and unchanged; only an
    # exact observed superset inside the original headroom may replace it.
    observed_superset_fit = True
    schemas = staticmethod(lambda: tool_schemas(REGISTRY))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.evidence_needs = {}

    def _invalid(self, call, reason):
        result = ToolResult(
            call_id=call["id"],
            tool=call["function"]["name"],
            status="INVALID_ARGUMENT",
            validation="requirement_binding_rejected",
            error_code=reason,
        )
        self.receipts.append(dict(proposal=copy.deepcopy(call), result=result.model_dump(mode="json")))
        return result

    def execute(self, call):
        name = call["function"]["name"]
        # Native schemas perform the same strict JSON, argument-size and source
        # authorization checks as the base tools. Validate need identity first,
        # so even a useful search cannot silently rebind a previous requirement.
        if name not in {"search_evidence", "read_evidence_span"}:
            return super().execute(call)
        try:
            raw = call["function"]["arguments"]
            if not isinstance(raw, str) or len(raw.encode("utf8")) > 4096:
                raise ValueError("argument_size")
            value = json.loads(raw, object_pairs_hook=unique_object)
            args = self.registry[name][0].model_validate(value)
        except (ValueError, TypeError, ValidationError):
            return self._invalid(call, "tool_arguments_invalid")
        need_id = None
        if isinstance(args, NeedSearchArguments):
            if args.source_ref is not None and args.need is None:
                return self._invalid(call, "agent_scoped_search_need_required")
            if args.need is not None:
                if args.need.user_excerpt not in self.goal:
                    return self._invalid(call, "agent_need_user_or_source_unbound")
                version = None
                if args.source_ref is not None:
                    try:
                        version = str(self.inventory.version(args.source_ref))
                    except ValueError:
                        return self._invalid(call, "agent_need_source_unobserved")
                proposed = dict(
                    id=args.need.id,
                    user_excerpt=args.need.user_excerpt,
                    document_version_id=version,
                    source_ref=args.source_ref,
                )
                previous = self.evidence_needs.get(args.need.id)
                if previous is not None:
                    if previous["user_excerpt"] != proposed["user_excerpt"]:
                        return self._invalid(call, "agent_need_identity_conflict")
                    if previous["document_version_id"] is not None and previous != proposed:
                        return self._invalid(call, "agent_need_identity_conflict")
                if previous is None and len(self.evidence_needs) >= 6:
                    return self._invalid(call, "agent_need_count_limit")
                self.evidence_needs[args.need.id] = proposed
                need_id = args.need.id
        else:
            need_id = args.need_id
            need = self.evidence_needs.get(need_id)
            observed = self.citations.get(str(args.evidence_id))
            # Discovery does not create a source identity. A subsequent explicit
            # read may bind it once, using this execution's real observed anchor
            # and immutable inventory; the usual DB/scope checks still execute.
            if need is not None and need["document_version_id"] is None and observed is not None:
                version = str(args.document_version_id)
                if version != str(observed.document_version_id) or version not in self.inventory.sources:
                    return self._invalid(call, "agent_need_read_source_or_anchor_unbound")
                need = {
                    **need,
                    "document_version_id": version,
                    "source_ref": self.inventory.sources[version]["source_ref"],
                }
                self.evidence_needs[need_id] = need
            if (
                need is None
                or observed is None
                or str(args.document_version_id) != need["document_version_id"]
                or str(observed.document_version_id) != need["document_version_id"]
            ):
                return self._invalid(call, "agent_need_read_source_or_anchor_unbound")
        result = super().execute(call)
        if need_id is not None:
            binding = dict(
                **self.evidence_needs[need_id],
                role=(
                    "DISCOVERY_SOURCE_UNBOUND_NOT_SUPPORT"
                    if self.evidence_needs[need_id]["document_version_id"] is None
                    else "SEARCH_ONLY_NOT_SUPPORT"
                    if name == "search_evidence"
                    else "ACTUAL_READ_NOT_SEMANTIC_PROOF"
                    if result.status == "OK"
                    else "READ_FAILED_NOT_EVIDENCE"
                ),
                semantic_support="NOT_ASSESSED",
            )
            result = result.model_copy(update={"data": {**result.data, "evidence_need": binding}})
            self.receipts[-1]["result"] = result.model_dump(mode="json")
        return result

    def required_read_groups(self):
        groups: dict[str, list[str]] = {}
        for receipt in self.receipts:
            result = receipt["result"]
            need = result["data"].get("evidence_need")
            if result["status"] != "OK" or result["tool"] != "read_evidence_span" or not need:
                continue
            labels = groups.setdefault(need["id"], [])
            for row in result["data"].get("evidence", []):
                if row["document_version_id"] != need["document_version_id"]:
                    raise ValueError("agent_need_receipt_source_conflict")
                if row["label"] not in labels:
                    labels.append(row["label"])
        # Fair source ordering is by actual declaration, not filenames, Gold or
        # a model assertion that some source is more important than another.
        by_source: dict[str, list[tuple[str, ...]]] = {}
        for need_id, labels in groups.items():
            by_source.setdefault(self.evidence_needs[need_id]["document_version_id"], []).append(
                tuple(labels)
            )
        result = []
        while any(by_source.values()):
            for queue in by_source.values():
                if queue:
                    result.append(queue.pop(0))
        return tuple(result)

    def coverage(self, selected=None):
        selected = set(self.visible_labels if selected is None else selected)
        items = []
        for need in self.evidence_needs.values():
            reads = [
                r["result"]
                for r in self.receipts
                if r["result"]["tool"] == "read_evidence_span"
                and r["result"]["status"] == "OK"
                and r["result"]["data"].get("evidence_need", {}).get("id") == need["id"]
            ]
            labels = tuple(dict.fromkeys(e["label"] for r in reads for e in r["data"].get("evidence", [])))
            limited = any(
                r["data"].get("context_window", {}).get(k, False)
                for r in reads
                for k in ("window_limited", "page_filtered")
            )
            state = (
                "DISCOVERY_SOURCE_UNBOUND"
                if need["document_version_id"] is None
                else "SEARCH_ONLY_NEEDS_CORRECT_RULE_READ"
                if not labels
                else "READ_NOT_FULLY_RETAINED"
                if not set(labels) <= selected
                else "READ_BOUNDARY_INCOMPLETE"
                if limited
                else "READ_RETAINED_NOT_SEMANTICALLY_VERIFIED"
            )
            items.append(
                dict(
                    **need,
                    acquisition_state=state,
                    actual_read_labels=list(labels),
                    semantic_support="NOT_ASSESSED",
                )
            )
        assigned = {
            n["document_version_id"]
            for n in self.evidence_needs.values()
            if n["document_version_id"] is not None
        }
        return dict(
            revision=REVISION,
            needs=items,
            scope_versions_without_bound_user_need=[
                str(v) for v in self.scope.version_ids if str(v) not in assigned
            ],
            boundary="Unassigned scope sources are not automatically required. Check the actual multi-source user request. Any related same-source rows do not complete a need; retained reads still need claim/source semantic evaluation.",
        )

    def prepare(self, body, request, step, record, profile, finalize=False):
        self.goal = request.goal
        marker, raw = body["messages"][2]["content"].split("\n", 1)
        budget = json.loads(raw)
        budget["required_evidence_contract"] = dict(
            **self.coverage(),
            instruction="Identify each requested source's distinct rule need. Bind its exact user excerpt through scoped search, then read the correct observed rule and all necessary conditions. Source presence or a model 'done' assertion is not support. Final answer must separately disclose missing source/rule/retention needs; do not silently replace them with related text.",
        )
        body["messages"][2]["content"] = (
            marker + "\n" + json.dumps(budget, ensure_ascii=False, separators=(",", ":"))
        )
        # Final writing cannot make native calls. These inactive schemas are not
        # evidence; removing them frees wire budget without evicting any quote.
        if finalize or step == 3 or body.get("tool_choice") == "none":
            body.pop("tools", None)
            body["tool_choice"] = "none"
        events: list[dict] = []
        # The model must see the coverage of its *final* selected context, not a
        # stale previous decision's visibility. Refit under the same bound if
        # that truthful coverage metadata itself changes full-wire size.
        for _ in range(3):
            events = []
            body = super().prepare(body, request, step, events.append, profile, finalize)
            marker, raw = body["messages"][2]["content"].split("\n", 1)
            current = json.loads(raw)
            current["required_evidence_contract"].update(self.coverage())
            body["messages"][2]["content"] = (
                marker + "\n" + json.dumps(current, ensure_ascii=False, separators=(",", ":"))
            )
            actual_bytes = len(serialize_request(body)) + 2048
            if actual_bytes <= events[-1]["hard_limit"] - events[-1]["required_headroom"]:
                events[-1]["actual_conservative_bytes"] = actual_bytes
                break
        else:
            raise ValueError("agent_required_coverage_budget")
        for event in events:
            if event.get("kind") == "evidence_working_set":
                event["required_evidence_coverage"] = self.coverage(event["visible_labels"])
            record(event)
        return body

    def final_answer(self, raw):
        answer, proof = super().final_answer(raw)
        return answer, {**proof, "required_evidence_coverage": self.coverage()}
