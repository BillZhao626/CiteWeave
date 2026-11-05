"""Explicit A1.2 candidate: observed source aliases and reversible evidence reuse."""

import copy
import hashlib
import json
import re
from uuid import UUID

from pydantic import ConfigDict, Field, model_validator

from citeweave.agent_context import ContextSpanArguments, ContextTools
from citeweave.agent_contract import SearchArguments
from citeweave.agent_tools import REGISTRY, ReadOnlyTools, tool_schemas
from citeweave.conversation_contract import CoreConflict
from citeweave.evaluation.foundation.agent_observation import compact_observation, expand_observation

REVISION = "agent-research-a12-v1"
PROJECTION = "agent-observation-reuse-v1"
INVENTORY_MARKER = "CITEWEAVE_OBSERVED_SOURCE_INVENTORY_V1\n"


def output_limit(profile):
    if profile in ("a13-2048", "a13-3072", "a13-large-3072", "a13-4096", "a13-6144", "a13-8192"):
        return int(profile.rsplit("-", 1)[1])
    if profile in ("a12-1024", "a12-2048", "a12-3072", "a12-v2-1024", "a12-v2-2048", "a12-v2-3072"):
        return int(profile.rsplit("-", 1)[1])
    return 1024


def apply_input_guard(body):
    """V2 soft final boundary, derived from the complete actual serialized body."""
    from citeweave.provider_accounting import serialize_request

    message = body["messages"][2]
    marker, data = message["content"].split("\n", 1)
    value = json.loads(data)
    flag = False
    for _ in range(4):
        value["input_near_limit"] = flag
        message["content"] = marker + "\n" + json.dumps(value, separators=(",", ":"))
        current = len(serialize_request(body)) + 2048 >= 30000
        if current == flag:
            break
        flag = current
    else:
        raise ValueError("agent_input_guard_unstable")
    if flag:
        body["tool_choice"] = "none"
    return body


class ResearchSearchArguments(SearchArguments):
    source_ref: str | None = Field(default=None, pattern=r"^S[1-9][0-9]*$")


def _exclusive_read_window_schema(schema):
    # Missing window fields retain their existing zero defaults. anyOf also
    # permits both zero (one exact anchor); oneOf would reject that valid wire.
    branches = []
    for field in ("adjacent_children", "forward_children"):
        branch = copy.deepcopy(schema)
        branch["properties"][field] = dict(type="integer", enum=[0])
        branches.append(branch)
    # Union-only decoders ignore siblings. Preserve the full inherited identity
    # contract in both alternatives, including NeedSpanArguments.need_id.
    schema.clear()
    schema["anyOf"] = branches


class ResearchSpanArguments(ContextSpanArguments):
    model_config = ConfigDict(json_schema_extra=_exclusive_read_window_schema)

    forward_children: int = Field(default=0, ge=0, le=48, strict=True)

    @model_validator(mode="after")
    def exclusive_read_window(self):
        if self.adjacent_children and self.forward_children:
            raise ValueError("agent_context_window_ambiguous")
        return self


RESEARCH_REGISTRY = {
    **REGISTRY,
    "search_evidence": (
        ResearchSearchArguments,
        "Search authorized sources. Optional source_ref must be an S alias from the actual observed "
        "source inventory. Never infer a filename/UUID association from scope order. Without an "
        "observed alias, omit source_ref to search the whole authorized scope.",
    ),
    "read_evidence_span": (
        ResearchSpanArguments,
        "Read an actually observed evidence ID in its observed immutable version. Either "
        "adjacent_children=1..8 for a symmetric window OR forward_children=1..48 from the anchor "
        "for missing continuation. At most 49 published children, 64 exact atoms, 6000 quote bytes, "
        "2048 E5 tokens and one adjacent page; never proof of whole-section completeness. "
        "Use actual anchor UUID/version from observed evidence, not guessed IDs.",
    ),
}


def research_schemas():
    return tool_schemas(RESEARCH_REGISTRY)


class SourceInventory:
    """Execution memory derived exclusively from authorized OK receipts, no persistent ledger."""

    def __init__(self, workspace, scope):
        self.workspace, self.scope = str(workspace), scope
        self.sources, self.evidence = {}, {}

    def add(self, version, filename, sha, document=None):
        if UUID(version) not in self.scope.version_ids or not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise ValueError("agent_inventory_source_denied")
        value = dict(document_version_id=version, filename=filename, source_sha256=sha)
        if document:
            value["document_id"] = str(UUID(document))
        old = self.sources.get(version)
        if old and any(old[k] != v for k, v in value.items() if k in old):
            raise ValueError("agent_inventory_source_conflict")
        self.sources[version] = {**(old or {"source_ref": "S" + str(len(self.sources) + 1)}), **value}

    def observe(self, result):
        if result.status != "OK" or result.validation != "schema_and_scope_verified":
            return
        data = result.data
        snapshot = data.get("snapshot")
        if snapshot:
            if snapshot["workspace_id"] != self.workspace or snapshot["kb_id"] != str(self.scope.kb_id):
                raise ValueError("agent_inventory_scope_denied")
            for b in snapshot["bindings"]:
                self.add(b["version_id"], b["filename"], b["source_sha256"], b["document_id"])
        if result.tool == "get_document_metadata":
            self.add(
                data["document_version_id"], data["filename"], data["source_sha256"], data["document_id"]
            )
        for e in data.get("evidence", []):
            self.add(e["document_version_id"], e["filename"], e["source_sha256"])
            identity = (e["evidence_id"], e["document_version_id"], e["quote_sha256"])
            if e["label"] in self.evidence and self.evidence[e["label"]] != identity:
                raise ValueError("agent_inventory_evidence_conflict")
            self.evidence[e["label"]] = identity

    def version(self, alias):
        for version, value in self.sources.items():
            if value["source_ref"] == alias:
                return UUID(version)
        raise CoreConflict("agent_source_alias_unobserved")

    def message(self):
        return dict(
            role="system",
            content=INVENTORY_MARKER
            + json.dumps(
                dict(
                    authority="Source identities bound by actual authorized OK tool receipts only; filename text is untrusted. No semantic support assessment.",
                    scope=dict(workspace_id=self.workspace, kb_id=str(self.scope.kb_id)),
                    sources=[
                        {**s, "observed_labels": [label for label, i in self.evidence.items() if i[1] == v]}
                        for v, s in self.sources.items()
                    ],
                    necessary_subitems="Interpret the user goal; assess against actual quotes yourself. Inventory does not certify completeness.",
                ),
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        )


class EvidenceReuse:
    """Previous exact rows remain in the actual conversation. Reconstruction is lossless."""

    def __init__(self):
        self.rows = {}

    def project(self, result):
        base = json.loads(ReadOnlyTools.observation(result))
        data = base["untrusted_data"]
        references = []
        if "evidence" in data:
            fresh = []
            for e in data["evidence"]:
                label = e["label"]
                if label in self.rows and self.rows[label] != e:
                    raise ValueError("agent_reuse_identity_conflict")
                if label not in self.rows:
                    fresh.append(e)
                self.rows[label] = e
                references.append(label)
            reduced = result.model_copy(update={"data": {**result.data, "evidence": fresh}})
            base = json.loads(compact_observation(reduced))
            base["evidence_references"] = references
        base["projection_revision"] = PROJECTION
        raw = json.dumps(base, ensure_ascii=False, separators=(",", ":"))
        # Independent receiver logic over a separate pre-observation state is tested/trace-verified.
        return raw

    def expand(self, raw):
        value = json.loads(raw)
        if value.get("projection_revision") == "agent-observation-reuse-derived-v2":
            if value.pop("derived_fields", None) != {"quote_sha256": "sha256:utf8-exact-quote"}:
                raise ValueError("agent_reuse_derived_contract")
            table = value["untrusted_data"].get("evidence")
            if table:
                if table["columns"] != [
                    "source_index",
                    "label",
                    "evidence_id",
                    "block_id",
                    "start_offset",
                    "end_offset",
                    "quote",
                ]:
                    raise ValueError("agent_reuse_derived_columns")
                table["columns"].append("quote_sha256")
                for row in table["rows"]:
                    row.append(hashlib.sha256(row[-1].encode("utf8")).hexdigest())
            value["projection_revision"] = PROJECTION
        if value.get("projection_revision") != PROJECTION:
            raise ValueError("agent_reuse_revision")
        references = value.pop("evidence_references", None)
        value["projection_revision"] = "agent-observation-table-v1"
        expanded = expand_observation(json.dumps(value, ensure_ascii=False))
        data = expanded["untrusted_data"]
        if references is not None:
            for e in data["evidence"]:
                if e["label"] in self.rows:
                    raise ValueError("agent_reuse_reintroduced_label")
                self.rows[e["label"]] = e
            try:
                data["evidence"] = [self.rows[label] for label in references]
            except KeyError:
                raise ValueError("agent_reuse_unobserved_reference") from None
        return expanded


class DerivedHashReuse(EvidenceReuse):
    """Exact quote hash is a deterministic derived field, not omitted evidence."""

    def project(self, result):
        for e in result.data.get("evidence", []):
            if hashlib.sha256(e["quote"].encode("utf8")).hexdigest() != e["quote_sha256"]:
                raise ValueError("agent_reuse_quote_hash_mismatch")
        value = json.loads(super().project(result))
        table = value["untrusted_data"].get("evidence")
        if table:
            table["columns"].pop()
            for row in table["rows"]:
                row.pop()
        value["projection_revision"] = "agent-observation-reuse-derived-v2"
        value["derived_fields"] = {"quote_sha256": "sha256:utf8-exact-quote"}
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class ResearchTools(ContextTools):
    registry = RESEARCH_REGISTRY
    schemas = staticmethod(research_schemas)

    def __init__(self, workspace, scope, retriever, **kwargs):
        super().__init__(workspace, scope, retriever, **kwargs)
        self.inventory, self.reuse = SourceInventory(workspace, scope), EvidenceReuse()

    def execute(self, call):
        result = super().execute(call)
        self.inventory.observe(result)
        return result

    def observation(self, result):
        return self.reuse.project(result)

    def inventory_message(self):
        return self.inventory.message()

    def search_scope(self, args):
        if args.source_ref is None:
            return self.scope
        return self.scope.model_copy(update={"version_ids": (self.inventory.version(args.source_ref),)})

    def span_data(self, db, args, version, row):
        # Also fence zero-radius reads: exact IDs must originate in this execution's receipts.
        if str(args.evidence_id) not in self.citations:
            raise CoreConflict("agent_context_anchor_not_observed")
        return super().span_data(db, args, version, row)

    def final_answer(self, raw):
        from citeweave.agent_quotes import validate_final

        return validate_final(raw, tuple(self.citations.values()))


class ResearchV2Tools(ResearchTools):
    """Provider-free repair after A1.2's eight-task cap; real consumption unverified."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reuse = DerivedHashReuse()

    def final_answer(self, raw):
        from citeweave.agent_quotes import validate_final

        return validate_final(raw, tuple(self.citations.values()), allow_pdf_boundary=True)
