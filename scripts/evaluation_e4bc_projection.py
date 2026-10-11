"""Read-only E4BC projection using existing scoring/review contracts, never dispatch."""

import argparse
import hashlib
import json
import re
from collections import Counter
from html import escape
from pathlib import Path

from evaluation_e4a import answer_form, blind_html, decision_template, page
from evaluation_e4bc import ORDER, fresh_output, load, write

from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, Rubric, Score, digest
from citeweave.evaluation.foundation.core import (
    Environment,
    EvaluationInput,
    FeedbackCase,
    regrade,
    save_revision,
)
from citeweave.evaluation.foundation.e2_regrading import RAG_RULE_NAMES, E2Archive
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.expert_projection import (
    AnswerEvidenceView,
    AnswerReviewView,
    CampaignView,
)
from citeweave.evaluation.foundation.gold_workflow import ReviewPacket, build_packet, render_packet
from citeweave.evaluation.foundation.hybrid import (
    JUDGE_PROMPT_TEXT,
    SEMANTIC_LAYERS,
    ReviewPlan,
    blind_judge_request,
    semantic_vector,
)
from citeweave.evaluation.foundation.judge_preparation import JudgeInput
from citeweave.evaluation.foundation.platform_run import core_rubric, definitions
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.workspace import (
    ComparisonView,
    EvidenceView,
    TaskView,
    TraceView,
    WorkspaceSnapshot,
)
from citeweave.evaluation.telecom_dataset import SupportGroup
from citeweave.settings import ROOT

SCORER = "6-e4bc-pilot"


def dispatched_calls(row):
    return sum(p.get("dispatch_committed", False) for p in (row or {}).get("provider", ()))


def accepted_text(result):
    if "answer" in result:
        return result["answer"]["text"]
    if result.get("kind") in {"clarification", "evidence_insufficient"}:
        return result["text"]
    raise ValueError("e4bc_accepted_output_kind_unrecognized")


def rebind_groups(groups, old, new):
    """Explicit physical rebind only after exact full-block equality excluding UUID scope."""
    if old.source != new.source or old.parser_revision != new.parser_revision:
        raise ValueError("e4bc_source_identity_drift")
    before = [b.model_dump(mode="json", exclude={"scope"}) for b in old.blocks]
    after = [b.model_dump(mode="json", exclude={"scope"}) for b in new.blocks]
    if before != after:
        raise ValueError("e4bc_source_blocks_changed")
    result = []
    for group in groups:
        alternatives = []
        for alternative in group.alternatives:
            ranges = []
            for r in alternative:
                if r.source_id == old.source.id:
                    if r.canonical_sha256 != old.canonical_sha256:
                        raise ValueError("e4bc_previous_canonical_identity_conflict")
                    r = r.model_copy(update={"canonical_sha256": new.canonical_sha256})
                ranges.append(r)
            alternatives.append(ranges)
        result.append(SupportGroup(group_id=group.group_id, alternatives=alternatives))
    return tuple(result)


def answer_html(plan):
    j = plan.judge_input
    body = "<p>Actual accepted output; AI unit proposal / Human labels PENDING. Read source-first; no expert replies or target verdicts.</p>"
    for title, value in (
        ("Question", j.question),
        ("Actual answer", j.candidate_output),
        ("AI proposed units", json.dumps(plan.units, ensure_ascii=False, indent=2)),
        (
            "Actual generation context / cited membership",
            json.dumps(j.authorized_excerpts, ensure_ascii=False, indent=2),
        ),
    ):
        body += "<h2>" + escape(title) + "</h2><pre>" + escape(value) + "</pre>"
    for source, text in plan.gold_packet.full_source_text.items():
        body += (
            "<details><summary>Source reference "
            + escape(source)
            + "</summary><pre>"
            + escape(text)
            + "</pre></details>"
        )
    return page("E4BC actual answer review", body)


def scores_version(scores):
    return tuple(s.model_copy(update={"revision": SCORER}) for s in scores)


def metric_definitions(scores):
    adapter_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return tuple(
        d.model_copy(update={"implementation_sha256": digest((d.implementation_sha256, adapter_sha))})
        for d in definitions(scores)
    )


class PilotArchive:
    stage_diagnostic = E2Archive.stage_diagnostic

    def rag_scores(self, observation):
        row = self.records.get(observation.task.id)
        result = row["readback"]["accepted"]["result"] if row and row["accepted"] else None
        if result and "answer" not in result:
            from citeweave.evaluation.foundation.core import rule_score

            return (
                rule_score("runtime_accepted", 1, 1, reason="durable_control_result_not_generated_answer"),
                *(
                    rule_score(
                        n,
                        0,
                        0,
                        status="N/A",
                        reason="accepted_control_result_has_no_documentary_generation_pack",
                    )
                    for n in RAG_RULE_NAMES[1:]
                ),
            )
        return E2Archive.rag_scores(self, observation)

    def __init__(self, pilot, prepared):
        self.root = pilot
        self.receipt_manifest = load(pilot / "manifest.json")
        self.dataset = Dataset.model_validate(self.receipt_manifest["dataset"])
        self.tasks = {t.id: t for t in self.dataset.tasks}
        self.packets = {t: ReviewPacket.model_validate(load(prepared / t / "packet.json")) for t in ORDER}
        self.gold = {t: p.proposed_gold for t, p in self.packets.items()}
        self.records = {
            t: load(pilot / ("execution-" + t + ".json"))
            for t in ORDER
            if (pilot / ("execution-" + t + ".json")).exists()
        }
        self.manifest = dict(
            bindings=load(pilot / "bindings.json") if (pilot / "bindings.json").exists() else [],
            groups={t: [g.model_dump(mode="json") for g in p.groups] for t, p in self.packets.items()},
            aspects={t: [a.model_dump(mode="json") for a in p.aspects] for t, p in self.packets.items()},
        )
        self.rebindings = []
        if self.manifest["bindings"]:
            historical = E2Archive(ROOT / ".runtime/evaluation/e2/session-20261010")
            old_bindings = {
                b["source"]["id"]: ProductEvidenceBinding.model_validate(b)
                for b in historical.manifest["bindings"]
            }
            current = {
                b["source"]["id"]: ProductEvidenceBinding.model_validate(b) for b in self.manifest["bindings"]
            }
            for identity, packet in self.packets.items():
                groups = packet.groups
                for source in packet.task.source_ids:
                    groups = rebind_groups(groups, old_bindings[source], current[source])
                if groups != packet.groups:
                    previous = artifact_ref(self.gold[identity])
                    self.gold[identity] = self.gold[identity].model_copy(
                        update={
                            "version": self.gold[identity].version + "-e4bc-bind1",
                            "evidence_refs": tuple(digest(g) for g in groups),
                        }
                    )
                    self.rebindings.append(
                        dict(
                            task=identity,
                            previous_gold=previous.model_dump(mode="json"),
                            current_gold=artifact_ref(self.gold[identity]).model_dump(mode="json"),
                            previous_groups=[g.model_dump(mode="json") for g in packet.groups],
                            current_groups=[g.model_dump(mode="json") for g in groups],
                            invariant="Exact source/parser/full physical blocks and literal offsets unchanged; only new canonical UUID scope",
                        )
                    )
                self.manifest["groups"][identity] = [g.model_dump(mode="json") for g in groups]
        summary = load(pilot / "pilot-summary.json")
        if summary["manifest_sha256"] != digest(self.receipt_manifest) or summary["planned"] != len(ORDER):
            raise ValueError("e4bc_projection_manifest_summary_conflict")
        for task_id, row in self.records.items():
            if row["status"] != "NOT_RUN":
                if (
                    row["task_sha256"] != digest(self.tasks[task_id])
                    or row["dataset_sha256"] != digest(self.dataset)
                    or row["bindings_sha256"] != digest(self.manifest["bindings"])
                ):
                    raise ValueError("e4bc_projection_execution_binding_conflict")
            if row["accepted"] != (row["status"] == "ACCEPTED"):
                raise ValueError("e4bc_projection_acceptance_conflict")

    def observation(self, identity):
        task, row = self.tasks[identity], self.records.get(identity)
        status = row["status"] if row else "NOT_RUN"
        result = row["readback"]["accepted"]["result"] if row and row["accepted"] else None
        return EvaluationInput(
            task=task,
            execution=ArtifactRef(
                id="e4bc-" + identity,
                version="1",
                sha256=digest(row or {"task": digest(task), "status": "NOT_RUN"}),
            ),
            execution_status=status,
            environment=Environment(
                id="e4bc-public-documents",
                version="1",
                kind="RAG",
                source_refs=tuple(
                    ArtifactRef(id=s.id, version=s.version, sha256=s.sha256)
                    for s in self.dataset.sources
                    if s.id in task.source_ids
                ),
                scope=task.source_ids,
                execution_evidence="REAL_E4BC",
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
            if row and status != "NOT_RUN"
            else None,
        )


def proposed_segments(text):
    """Bound sentence candidates, not certified atomic units or semantic labels."""
    items = []
    for match in re.finditer(r"[^\n。！？]+[。！？]?", text):
        quote = match.group().strip()
        if not quote:
            continue
        start = match.start() + len(match.group()) - len(match.group().lstrip())
        end = start + len(quote)
        if text[start:end] != quote:
            raise ValueError("e4bc_claim_offset_conflict")
        items.append(
            dict(
                id=f"c{len(items) + 1:02}", text=quote, output_quote=quote, start_offset=start, end_offset=end
            )
        )
    return items


def current_packet(archive, identity, rubric):
    old = archive.packets[identity]
    bindings = tuple(
        ProductEvidenceBinding.model_validate(b)
        for b in archive.manifest["bindings"]
        if b["source"]["id"] in old.task.source_ids
    )
    resolver = EvidenceResolver(
        bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id, require_ready=False
    )
    return build_packet(
        resolver=resolver,
        task=old.task,
        dataset=artifact_ref(archive.dataset),
        gold=archive.gold[identity],
        groups=tuple(SupportGroup.model_validate(g) for g in archive.manifest["groups"][identity]),
        aspects=old.aspects,
        rubric=artifact_ref(rubric),
        instructions=old.instructions,
        author_id="AI_E4BC",
        answerability="PARTIAL" if identity == "e2-source-ownership" else old.answerability,
        scope_limitations=old.scope_limitations,
        packet_id="e4bc-" + identity,
        **(
            dict(
                previous_gold=artifact_ref(old.proposed_gold),
                revision_reason="Exact physical rebind to new UUID-scoped canonical snapshot; no question/aspect/reference/offset change",
            )
            if archive.gold[identity] != old.proposed_gold
            else {}
        ),
    )


def review_plan(archive, identity, rubric, output, packet):
    row = archive.records[identity]
    result = row["readback"]["accepted"]["result"]
    text = accepted_text(result)
    segments = proposed_segments(text)
    claims = {c["id"]: c["text"] for c in segments}
    old = archive.packets[identity]
    cited = {c["evidence_id"] for c in result.get("answer", {}).get("citations", ())}
    pack = {s["label"]: s for s in result.get("evidence_pack", {}).get("spans", ())}
    originals = {
        s["id"]: s
        for b in archive.manifest["bindings"]
        for s in b["spans"]
        if b["source"]["id"] in old.task.source_ids
    }
    actual_context = (
        json.loads(result["evidence_pack"]["prompt_json"])["evidence"] if "evidence_pack" in result else []
    )
    excerpts = []
    for item in actual_context:
        s = originals[pack[item["label"]]["evidence_id"]]
        if s["quote"] != item["text"]:
            raise ValueError("e4bc_actual_context_quote_conflict")
        excerpts.append(
            dict(
                evidence_id=s["id"],
                document_version_id=s["scope"]["revision_id"],
                block_id=s["block_id"],
                start=s["start_offset"],
                end=s["end_offset"],
                quote=s["quote"],
                cited=s["id"] in cited,
            )
        )
    aspects = {a.aspect_id: a.description for a in old.aspects}
    j = JudgeInput(
        id="e4bc-" + identity,
        task=task_ref(old.task),
        gold=artifact_ref(archive.gold[identity]),
        rubric=artifact_ref(rubric),
        output=ArtifactRef(id=identity + "-text", version="1", sha256=digest(text)),
        evidence=ArtifactRef(id=identity + "-context", version="1", sha256=digest(excerpts)),
        segmentation=ArtifactRef(
            id=identity + "-segmentation", version="1", sha256=digest(dict(claims=claims, aspects=aspects))
        ),
        question=old.task.question,
        candidate_output=text,
        planned_claims=claims,
        planned_aspects=aspects,
        authorized_excerpts=tuple(excerpts),
        answerability_proposal="WITHHELD_FOR_INDEPENDENT_REVIEW",
        prompt=ArtifactRef(id="evaluation-core-judge-prompt", version="1", sha256=digest(JUDGE_PROMPT_TEXT)),
        context_assessment_status="ACTUAL_ACCEPTED_OUTPUT_ACTUAL_PACK"
        if "answer" in result
        else "ACTUAL_ACCEPTED_CONTROL_RESULT_NO_GENERATION_CONTEXT",
    )
    units = {
        n: tuple(claims)
        for n in (
            "claim_correctness",
            "context_support",
            "cited_span_support",
            "faithfulness",
            "source_attribution",
            "unsupported_claims",
        )
    }
    units.update(
        aspect_completeness=tuple(aspects), context_sufficiency=(identity,), refusal_correctness=(identity,)
    )
    if old.task.history_turns:
        units.update(
            {
                n: (identity,)
                for n in (
                    "followup_intent",
                    "entity_provenance",
                    "history_correction",
                    "historical_contamination",
                    "context_carryover",
                    "conversation_success",
                )
            }
        )
    plan = ReviewPlan(
        id="e4bc-" + identity + "-review",
        version="1",
        judge_input=j,
        execution=archive.observation(identity).execution,
        execution_status="ACCEPTED",
        gold_status="PROVISIONAL",
        units=units,
        author_id="AI_E4BC",
        origin="REAL_E4BC",
        gold_packet=packet,
    )
    if output is None:
        return plan
    for name, value in (
        ("review-plan", plan),
        ("human-form", answer_form(plan)),
        ("judge-input", j),
        ("judge-request-blind", blind_judge_request(plan, rubric)),
        (
            "claims",
            dict(
                status="AI_BOUND_SEGMENTATION_PROPOSAL",
                output_sha256=hashlib.sha256(text.encode()).hexdigest(),
                claims=segments,
                dependence_groups={identity: tuple(claims)},
            ),
        ),
    ):
        write(output / (name + "-" + identity + ".json"), value)
    (output / ("answer-review-" + identity + ".html")).write_text(answer_html(plan), encoding="utf8")
    return plan


def project(prepared, pilot, output):
    output = fresh_output(output)
    archive = PilotArchive(pilot, prepared)
    snapshot = WorkspaceSnapshot.model_validate(load(prepared / "workspace.json"))
    universal = scores_version(
        tuple(
            Score(
                metric_id=n,
                revision="1",
                status="MISSING",
                unit="ratio",
                method="HUMAN" if n in SEMANTIC_LAYERS else "RULE",
            )
            for n in (
                *RAG_RULE_NAMES,
                *SEMANTIC_LAYERS,
            )
        )
    )
    rubric = Rubric(
        id="evaluation-e4bc-rubric",
        version="3",
        metric_refs=tuple(artifact_ref(d) for d in metric_definitions(universal)),
        critical_errors=("context_support", "source_attribution"),
        review_policy=core_rubric().review_policy,
    )
    write(output / "rubric-e4bc.json", rubric)
    write(output / "source-rebinding.json", archive.rebindings)
    store = ArtifactStore(output / "scores")
    new_rows = []
    all_defs = {}
    queue = list(snapshot.calibration.blind_queue)
    reports = []
    by_old = {t.id: t for t in snapshot.tasks}
    packets = {}
    if archive.manifest["bindings"]:
        for identity in ORDER:
            packet = current_packet(archive, identity, rubric)
            packets[identity] = packet
            directory = output / identity
            directory.mkdir()
            write(directory / "packet.json", packet)
            write(directory / "decision-template.json", decision_template(packet))
            (directory / "blind.html").write_text(blind_html(packet), encoding="utf8")
            (directory / "proposal.html").write_text(render_packet(packet), encoding="utf8")
    for identity in ORDER:
        observation = archive.observation(identity)
        row = archive.records.get(identity)
        accepted = observation.execution_status == "ACCEPTED"
        plan = review_plan(archive, identity, rubric, output, packets[identity]) if accepted else None
        semantic = (
            semantic_vector(plan)
            if plan
            else tuple(
                Score(
                    metric_id=n,
                    revision="1",
                    status="MISSING",
                    unit="ratio",
                    method="HUMAN",
                    reason="accepted_output_or_actual_human_labels_missing",
                    denominator=len(archive.gold[identity].required_aspects)
                    if n == "aspect_completeness"
                    else None,
                )
                for n in SEMANTIC_LAYERS
            )
        )
        rules = tuple(
            s.model_copy(
                update={"status": "N/A", "reason": "empty_positive_evidence_plan_not_semantic_absence_proof"}
            )
            if accepted and s.denominator == 0 and ("coverage" in s.metric_id or "at_20" in s.metric_id)
            else s
            for s in archive.rag_scores(observation)
        )
        scores = scores_version((*rules, *semantic))
        if plan:
            observation = observation.model_copy(
                update={
                    "materials": {
                        **observation.materials,
                        **{
                            "review_" + name: getattr(plan.judge_input, name)
                            for name in ("output", "evidence", "segmentation")
                        },
                        "review_plan": artifact_ref(plan),
                    }
                }
            )
        write(output / ("input-" + identity + ".json"), observation)
        defs = metric_definitions(scores)
        revision = regrade(
            observation,
            rubric=artifact_ref(rubric),
            definitions=defs,
            evaluator=lambda _: scores,
            identity="e4bc-" + identity,
            version="1",
            reason="Distinct diagnostic; existing finite-range rules and missing semantic labels; new adapter/origin identity",
        )
        save_revision(store, revision)
        for d in defs:
            all_defs[(d.id, d.version)] = d
        diagnostic = archive.stage_diagnostic(identity) if row and row.get("component_traces") else None
        trace = []
        failures = []
        if row and row["status"] not in {"ACCEPTED", "NOT_RUN"}:
            failures.append(
                "EXECUTION_" + row["status"] + "_" + (row.get("error_code") or "UNCLASSIFIED").upper()
            )
        if diagnostic:
            write(output / ("diagnostic-" + identity + ".json"), diagnostic)
            component = row["component_traces"][0]
            for stage in component["stages"]:
                known = diagnostic["stages"][stage["stage"]]
                lost = tuple(
                    g
                    for edge in diagnostic["edges"]
                    if edge["downstream"] == stage["stage"]
                    for g in edge["lost_groups"] or ()
                )
                if lost:
                    failures.append(stage["stage"].upper() + "_FINITE_GROUP_LOSS")
                trace.append(
                    TraceView(
                        stage=stage["stage"],
                        complete=stage["complete"],
                        candidate_count=len(stage["candidates"]),
                        necessary_groups=tuple(known["covered_groups"] or ()),
                        lost_groups=lost,
                        trace_sha256=digest(component),
                    )
                )
        elif row and row["status"] != "NOT_RUN":
            failures.append("EXECUTION_" + row["status"])
            trace.append(
                TraceView(
                    stage="execution:" + (row.get("error_code") or row["status"]),
                    complete=True,
                    candidate_count=0,
                    trace_sha256=digest(row),
                )
            )
        old = by_old[identity]
        costs = [p.get("estimated_yuan") for p in (row or {}).get("provider_durable", {}).get("phases", ())]
        review = (
            AnswerReviewView(
                plan=artifact_ref(plan),
                claims=plan.judge_input.planned_claims,
                dependence_groups={identity: tuple(plan.judge_input.planned_claims)},
                candidate_output=plan.judge_input.candidate_output,
                actual_context=tuple(
                    AnswerEvidenceView.model_validate(e) for e in plan.judge_input.authorized_excerpts
                ),
            )
            if plan
            else None
        )
        view = TaskView(
            id="e4bc-" + identity,
            task=task_ref(observation.task),
            dataset=artifact_ref(archive.dataset),
            experiment=ArtifactRef(
                id=archive.receipt_manifest["id"], version="1", sha256=digest(archive.receipt_manifest)
            ),
            family=old.family,
            kind="RAG",
            question=old.question,
            dimensions=old.dimensions,
            source_clusters=old.source_clusters,
            difficulty=old.difficulty,
            execution_status=observation.execution_status,
            evidence_level="REAL_E4BC",
            gold_status="PROVISIONAL",
            output_available=accepted,
            execution=observation.execution if row and row["status"] != "NOT_RUN" else None,
            score_revision=artifact_ref(revision),
            rubric=artifact_ref(rubric),
            score_gold=observation.gold,
            gold=observation.gold,
            scores=revision.scores,
            failure_categories=tuple(failures),
            trace=tuple(trace),
            evidence=tuple(
                EvidenceView(
                    source_id=b["source"]["id"],
                    source_version=b["source"]["version"],
                    document_version_id=e.document_version_id,
                    block_id=e.block_id,
                    start=e.start,
                    end=e.end,
                    sha256=hashlib.sha256(e.quote.encode()).hexdigest(),
                )
                for e in (review.actual_context if review else ())
                for b in archive.manifest["bindings"]
                if b["document_version_id"] == e.document_version_id
            ),
            elapsed_ms=(row or {}).get("elapsed_ms"),
            provider_calls=dispatched_calls(row) if row and row["status"] != "NOT_RUN" else None,
            estimated_cny=sum(float(c) for c in costs)
            if costs and all(c is not None for c in costs)
            else None,
            expert_review=old.expert_review,
            answer_review=review,
        )
        new_rows.append(view)
        if plan:
            queue.append(view.id)
        if failures and row:
            feedback = FeedbackCase(
                id="e4bc-" + identity,
                version="1",
                failure_execution=observation.execution,
                trace_refs=(observation.trace,),
                diagnosis=" / ".join(failures),
                hypothesis="Inspect the earliest observed loss/rejection; semantic failure requires Human labels",
                falsifier="Independent replay of saved exact receipt/ranges showing no observed loss; no provider retry",
                regression_case=ArtifactRef(
                    id="immutable-receipt-regression", version="1", sha256=digest(row)
                ),
                verification="HYPOTHESIS_ONLY",
            )
            write(output / ("feedback-" + identity + ".json"), feedback)
        reports.append(
            dict(
                id=view.id,
                status=view.execution_status,
                output_available=accepted,
                result_kind=row["readback"]["accepted"]["result"]["kind"] if accepted else None,
                error_code=(row or {}).get("error_code"),
                failures=failures,
                score=artifact_ref(revision).model_dump(mode="json"),
            )
        )
    summary = load(pilot / "pilot-summary.json")
    stop = summary["stop"]
    if not stop and (pilot / "failure.json").exists():
        stop = load(pilot / "failure.json")["error_code"]
    budget = summary["budget"] or {}
    estimates = [v.estimated_cny for v in new_rows if v.provider_calls]
    counts = Counter(v.execution_status for v in new_rows)
    if any(summary[k] != counts.get(k.upper(), 0) for k in ("accepted", "unknown", "not_run")):
        raise ValueError("e4bc_projection_execution_denominator_conflict")
    campaign = CampaignView(
        id=archive.receipt_manifest["id"],
        manifest=ArtifactRef(
            id=archive.receipt_manifest["id"], version="1", sha256=digest(archive.receipt_manifest)
        ),
        status="PILOT_STOPPED" if stop else "PILOT_EXECUTION_COMPLETE",
        planned=9,
        accepted=summary["accepted"],
        unknown=summary["unknown"],
        failed=summary["failed"],
        not_run=summary["not_run"],
        provider_calls=sum(dispatched_calls(r) for r in archive.records.values()),
        estimated_cny=sum(estimates) if estimates and all(c is not None for c in estimates) else None,
        reserved_cny=float(budget.get("reserved_yuan", 0)),
        blocks=(stop,) if stop else (),
    )
    data = snapshot.model_dump(mode="json")
    data.update(
        version="2",
        tasks=[t.model_dump(mode="json") for t in (*snapshot.tasks, *new_rows)],
        campaigns=[campaign.model_dump(mode="json")],
        metrics=[d.model_dump(mode="json") for d in (*snapshot.metrics, *all_defs.values())],
    )
    data["comparisons"].append(
        ComparisonView(
            id="e4bc-versus-historical-e2-identity-only",
            baseline=snapshot.experiment,
            candidate=campaign.manifest,
            planned=9,
            common=sum(
                by_old[t.task.id].execution_status != "NOT_RUN" and t.execution_status != "NOT_RUN"
                for t in new_rows
            ),
            compatible=0,
            measured_pairs=0,
            reason="Distinct execution and scoring definitions; no semantic labels; no quality delta or winner",
        ).model_dump(mode="json")
    )
    data["calibration"]["blind_queue"] = queue
    # Populate the retained E2 Accepted review with its actual text/context too.
    old_plan = ReviewPlan.model_validate(load(prepared / "review-plan-actual.json"))
    for t in data["tasks"]:
        if t["expert_review"]:
            original_id = t["task"]["id"]
            t["expert_review"]["reference_answer"] = archive.gold[original_id].reference
        if t["id"] == "e2-normative-must":
            t["answer_review"]["candidate_output"] = old_plan.judge_input.candidate_output
            t["answer_review"]["actual_context"] = [
                AnswerEvidenceView.model_validate(e).model_dump(mode="json")
                for e in old_plan.judge_input.authorized_excerpts
            ]
    final = WorkspaceSnapshot.model_validate(data)
    write(output / "workspace.json", final)
    write(
        output / "report.json",
        dict(
            campaign=campaign.model_dump(mode="json"),
            tasks=reports,
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            semantic="NOT_MEASURED",
            independent_confirmation="PENDING",
            physical_dispatch_calls=campaign.provider_calls,
            budget_reserved_calls=budget.get("rag_calls", 0),
            projection_sha256=digest(final),
        ),
    )
    write(
        output / "queue.json",
        dict(
            plans=[
                dict(task=v.id, plan=v.answer_review.plan.model_dump(mode="json"))
                for v in new_rows
                if v.answer_review
            ],
            gold_pending=9,
            assessments_imported=0,
            packets=[
                dict(
                    task=identity,
                    packet=ArtifactRef(
                        id=packet.id, version=packet.revision, sha256=digest(packet)
                    ).model_dump(mode="json"),
                )
                for identity, packet in packets.items()
            ],
        ),
    )
    body = "<p>Development Diagnostic · Human Gold0 / Human Assessment0 / Judge0 · scientific certification PENDING.</p>"
    body += "<p><a href='report.json'>Execution/report</a> · <a href='workspace.json'>Authenticated workspace projection</a> · <a href='queue.json'>Exact review queue</a></p>"
    for identity in ORDER:
        body += "<article><h2>" + escape(identity) + "</h2>"
        if identity in packets:
            body += f"<a href='{identity}/blind.html'>Source-first independent notes</a> · <a href='{identity}/proposal.html'>Gold proposal</a> · <a href='{identity}/decision-template.json'>Bound empty Gold decision</a>"
        row = archive.records.get(identity)
        body += "<p>Execution: " + escape(row["status"] if row else "NOT_RUN") + "</p>"
        if row and row["accepted"]:
            body += f"<a href='answer-review-{identity}.html'>Actual output review</a> · <a href='human-form-{identity}.json'>Bound empty assessment</a> · <a href='judge-request-blind-{identity}.json'>Blind Judge input — NOT_RUN</a>"
        body += "</article>"
    (output / "owner-review.html").write_text(page("E4BC final source/output review", body), encoding="utf8")
    print(
        {
            "projected": 9,
            "accepted": campaign.accepted,
            "unknown": campaign.unknown,
            "not_run": campaign.not_run,
            "human": 0,
            "judge": 0,
        }
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepared", type=Path, required=True)
    p.add_argument("--pilot", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    project(a.prepared, a.pilot, a.output)
