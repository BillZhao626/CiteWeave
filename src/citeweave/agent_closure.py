"""Opt-in final protocol and receipt-derived working set; no production activation."""

import copy
import hashlib
import json
import re

from pydantic import BaseModel, ConfigDict, Field

from citeweave.agent_acquisition import ContinuationOpportunity
from citeweave.agent_contract import ToolResult
from citeweave.agent_quotes import ExactQuote, NativeQuote, validate_final
from citeweave.agent_research import ResearchV2Tools
from citeweave.agent_tools import unique_object
from citeweave.answering import REFUSAL, validate_citations
from citeweave.evaluation.foundation.agent_observation import COLUMNS, compact_observation, expand_observation
from citeweave.provider_accounting import serialize_request
from citeweave.settings import ROOT

MARKER = "CITEWEAVE_RECEIPT_WORKING_SET_V1\n"
PDF_BLOCK = re.compile(r"page-(0|[1-9][0-9]*)-line-(0|[1-9][0-9]*)(?:-part-(0|[1-9][0-9]*))?\Z")
PDF_COLUMNS = ("source_index", "label", "pdf_block_page_index_line_part", *COLUMNS[4:-1])
FINAL_LOCATOR_PROJECTION = "closed-locator-receipts-v1"
FINAL_PDF_READ_PROJECTION = "closed-multi-source-pdf-reads-v1"


def _omitted_label_ranges(omitted):
    """Exact numeric runs of application-assigned labels; no evidence selection."""
    numbers = []
    for row in omitted:
        if not re.fullmatch(r"E[1-9][0-9]*", row["label"]):
            raise ValueError("closure_omission_identity")
        numbers.append(int(row["label"][1:]))
    if len(set(numbers)) != len(numbers):
        raise ValueError("closure_omission_identity")
    ranges = []
    for number in sorted(numbers):
        if ranges and ranges[-1][1] + 1 == number:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ranges


def affirmative_quote_claim(text, pattern=r"逐字|verbatim|精确引文|原文引句"):
    return any(
        not re.search(r"(?:不|非|未|not)[^，。；\n]{0,12}$", text[max(0, m.start() - 15) : m.start()], re.I)
        for m in re.finditer(pattern, text, re.I)
    )


def compact_working_set(value, *, recovery=False, closed_locators=False, compact_pdf_reads=False):
    """Reversible table and repeated audit-reference encoding; exact quotes unchanged."""
    data = json.loads(
        compact_observation(
            ToolResult(
                call_id="projection",
                tool="search_evidence",
                status="OK",
                validation="projection_only",
                data={"evidence": value["evidence"]},
            )
        )
    )["untrusted_data"]
    refs = {r["call_id"]: "R" + str(i + 1) for i, r in enumerate(value["receipts"])}
    result = {
        **value,
        "wire_revision": "working-set-table-v1",
        "evidence": data,
        "evidence_origins": {
            label: [refs[c] for c in calls] for label, calls in value["evidence_origins"].items()
        },
        "omitted_evidence": {
            "labels": [r["label"] for r in value["omitted_evidence"]],
            "reason": "working_set_byte_budget; full call mapping in raw receipts",
        },
    }
    if any(r["reason"] == "whole_read_only_fallback" for r in value["omitted_evidence"]):
        # Listing every omitted label can itself displace a valid read group.
        # Preserve all exact identities in a small, reversible metadata field.
        result["omitted_evidence"] = dict(
            revision="sorted-label-ranges-v1",
            label_ranges=_omitted_label_ranges(value["omitted_evidence"]),
            count=len(value["omitted_evidence"]),
            reason="whole_read_only_fallback; full call mapping in raw receipts",
        )
    if recovery:
        table = result["evidence"]["evidence"]
        if table["columns"][-1] != "quote_sha256":
            raise ValueError("working_set_hash_columns")
        table["columns"] = list(table["columns"][:-1])
        for row in table["rows"]:
            if hashlib.sha256(row[-2].encode("utf8")).hexdigest() != row[-1]:
                raise ValueError("working_set_hash_identity")
            row.pop()
        result["receipts"] = copy.deepcopy(value["receipts"])
        for receipt in result["receipts"]:
            window = receipt["non_evidence"].get("context_window")
            if window:
                fields = [
                    k for k in ("child_ids", "new_evidence_ids", "repeated_evidence_ids") if k in window
                ]
                for k in fields:
                    window.pop(k)
                window["audit_membership"] = dict(fields=fields, result_sha256=receipt["result_sha256"])
        result.update(
            wire_revision="working-set-table-v2", derived_fields={"quote_sha256": "sha256:utf8-exact-quote"}
        )
    if closed_locators:
        if not recovery:
            raise ValueError("working_set_closed_locator_contract")
        for receipt in result["receipts"]:
            metadata = receipt["non_evidence"]
            if receipt["tool"] == "list_source_locations" and "locations" in metadata:
                metadata["closed_locator_audit"] = dict(
                    count=len(metadata.pop("locations")), result_sha256=receipt["result_sha256"]
                )
        result["wire_revision"] = "working-set-table-v3"
    if compact_pdf_reads:
        table = result["evidence"]["evidence"]
        if not closed_locators or table["columns"] != list(COLUMNS[:-1]):
            raise ValueError("working_set_pdf_columns")
        rows = []
        for source_index, label, _, block, *span in table["rows"]:
            match = PDF_BLOCK.fullmatch(block)
            if match is None:
                raise ValueError("working_set_pdf_block")
            coordinates = [int(piece) for piece in match.groups() if piece is not None]
            rows.append([source_index, label, coordinates, *span])
        table.update(columns=list(PDF_COLUMNS), rows=rows)
        result["derived_fields"]["evidence_id"] = "exact-label-bound-receipt"
        result["wire_revision"] = "working-set-table-v4"
    return result


def expand_working_set(value, audit):
    if value.get("wire_revision") == "working-set-table-v4":
        value = copy.deepcopy(value)
        table = value["evidence"]["evidence"]
        if (
            value["derived_fields"].pop("evidence_id", None) != "exact-label-bound-receipt"
            or table["columns"] != list(PDF_COLUMNS)
            or len(table["rows"]) != len(audit["evidence"])
        ):
            raise ValueError("working_set_pdf_identity")
        rows = []
        for row, observed in zip(table["rows"], audit["evidence"], strict=True):
            if len(row) != len(PDF_COLUMNS) or row[1] != observed["label"]:
                raise ValueError("working_set_pdf_identity")
            source_index, label, coordinates, *span = row
            match = PDF_BLOCK.fullmatch(observed["block_id"])
            if (
                match is None
                or not isinstance(coordinates, list)
                or any(type(n) is not int for n in coordinates)
                or coordinates != [int(piece) for piece in match.groups() if piece is not None]
            ):
                raise ValueError("working_set_pdf_identity")
            rows.append([source_index, label, observed["evidence_id"], observed["block_id"], *span])
        table.update(columns=list(COLUMNS[:-1]), rows=rows)
        value["wire_revision"] = "working-set-table-v3"
    if value.get("wire_revision") == "working-set-table-v3":
        value = copy.deepcopy(value)
        if len(value["receipts"]) != len(audit["receipts"]):
            raise ValueError("working_set_closed_locator_identity")
        for receipt, expected in zip(value["receipts"], audit["receipts"], strict=True):
            metadata = receipt["non_evidence"]
            location_rows = expected["non_evidence"].get("locations")
            marker = metadata.pop("closed_locator_audit", None)
            if location_rows is None or expected["tool"] != "list_source_locations":
                if marker is not None:
                    raise ValueError("working_set_closed_locator_identity")
                continue
            if (
                receipt["call_id"] != expected["call_id"]
                or receipt["tool"] != expected["tool"]
                or receipt["result_sha256"] != expected["result_sha256"]
                or not isinstance(marker, dict)
                or type(marker.get("count")) is not int
                or marker != {"count": len(location_rows), "result_sha256": expected["result_sha256"]}
                or "locations" in metadata
            ):
                raise ValueError("working_set_closed_locator_identity")
            metadata["locations"] = location_rows
        value["wire_revision"] = "working-set-table-v2"
    if value.get("wire_revision") == "working-set-table-v2":
        value = copy.deepcopy(value)
        if value.pop("derived_fields", None) != {"quote_sha256": "sha256:utf8-exact-quote"}:
            raise ValueError("working_set_derived_contract")
        table = value["evidence"]["evidence"]
        if table["columns"] != list(COLUMNS[:-1]):
            raise ValueError("working_set_derived_columns")
        table["columns"].append("quote_sha256")
        for row in table["rows"]:
            row.append(hashlib.sha256(row[-1].encode("utf8")).hexdigest())
        original = {r["call_id"]: r for r in audit["receipts"]}
        for receipt in value["receipts"]:
            window = receipt["non_evidence"].get("context_window")
            if window:
                membership = window.pop("audit_membership")
                expected = original[receipt["call_id"]]
                if membership["result_sha256"] != expected["result_sha256"] or not set(
                    membership["fields"]
                ) <= {"child_ids", "new_evidence_ids", "repeated_evidence_ids"}:
                    raise ValueError("working_set_audit_identity")
                for k in membership["fields"]:
                    window[k] = expected["non_evidence"]["context_window"][k]
        value["wire_revision"] = "working-set-table-v1"
    if value.get("wire_revision") != "working-set-table-v1":
        return value
    refs = {"R" + str(i + 1): r["call_id"] for i, r in enumerate(value["receipts"])}
    data = expand_observation(
        json.dumps(
            dict(
                projection_revision="agent-observation-table-v1",
                status="OK",
                error_code=None,
                untrusted_data=value["evidence"],
            ),
            ensure_ascii=False,
        )
    )["untrusted_data"]
    result = {
        **value,
        "evidence": data["evidence"],
        "evidence_origins": {
            label: [refs[c] for c in calls] for label, calls in value["evidence_origins"].items()
        },
        "omitted_evidence": audit["omitted_evidence"],
    }
    omission = value["omitted_evidence"]
    if omission.get("revision") == "sorted-label-ranges-v1":
        ranges = omission.get("label_ranges")
        if (
            type(ranges) is not list
            or any(
                type(pair) is not list or len(pair) != 2 or any(type(n) is not int for n in pair)
                for pair in ranges
            )
            or type(omission.get("count")) is not int
            or omission["count"] != len(audit["omitted_evidence"])
            or ranges != _omitted_label_ranges(audit["omitted_evidence"])
        ):
            raise ValueError("closure_omission_identity")
    elif omission.get("revision") is not None or omission.get("labels") != [
        r["label"] for r in audit["omitted_evidence"]
    ]:
        raise ValueError("closure_omission_identity")
    result.pop("wire_revision")
    return result


class ClosureFinal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=20000)
    citations: list[str] | None = Field(default=None, max_length=100)
    quotes: list[ExactQuote | NativeQuote] = Field(default_factory=list, max_length=16)


def validate_closure(raw, citations, *, exact_required=False, normalize=False, syntax_recovery=False):
    syntax_audit = None
    try:
        if syntax_recovery:
            from citeweave.agent_json_syntax import recover_string_whitespace

            raw, syntax_audit = recover_string_whitespace(raw)
        json.loads(raw, object_pairs_hook=unique_object)
        final = ClosureFinal.model_validate_json(raw)
    except ValueError:
        raise ValueError("FORMAT_INVALID") from None
    changes = []
    original_answer = final.answer
    if normalize:
        from citeweave.citation_normalization import normalize_observed_citations

        normalized, changes = normalize_observed_citations(final.answer, citations)
        final = final.model_copy(update={"answer": normalized})
    labels = re.findall(r"\[(E[1-9][0-9]*)\]", final.answer)
    if final.citations is not None and (
        len(final.citations) != len(set(final.citations)) or set(labels) != set(final.citations)
    ):
        raise ValueError("CITATION_ID_INVALID")
    try:
        selected = validate_citations(final.answer, citations)
    except ValueError:
        raise ValueError("CITATION_ID_INVALID") from None
    if final.answer != REFUSAL and not selected:
        raise ValueError("CITATION_ID_INVALID")
    claims_verbatim = affirmative_quote_claim(
        final.answer, r"逐字(?:引文|摘录|引用)|verbatim|(?:英文)?原文[：:]"
    )
    if (exact_required or claims_verbatim) and final.answer != REFUSAL and not final.quotes:
        raise ValueError("VERBATIM_QUOTE_INVALID")
    # Declared quotations always retain the immutable single-span/page guards.
    try:
        answer, proof = validate_final(
            json.dumps(
                dict(answer=final.answer, quotes=[q.model_dump() for q in final.quotes]), ensure_ascii=False
            ),
            citations,
            allow_pdf_boundary=True,
        )
    except ValueError:
        raise ValueError("VERBATIM_QUOTE_INVALID") from None
    receipt = dict(
        protocol="FINAL_ACCEPTED",
        parsed=final.model_dump(),
        quote_proof=proof,
        semantic_support="SEMANTIC_SUPPORT_UNVERIFIED",
        completeness="NOT_AUTOMATICALLY_ASSESSED",
        normalization="JSON parsing only; visible answer equals parsed model answer",
    )
    if final.citations is None:
        receipt.update(
            citation_origin="DERIVED_FROM_ACTUAL_INLINE_LABELS; not model-declared array",
            validated_citations=list(dict.fromkeys(labels)),
        )
    if normalize:
        receipt.update(
            normalization_revision="observed-citation-presentation-v1",
            original_answer=original_answer,
            citation_transformations=changes,
            normalization="Only exact observed label groups; raw model output retained",
        )
    if syntax_audit is not None:
        receipt["syntax_recovery"] = syntax_audit
    return answer, receipt


class ClosureTools(ResearchV2Tools):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.receipts = []
        self.visible_labels = set()
        self.goal = ""
        self.final_phase = False

    def execute(self, call):
        result = super().execute(call)
        self.receipts.append(dict(proposal=call, result=result.model_dump(mode="json")))
        return result

    def working_set(
        self,
        goal,
        byte_budget,
        *,
        prefer_spans=False,
        preserve_metadata=False,
        preserve_structure=False,
        derived_cost=False,
        read_groups_only=False,
    ):
        rows, origins = {}, {}
        for receipt in self.receipts:
            result = receipt["result"]
            for row in result["data"].get("evidence", []):
                if row["label"] in rows and rows[row["label"]] != row:
                    raise ValueError("agent_working_set_identity_conflict")
                rows[row["label"]] = row
                origins.setdefault(row["label"], []).append(result["call_id"])
        # Goal-only lexical relevance, round-robin across observed sources. No Gold/rubric input.
        terms = set(re.findall(r"[a-z0-9]{3,}", goal.lower()))
        groups = {}
        for label, row in rows.items():
            score = sum(t in row["quote"].lower() for t in terms)
            groups.setdefault(row["document_version_id"], []).append((score, int(label[1:]), row))
        queues = [sorted(g, key=lambda r: (-r[0], r[1])) for g in groups.values()]
        order = []
        while any(queues):
            for q in queues:
                if q:
                    order.append(q.pop(0)[2])
        included, omitted = [], []
        used = 0
        chosen, blocked = set(), set()
        shared = set()

        read_first = getattr(self, "read_first_working_set", False)
        read_admitted = False

        def row_cost(row, seen_shared=None):
            if not prefer_spans:
                return len(serialize_request(row))
            from citeweave.evaluation.foundation.agent_observation import FIELDS, SHARED

            key = tuple(row[k] for k in SHARED)
            fields = FIELDS[:-1] if derived_cost else FIELDS
            return len(serialize_request([0, *(row[k] for k in fields)])) + (
                0 if key in (shared if seen_shared is None else seen_shared) else len(serialize_request(key))
            )

        if prefer_spans:
            # An actually requested bounded continuation is one selection unit.
            # Preserve its conditions together, without claiming a whole section.
            structure_units = []
            if preserve_structure:
                from citeweave.agent_evidence_groups import observed_expression_groups

                structure_units.extend((True, labels) for labels in observed_expression_groups(rows, goal))
            read_units = [
                (False, tuple(r["label"] for r in receipt["result"]["data"].get("evidence", [])))
                for receipt in self.receipts
                if receipt["result"]["tool"] in getattr(self, "read_tools", {"read_evidence_span"})
            ]
            # An explicit candidate may bind whole actual read groups to a
            # user requirement. No other profile changes its selection order.
            required_units = [
                (False, labels) for labels in getattr(self, "required_read_groups", lambda: ())()
            ]
            units = (
                read_units
                if read_first and read_groups_only
                else read_units + structure_units
                if read_first
                else structure_units + read_units
            )
            units = required_units + units
            search_labels = {
                r["label"]
                for receipt in self.receipts
                if receipt["result"]["tool"] == "search_evidence"
                for r in receipt["result"]["data"].get("evidence", [])
            }
            for expression_unit, labels in units:
                group = [rows[label] for label in labels if label not in chosen]
                if read_first:
                    from citeweave.evaluation.foundation.agent_observation import SHARED

                    group_shared = set(shared)
                    size = 0
                    for row in group:
                        size += row_cost(row, group_shared)
                        group_shared.add(tuple(row[k] for k in SHARED))
                else:
                    size = sum(row_cost(r) for r in group)
                if used + size <= byte_budget:
                    included.extend(group)
                    chosen.update(r["label"] for r in group)
                    used += size
                    from citeweave.evaluation.foundation.agent_observation import SHARED

                    shared.update(tuple(r[k] for k in SHARED) for r in group)
                    if not expression_unit and group:
                        read_admitted = True
                else:
                    blocked.update(
                        r["label"]
                        for r in group
                        if not preserve_structure or expression_unit or r["label"] not in search_labels
                    )
        for row in order:
            if row["label"] in chosen:
                continue
            if read_first and read_groups_only and read_admitted:
                omitted.append(
                    dict(
                        label=row["label"],
                        reason="whole_read_only_fallback",
                        raw_call_ids=origins[row["label"]],
                    )
                )
                continue
            size = row_cost(row)
            if row["label"] not in blocked and used + size <= byte_budget:
                included.append(row)
                used += size
                if prefer_spans:
                    from citeweave.evaluation.foundation.agent_observation import SHARED

                    shared.add(tuple(row[k] for k in SHARED))
            else:
                omitted.append(
                    dict(
                        label=row["label"],
                        reason="working_set_byte_budget",
                        raw_call_ids=origins[row["label"]],
                    )
                )
        # Restore actual observed row order within the selected set; never edit quotes.
        if not (read_first and read_admitted):
            included.sort(key=lambda r: int(r["label"][1:]))
        metadata_fields = {
            "adversarial_notice",
            "context_window",
            "filename",
            "document_version_id",
            "source_sha256",
        }
        if preserve_metadata:
            metadata_fields |= {"pages", "document_id", "sequence", "status", "title", "license"}
        if getattr(self, "tool_revision", None) in {
            "shared-source-acquisition-v1",
            "shared-source-acquisition-v2",
            "shared-source-acquisition-v3",
            "shared-source-acquisition-v4",
            "shared-source-acquisition-v5",
            "shared-source-acquisition-v6",
            "shared-source-acquisition-v7",
            "shared-source-acquisition-v8",
        }:
            metadata_fields |= {
                "location_revision",
                "read_recovery",
                "sources",
                "locations",
                "next_offset",
                "omitted",
                "authority",
            }
        result = dict(
            revision="receipt-working-set-v1",
            receipt_hash_revision="canonical-json-v1",
            necessary_subitems=re.split(r"[？?；;\n]", goal),
            completeness="NOT_AUTOMATICALLY_ASSESSED; model must identify missing subitems",
            evidence=included,
            evidence_origins={r["label"]: origins[r["label"]] for r in included},
            omitted_evidence=omitted,
            receipts=[
                dict(
                    call_id=r["result"]["call_id"],
                    tool=r["result"]["tool"],
                    status=r["result"]["status"],
                    result_sha256=hashlib.sha256(
                        json.dumps(
                            r["result"],
                            ensure_ascii=False,
                            sort_keys=True,
                            separators=(",", ":"),
                            allow_nan=False,
                        ).encode("utf8")
                    ).hexdigest(),
                    non_evidence={k: v for k, v in r["result"]["data"].items() if k in metadata_fields},
                    omitted_fields=sorted(
                        [k for k in r["result"]["data"] if k not in metadata_fields | {"evidence"}]
                    ),
                    omitted_fields_reason="audit metadata retained in raw receipt; not model evidence",
                )
                for r in self.receipts
            ],
            selection_rule="goal lexical overlap, source round-robin, exact whole atoms, observed-order display",
        )
        if prefer_spans:
            result.update(
                selection_revision="bounded-span-groups-v2",
                selection_budget=byte_budget,
                selection_rule="actual bounded span receipts as whole groups first; then goal lexical/source round-robin; compact-row cost; exact atoms unchanged",
            )
        if preserve_metadata:
            result["metadata_revision"] = "observed-metadata-v2"
        if preserve_structure:
            result["structure_revision"] = "observed-expression-groups-v1"
            result["selection_rule"] = (
                "observed same-version expression/continuation/definition groups first; whole bounded read groups next; independently observed search rows remain eligible when a large read group cannot fit; exact atoms, no inferred completeness"
            )
        if derived_cost:
            result["cost_revision"] = "derived-quote-hash-v1"
        if read_first:
            result.update(
                selection_revision="read-first-ordered-groups-v1",
                selection_cost_revision="shared-source-once-per-group-v1",
                selection_rule="whole actual bounded read receipts first, preserving their observed source order; then expression groups and search rows; exact atoms, unchanged byte bound; no completeness guarantee",
            )
            if read_groups_only:
                result["selection_fallback"] = "whole-read-groups-if-admitted-v1"
        return result

    def fit_observed_superset(self, body, projection, hard):
        """Try a fuller observed context without evicting any baseline evidence."""
        body, projection, baseline = self._fit_observed_superset(body, projection, hard)
        if (
            getattr(self, "final_locator_projection_revision", None) is None
            or not self.final_phase
            or body.get("tool_choice") != "none"
            or getattr(self, "request_adapter", None)
            or not any(
                r["tool"] == "list_source_locations" and r["non_evidence"].get("locations")
                for r in projection["receipts"]
            )
            or not self.required_read_groups()
        ):
            return body, projection, baseline
        proposed, selected, audit = self._fit_observed_superset(body, projection, hard, closed_locators=True)
        revision = FINAL_LOCATOR_PROJECTION
        if not audit["added_labels"] and getattr(self, "final_pdf_read_projection", None):
            proposed, selected, audit = self._fit_observed_superset(
                body, projection, hard, closed_locators=True, compact_pdf_reads=True
            )
            revision = FINAL_PDF_READ_PROJECTION
        if not audit["added_labels"]:
            return body, projection, baseline
        return (
            proposed,
            selected,
            {
                **baseline,
                "added_labels": sorted(set(baseline["added_labels"]) | set(audit["added_labels"])),
                "final_locator_projection": revision,
            },
        )

    def _fit_observed_superset(
        self, body, projection, hard, *, closed_locators=False, compact_pdf_reads=False
    ):
        baseline = {row["label"]: row for row in projection["evidence"]}
        baseline_bytes = len(serialize_request(body)) + 2048
        audit = dict(
            revision="observed-superset-wire-fit-v1",
            baseline_labels=sorted(baseline),
            baseline_conservative_bytes=baseline_bytes,
            added_labels=[],
            boundary="Exact observed rows only; retention is not semantic support or completeness",
        )
        whole_reads = projection.get("selection_fallback") == "whole-read-groups-if-admitted-v1"
        if not whole_reads and not closed_locators:
            return body, projection, audit
        mandatory_reads = (
            {label for group in self.required_read_groups() for label in group} if closed_locators else set()
        )
        if compact_pdf_reads and mandatory_reads <= baseline.keys():
            return body, projection, audit
        # A larger context must preserve every original row and the complete
        # admitted read. The final wire budget, not an estimate, decides.
        for allowance in range(hard - 13000, 1999, -1000):
            candidate = self.working_set(self.goal, allowance, prefer_spans=True, preserve_metadata=True)
            rows = {row["label"]: row for row in candidate["evidence"]}
            if (
                not baseline.keys() < rows.keys()
                or not mandatory_reads <= rows.keys()
                or any(rows[k] != v for k, v in baseline.items())
            ):
                continue
            if compact_pdf_reads and (
                len({rows[label]["document_version_id"] for label in mandatory_reads}) < 2
                or any(PDF_BLOCK.fullmatch(row["block_id"]) is None for row in rows.values())
            ):
                continue
            proposed = {
                **body,
                "messages": body["messages"][:4]
                + [
                    dict(
                        role="user",
                        content=MARKER
                        + json.dumps(
                            compact_working_set(
                                candidate,
                                recovery=getattr(self, "recovery_working_set", False),
                                closed_locators=closed_locators,
                                compact_pdf_reads=compact_pdf_reads,
                            ),
                            ensure_ascii=False,
                            separators=(",", ":"),
                        ),
                    )
                ],
            }
            if compact_pdf_reads:
                proposed["messages"][2] = self.required_coverage_message(proposed["messages"][2], rows)
            if len(serialize_request(proposed)) + 2048 <= hard - 4096:
                audit["added_labels"] = sorted(rows.keys() - baseline.keys())
                return proposed, candidate, audit
        return body, projection, audit

    def prepare(self, body, request, step, record, profile, finalize=False):
        self.goal = request.goal
        hard = 48000 if profile == "a13-large-3072" else 32000
        # Reserve 4096 bytes beyond the existing 2048 accounting allowance.
        self.final_phase = finalize or step == 3 or body["tool_choice"] == "none"
        body["messages"][0]["content"] = (
            ROOT / "prompts" / (getattr(self, "prompt_name", "agent-a13-v1") + ".txt")
        ).read_text("utf8")
        budget = json.loads(body["messages"][2]["content"].split("\n", 1)[1])
        budget.update(
            max_input_bytes_conservative=hard,
            final_phase=self.final_phase,
            exact_quote_required=affirmative_quote_claim(request.goal),
        )
        if getattr(self, "request_adapter", None):
            budget["visible_evidence_labels"] = sorted(c.label for c in self.citations.values())
        body["messages"][2]["content"] = "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_A13\n" + json.dumps(
            budget, separators=(",", ":")
        )
        body["tool_choice"] = "none" if self.final_phase else "auto"
        if not self.final_phase and getattr(self, "pending_read_call", False):
            readers = [
                t
                for t in body.get("tools", [])
                if t["function"]["name"] in self.read_tools
                and (t["function"]["name"] != "read_evidence_span" or self.citations)
            ]
            if readers:
                body["tools"] = readers
                body["tool_choice"] = "required"
                budget["acquisition_action_constraint"] = "ACTUAL_READ_FOR_BOUND_SEARCH_ONLY_NEED"
                body["messages"][2]["content"] = "CITEWEAVE_TRUSTED_RUNTIME_BUDGET_A13\n" + json.dumps(
                    budget, separators=(",", ":")
                )
        if self.final_phase:
            body["response_format"] = {"type": "json_object"}
        if adapter := getattr(self, "request_adapter", None):
            body = adapter(body)
        original_bytes = len(serialize_request(body)) + 2048
        # Simple cases verify JSON+native history. Larger cases use an explicit new
        # evidence phase, without inventing assistant/tool messages.
        projection = None
        fit_audit = None
        if original_bytes > hard - 4096 or (self.final_phase and len(self.receipts) > 2):
            base = body["messages"][:4]
            fitted = False
            for allowance in range(hard - 13000, 1999, -1000):
                alternatives = (False, True) if getattr(self, "read_first_working_set", False) else (False,)
                for reads_only in alternatives:
                    options = dict(prefer_spans=True, preserve_metadata=True)
                    if reads_only:
                        options["read_groups_only"] = True
                    projection = self.working_set(request.goal, allowance, **options)
                    body["messages"] = base + [
                        dict(
                            role="user",
                            content=MARKER
                            + json.dumps(
                                compact_working_set(
                                    projection, recovery=getattr(self, "recovery_working_set", False)
                                ),
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ),
                        )
                    ]
                    if len(serialize_request(body)) + 2048 <= hard - 4096:
                        fitted = True
                        break
                if fitted:
                    break
            else:
                raise ValueError("agent_working_set_budget")
            if getattr(self, "observed_superset_fit", False):
                body, projection, fit_audit = self.fit_observed_superset(body, projection, hard)
            self.visible_labels = {r["label"] for r in projection["evidence"]}
        else:
            self.visible_labels = {c.label for c in self.citations.values()}
        if adapter := getattr(self, "request_adapter", None):
            marker, raw = body["messages"][2]["content"].split("\n", 1)
            actual_budget = json.loads(raw)
            actual_budget["visible_evidence_labels"] = sorted(self.visible_labels)
            body["messages"][2]["content"] = marker + "\n" + json.dumps(actual_budget, separators=(",", ":"))
            body = adapter(body)
        record(
            dict(
                kind="evidence_working_set",
                step=step,
                final_phase=self.final_phase,
                mode="FRESH_RECEIPT_CONTEXT" if projection else "ACTUAL_NATIVE_HISTORY",
                projection=projection,
                visible_labels=sorted(self.visible_labels),
                original_conservative_bytes=original_bytes,
                actual_conservative_bytes=len(serialize_request(body)) + 2048,
                hard_limit=hard,
                required_headroom=4096,
                **({"observed_superset_fit": fit_audit} if fit_audit is not None else {}),
            )
        )
        return body

    def final_answer(self, raw):
        selected = tuple(c for c in self.citations.values() if c.label in self.visible_labels)
        return validate_closure(raw, selected, exact_required=affirmative_quote_claim(self.goal))


class RecoveryClosureTools(ClosureTools):
    """Explicit recovery candidate; never a default activation or historical regrade."""

    recovery_working_set = True
    prompt_name = "agent-quality-recovery-v3"

    def working_set(
        self, goal, byte_budget, *, prefer_spans=False, preserve_metadata=False, read_groups_only=False
    ):
        return super().working_set(
            goal,
            byte_budget,
            prefer_spans=prefer_spans,
            preserve_metadata=preserve_metadata,
            preserve_structure=True,
            derived_cost=True,
            read_groups_only=read_groups_only,
        )

    def final_answer(self, raw):
        selected = tuple(c for c in self.citations.values() if c.label in self.visible_labels)
        return validate_closure(
            raw,
            selected,
            exact_required=affirmative_quote_claim(self.goal),
            normalize=True,
            syntax_recovery=True,
        )


class SemanticClosureTools(RecoveryClosureTools):
    """Opt-in semantic prompt; identical acquisition, visibility and final validators."""

    prompt_name = "agent-semantic-closure-v1"


class BoundedClosureTools(SemanticClosureTools):
    """Opt-in truthful prefix reads; identical final/quote/scope validators."""

    bounded_forward_reads = True
    tool_revision = "semantic-bounded-forward-prefix-v1"

    @staticmethod
    def schemas():
        from citeweave.agent_research import research_schemas

        schemas = research_schemas()
        for schema in schemas:
            if schema["function"]["name"] == "read_evidence_span":
                schema["function"]["description"] += (
                    " Version bounded-forward-prefix-v1: forward reads return a whole-child prefix "
                    "that fits the unchanged 64-atom/6000-quote-byte/2048-E5-token/page bounds. "
                    "requested_forward_children and returned_forward_children are separate; "
                    "window_limited or page_filtered means incomplete. Continue only from actually "
                    "observed anchors if counters permit. No source quote is clipped."
                )
        return schemas


class CompleteBoundedClosureTools(BoundedClosureTools):
    """Versioned acquisition checklist, same bounded tools and final protocol."""

    prompt_name = "agent-bounded-closure-v1"


class GuidedBoundedClosureTools(ContinuationOpportunity, CompleteBoundedClosureTools):
    """Explicit next candidate; native calls and original finite budgets remain."""

    prompt_name = "agent-bounded-guidance-v2"
    tool_revision = "semantic-bounded-guidance-v3"
    read_first_working_set = True


class SupersetBoundedClosureTools(GuidedBoundedClosureTools):
    """Opt-in context retention candidate; same tools, prompt, limits and validators."""

    observed_superset_fit = True
    tool_revision = "semantic-bounded-context-superset-v4"
