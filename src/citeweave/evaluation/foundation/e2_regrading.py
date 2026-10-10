"""Explicit read-only import of public E2 v2 receipts; no redispatch or PG activation."""

import hashlib
import json
from pathlib import Path
from uuid import UUID

from citeweave.conversation_contract import Acceptance, Admission
from citeweave.conversation_history import HistoryQuery, HistorySelection
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.evaluation.foundation.component_observation import ComponentTrace
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Gold, Score, digest
from citeweave.evaluation.foundation.core import Environment, EvaluationInput, rule_score
from citeweave.evaluation.foundation.e1b_reporting import diagnostic_stage_report
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.metrics import (
    CitationCheck,
    PhysicalCitationInput,
    physical_citation_validity,
)
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.metrics import ranking_metrics
from citeweave.evaluation.telecom_dataset import Aspect, SupportGroup
from citeweave.evidence import EvidenceSpan, resolve_span
from citeweave.history_relevance import CandidateHistory, candidate_messages, resolve_response

RAG_RULE_NAMES = (
    "runtime_accepted",
    "physical_citation_validity",
    "necessary_group_coverage",
    "necessary_aspect_coverage",
    "recall_at_20",
    "mrr_at_20",
    "ndcg_at_20",
    *(name + "_group_coverage" for name in ("dense", "bm25", "union", "rrf", "rrf_pool", "bge", "pack")),
    *(
        left + "_to_" + right + "_retention"
        for left, right in (
            ("union", "rrf"),
            ("rrf", "rrf_pool"),
            ("rrf_pool", "bge"),
            ("bge", "pack"),
            ("pack", "generation_context"),
        )
    ),
)

E2_MANIFEST = "158157d2c98d14c46f9ab4a67bbfbda7e2f24f323b1900f4c39fdc865ca68b45"


def load_json(root, name):
    path = root / name
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("e2_receipt_path_escape")
    return json.loads(path.read_bytes())


class E2Archive:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.manifest = load_json(self.root, "freeze-v2/manifest.json")
        if digest(self.manifest) != E2_MANIFEST:
            raise ValueError("e2_frozen_manifest_drift")
        self.dataset = Dataset.model_validate(self.manifest["dataset"])
        self.tasks = {t.id: t for t in self.dataset.tasks}
        self.gold = {g["task_id"]: Gold.model_validate(g) for g in self.manifest["gold"]}
        self.records = {}
        for identity in self.manifest["pilot_task_ids"]:
            row = load_json(self.root, f"execution-v2/execution-{identity}.json")
            if row["task_sha256"] != digest(self.tasks[identity]) or row["manifest_sha256"] != E2_MANIFEST:
                raise ValueError("e2_execution_binding_drift")
            if (
                row["dataset_sha256"] != digest(self.dataset)
                or row["configuration_sha256"] != digest(self.manifest["configuration"])
                or row["bindings_sha256"] != digest(self.manifest["bindings"])
            ):
                raise ValueError("e2_execution_input_drift")
            if row["accepted"] != (row["status"] == "ACCEPTED"):
                raise ValueError("e2_acceptance_status_drift")
            if row["status"] != "NOT_RUN":
                self.records[identity] = row

    def observation(self, identity):
        task = self.tasks[identity]
        row = self.records.get(identity)
        status = row["status"] if row else "NOT_RUN"
        result = row["readback"]["accepted"]["result"] if row and row["accepted"] else None
        ref = ArtifactRef(
            id=identity, version="e2-v2", sha256=digest(row or {"task": digest(task), "status": "NOT_RUN"})
        )
        return EvaluationInput(
            task=task,
            execution=ref,
            execution_status=status,
            environment=Environment(
                id="e2-public-documents",
                version="2",
                kind="RAG",
                source_refs=tuple(
                    ArtifactRef(id=s.id, version=s.version, sha256=s.sha256)
                    for s in self.dataset.sources
                    if s.id in task.source_ids
                ),
                scope=task.source_ids,
                execution_evidence="REAL_E2",
            ),
            gold=artifact_ref(self.gold[identity]),
            gold_status=self.gold[identity].status,
            output=ArtifactRef(id=identity + "-output", version="1", sha256=digest(result))
            if result
            else None,
            trace=ArtifactRef(
                id=identity + "-trace",
                version="1",
                sha256=digest(row["component_traces"] or row["readback"]["operational"]),
            )
            if row
            else None,
        )

    def rag_scores(self, observation):
        identity = observation.task.id
        if observation != self.observation(identity):
            raise ValueError("e2_observation_binding_mismatch")
        row = self.records.get(identity)
        runtime = rule_score(
            "runtime_accepted",
            int(observation.execution_status == "ACCEPTED"),
            1,
            refs=(observation.execution.sha256,),
            reason="durable_completion_not_quality",
        )
        names = RAG_RULE_NAMES[1:]
        if row is None or not row["accepted"]:
            return (
                runtime,
                *(rule_score(n, 0, 1, status="MISSING", reason="execution_not_accepted") for n in names),
            )
        bindings = tuple(
            ProductEvidenceBinding.model_validate(b)
            for b in self.manifest["bindings"]
            if b["source"]["id"] in observation.task.source_ids
        )
        scope = row["readback"]["turn"]["request"]["scope"]
        resolver = EvidenceResolver(
            bindings, workspace_id=bindings[0].workspace_id, kb_id=scope["kb_id"], require_ready=False
        )
        result = row["readback"]["accepted"]["result"]
        citations = []
        for c in result["answer"]["citations"]:
            span = EvidenceSpan.model_validate(c["span"])
            bound, original = resolver.by_span[str(span.id)]
            block = next(b for b in bound.blocks if b.block_id == span.block_id)
            resolve_span(span, block, block.scope)
            valid = (
                span == original
                and c["evidence_id"] == str(span.id)
                and c["document_version_id"] == bound.document_version_id
            )
            citations.append(
                CitationCheck(
                    citation_id=c["label"],
                    physical_valid=valid,
                    authorized=bound.document_version_id in scope["version_ids"],
                    reference=observation.execution.sha256,
                )
            )
        physical = physical_citation_validity(PhysicalCitationInput(citations=tuple(citations)))
        trace = ComponentTrace.model_validate(row["component_traces"][0])
        groups = tuple(SupportGroup.model_validate(g) for g in self.manifest["groups"][identity])
        aspects = tuple(Aspect.model_validate(a) for a in self.manifest["aspects"][identity])
        diagnostic = diagnostic_stage_report(
            trace, resolver, groups, aspects, gold_ref=observation.gold.sha256
        )
        stage = diagnostic["stages"]["generation_context"]
        coverage = tuple(
            rule_score(
                n,
                len(stage[k] or ()),
                d,
                status="MEASURED" if stage[k] is not None and d else "MISSING",
                reason="declared_finite_ranges_PROVISIONAL_not_semantic_sufficiency",
                refs=(digest(trace), observation.gold.sha256),
            )
            for n, k, d in (
                ("necessary_group_coverage", "covered_groups", len(groups)),
                ("necessary_aspect_coverage", "covered_aspects", len(aspects)),
            )
        )
        stage_scores = tuple(
            rule_score(
                name + "_group_coverage",
                len(payload["covered_groups"] or ()),
                len(groups),
                status="MEASURED" if payload["covered_groups"] is not None and groups else "MISSING",
                reason="PROVISIONAL_finite_AND_OR_source_bound_groups_not_semantic",
                refs=(digest(trace), observation.gold.sha256),
            )
            for name, payload in diagnostic["stages"].items()
            if name != "generation_context"
        )
        retention_scores = tuple(
            rule_score(
                edge["upstream"] + "_to_" + edge["downstream"] + "_retention",
                edge["retained_groups"] or 0,
                edge["denominator"] or 0,
                status="MISSING" if edge["denominator"] is None else None,
                reason="upstream_covered_finite_groups; empty_upstream_is_NA_not_PASS",
                refs=(digest(trace), observation.gold.sha256),
            )
            for edge in diagnostic["edges"]
        )
        rrf = next(s for s in trace.stages if s.stage == "rrf")
        witness_ids = {
            key.span_id
            for g in groups
            for alt in g.alternatives
            for r in alt
            for key in resolver.resolve(r).witnesses
        }
        relevant = {c.candidate_id for c in rrf.candidates if witness_ids & set(c.evidence_ids)}
        ranking = ranking_metrics([c.candidate_id for c in rrf.candidates], relevant, 20)
        rank_scores = tuple(
            Score(
                metric_id=n,
                revision="1",
                status="MEASURED" if ranking[k] is not None else "MISSING",
                value=ranking[k],
                denominator=len(relevant) if k == "recall" else 1,
                numerator=ranking[k] * len(relevant)
                if k == "recall" and ranking[k] is not None
                else ranking[k],
                unit="ratio",
                method="RULE",
                reason="finite_rrf_candidate_witness_relevance; necessary AND_OR evaluated separately",
            )
            for n, k in (("recall_at_20", "recall"), ("mrr_at_20", "mrr"), ("ndcg_at_20", "ndcg"))
        )
        return (runtime, physical, *coverage, *rank_scores, *stage_scores, *retention_scores)

    def stage_diagnostic(self, identity):
        row = self.records.get(identity)
        if not row or not row["component_traces"]:
            return None
        bindings = tuple(
            ProductEvidenceBinding.model_validate(b)
            for b in self.manifest["bindings"]
            if b["source"]["id"] in self.tasks[identity].source_ids
        )
        resolver = EvidenceResolver(
            bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id, require_ready=False
        )
        return diagnostic_stage_report(
            ComponentTrace.model_validate(row["component_traces"][0]),
            resolver,
            tuple(SupportGroup.model_validate(g) for g in self.manifest["groups"][identity]),
            tuple(Aspect.model_validate(a) for a in self.manifest["aspects"][identity]),
            gold_ref=digest(self.gold[identity]),
        )

    def replay_history(self):
        identity = "e2-normative-must-followup"
        row = self.records[identity]
        durable = load_json(self.root, "review-rfc9111-2616-v2/independent-durable-followup.json")
        history = HistorySelection.model_validate(durable["history"])
        request = Admission.model_validate(row["readback"]["turn"]["request"])
        initial = self.records["e2-normative-must"]
        previous = Acceptance.model_validate(initial["readback"]["accepted"])
        context = InterpretationInput(
            conversation_id=UUID(row["conversation_id"]),
            turn_id=UUID(row["readback"]["turn"]["id"]),
            request=request,
            previous=previous,
            history=history,
        )
        candidates = CandidateHistory(
            query=HistoryQuery(scope=request.scope, expected_head=request.expected_head), history=history
        )
        provider = row["provider"][0]
        body = load_json(self.root, f"execution-v2/request-{provider['call_id']}.json")
        if candidate_messages(context, candidates) != body["messages"]:
            raise ValueError("e2_history_request_drift")
        if hashlib.sha256(provider["text"].encode()).hexdigest() != provider["response_sha256"]:
            raise ValueError("e2_history_response_drift")
        try:
            current, draft, _ = resolve_response(
                provider["text"], context=context, candidates=candidates, run_id=UUID(row["run_id"])
            )
            interpret(current, draft=draft)
        except ValueError as exc:
            error = str(exc)
            if error != "interpretation_incomplete_provenance":
                raise
        else:
            raise ValueError("e2_history_expected_rejection_missing")
        if row["acceptance_id"] is not None or row["expected_head"] != initial["acceptance_id"]:
            raise ValueError("e2_unknown_history_head_drift")
        phases = row["provider_durable"]["phases"]
        import copy

        from citeweave.history_relevance import RelevanceDraft

        wire = RelevanceDraft.model_validate_json(provider["text"]).model_dump(mode="json")
        corrected = copy.deepcopy(wire)
        for fact in corrected["facts"]:
            if fact["kind"] == "entity" and fact["value"] in {"SHOULD", "RECOMMENDED"}:
                fact["origin"] = {"type": "current", "occurrence": 0}
        minimal = dict(
            topic_relation="continue",
            dependency="required",
            relevant_sources=[wire["relevant_sources"][0]],
            facts=[
                dict(
                    kind="constraint",
                    value="RFC2119",
                    origin=dict(type="history", source=wire["relevant_sources"][0]),
                ),
                dict(kind="entity", value="SHOULD", origin=dict(type="current", occurrence=0)),
                dict(kind="entity", value="RECOMMENDED", origin=dict(type="current", occurrence=0)),
            ],
        )
        counterfactuals = []
        for label, value, expected in (
            ("current_entity_origins", corrected, "CLARIFY"),
            ("inherited_document_constraint", minimal, "USE_REWRITE"),
        ):
            ctx, draft, _ = resolve_response(
                json.dumps(value), context=context, candidates=candidates, run_id=UUID(row["run_id"])
            )
            result = interpret(ctx, draft=draft)
            if result.mode != expected:
                raise ValueError("e2_history_control_unexpected_mode")
            counterfactuals.append(
                dict(label=label, mode=result.mode, origin="SYNTHETIC_COUNTERFACTUAL_NOT_MODEL_OUTPUT")
            )
        incomplete = copy.deepcopy(minimal)
        incomplete["facts"][0]["origin"]["source"]["acceptance_id"] = "00000000-0000-0000-0000-000000000000"
        try:
            ctx, draft, _ = resolve_response(
                json.dumps(incomplete), context=context, candidates=candidates, run_id=UUID(row["run_id"])
            )
            interpret(ctx, draft=draft)
        except ValueError:
            counterfactuals.append(
                dict(
                    label="incomplete_origin",
                    status="REJECTED",
                    origin="SYNTHETIC_COUNTERFACTUAL_NOT_MODEL_OUTPUT",
                )
            )
        else:
            raise ValueError("e2_incomplete_history_origin_accepted")
        return dict(
            status="REJECTED",
            error_code=error,
            execution_status=row["status"],
            generation_calls=sum(p["phase"] == "generation" for p in phases),
            completed_phases=sum(p["state"] == "COMPLETED" for p in phases),
            cost_estimates_preserved=all(p["estimated_yuan"] is not None for p in phases),
            acceptance=None,
            history_head=row["expected_head"],
            retry="FORBIDDEN",
            receipt_sha256=digest(row),
            response_sha256=provider["response_sha256"],
            counterfactuals=counterfactuals,
        )
