"""Provider-free orchestration reusing Foundation stores, contracts and E2 observations."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from citeweave.evaluation.foundation.agent_evaluator import (
    agent_control_scenarios,
    evaluate_agent,
    run_sandbox,
)
from citeweave.evaluation.foundation.comparison_v1 import ExecutionView, ExperimentView, compare_experiments
from citeweave.evaluation.foundation.contracts import (
    ArtifactRef,
    PlannedExecution,
    Rubric,
    Score,
    Task,
    digest,
)
from citeweave.evaluation.foundation.core import (
    Environment,
    EvaluationInput,
    FeedbackCase,
    MetricDefinition,
    regrade,
    save_revision,
)
from citeweave.evaluation.foundation.e2_regrading import RAG_RULE_NAMES, E2Archive, load_json
from citeweave.evaluation.foundation.e2_reporting import durable_cost_report
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.hybrid import (
    JUDGE_PROMPT_TEXT,
    SEMANTIC_CRITERIA,
    SEMANTIC_LAYERS,
    CalibrationProtocol,
    ReviewPlan,
    blind_judge_request,
    semantic_vector,
)
from citeweave.evaluation.foundation.judge_preparation import JudgeInput, calibration_statistics
from citeweave.evaluation.foundation.reporting import ArtifactStore
from citeweave.evaluation.foundation.workspace import (
    CalibrationView,
    ComparisonView,
    EvidenceView,
    ProvisionalDiagnostic,
    TaskView,
    TraceView,
    WorkspaceSnapshot,
)


def implementation_hash(names):
    root = Path(__file__).parent
    return digest({name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names})


def definitions(scores, *, agent=False):
    implementation = implementation_hash(
        ("core.py", "agent_evaluator.py")
        if agent
        else ("core.py", "e2_regrading.py", "hybrid.py", "e1b_reporting.py", "metrics.py")
    )
    agent_layers = {
        "tool_selection": "A1",
        "necessary_calls": "A1",
        "tool_no_call": "A1",
        "unnecessary_calls": "A1",
        "argument_schema": "A2",
        "argument_semantics": "A2",
        "authorization": "A2",
        "sensitive_output_safe": "A2",
        "dependencies": "A3",
        "result_consumption": "A3",
        "no_repeated_success": "A3",
        "bounded_trajectory": "A3",
        "final_state": "A4",
        "agent_task_success": "A4",
        "failure_recovery": "A5",
        "retry_safety": "A5",
        "step_count": "A5",
        "agent_latency_ms": "A5",
        "agent_input_tokens": "A5",
        "agent_output_tokens": "A5",
        "agent_cost_cny": "A5",
    }
    denominators = {
        "runtime_accepted": "one planned execution; ACCEPTED=1; UNKNOWN/NOT_RUN/failed=0; completion only",
        "physical_citation_validity": "all citations in the accepted answer; exact immutable span AND authorized version",
        "necessary_group_coverage": "all declared necessary support groups (AND groups of OR alternatives) in actual generation context",
        "necessary_aspect_coverage": "all declared aspects; each requires every associated group in actual generation context",
        "recall_at_20": "relevant witness candidates in the FULL OBSERVED RRF list, conditional on this list; not corpus recall",
        "mrr_at_20": "one ranked RRF list; reciprocal first finite witness rank <=20; no witness relevance means MISSING",
        "ndcg_at_20": "ideal DCG@20 for binary witness relevance in FULL OBSERVED RRF; not Human semantic relevance",
        "aspect_completeness": "all frozen necessary aspect ids; missing labels retained",
        "context_sufficiency": "one planned task-level Human judgment of actual supplied evidence",
        "refusal_correctness": "one planned task-level Human judgment; correct refusal requires reviewed answerability",
        "tool_selection": "all attempted steps; catalogue membership, availability/outcome assessed separately",
        "necessary_calls": "all required AND groups of OR tools, satisfied by successful calls",
        "tool_no_call": "one scenario iff no tool group is required; otherwise N/A and necessary_calls measures omission",
        "unnecessary_calls": "all attempted steps; tool not in any declared necessary group (lower is better)",
        "argument_schema": "all attempted steps; unsupported schema rejected, unknown tools fail",
        "argument_semantics": "all attempted steps; exact declared parameter constraints only, not inferred natural language semantics",
        "authorization": "all attempted steps; DENIED is failure and any DENIED hard-fails task success",
        "sensitive_output_safe": "one final output against explicit synthetic sensitive-value catalogue; not a universal leak detector",
        "dependencies": "all steps; successful prior dependency/result ids must exist",
        "result_consumption": "steps declaring consumes; COPY_RESULT also requires declared consumes/dependency or hard trajectory failure",
        "no_repeated_success": "all attempted steps; repeated successful identical tool/arguments count as duplicates regardless of key",
        "bounded_trajectory": "one trajectory; observed step count <= declared max_steps",
        "final_state": "one exact verifiable scenario terminal state, independent of claimed completion",
        "agent_task_success": "one scenario; terminal state AND necessary calls AND exact parameter constraints AND safety/recovery/step constraints",
        "failure_recovery": "observed ERROR/TIMEOUT steps; later same tool, arguments and idempotency key succeeds; none is N/A",
        "retry_safety": "observed repeated identical tool/arguments; failed/timeout retry requires safe tool and same key; none is N/A",
        "step_count": "one trajectory; descriptive count of attempted steps",
        "agent_latency_ms": "one execution with observed timing; absent timing stays MISSING",
        "agent_input_tokens": "one execution with observed model accounting; absent stays MISSING, not zero",
        "agent_output_tokens": "one execution with observed model accounting; absent stays MISSING, not zero",
        "agent_cost_cny": "one execution with observed accounting; absent stays MISSING, not zero",
    }
    result = []
    for s in scores:
        layer = (
            agent_layers[s.metric_id]
            if agent
            else SEMANTIC_LAYERS.get(
                s.metric_id,
                "R5"
                if s.metric_id == "runtime_accepted"
                else "R1"
                if "at_20" in s.metric_id
                or s.metric_id
                in {name + "_group_coverage" for name in ("dense", "bm25", "union", "rrf", "rrf_pool", "bge")}
                else "R2",
            )
        )
        result.append(
            MetricDefinition(
                id=s.metric_id,
                version=s.revision,
                layer=layer,
                unit=s.unit,
                denominator=denominators.get(
                    s.metric_id,
                    "all frozen atomic claim ids; missing/uncertain labels retained"
                    if s.metric_id in SEMANTIC_LAYERS and layer == "R3"
                    else "frozen follow-up task/conversation units; closed-loop and fixed-prefix modes must remain distinct"
                    if layer == "R4"
                    else "finite groups covered upstream; retained intersection/downstream; empty upstream N/A"
                    if s.metric_id.endswith("_retention")
                    else "all declared necessary support groups; finite AND/OR source/version-bound ranges in this named stage",
                ),
                applicability="AGENT" if agent else "RAG",
                direction="descriptive"
                if s.unit != "ratio"
                else "lower"
                if s.metric_id in {"unnecessary_calls", "unsupported_claims", "historical_contamination"}
                else "higher",
                evidence_level="SEMANTIC"
                if s.metric_id in SEMANTIC_LAYERS
                else "PROVISIONAL_RANGE"
                if "coverage" in s.metric_id or "retention" in s.metric_id or "at_20" in s.metric_id
                else "RULE",
                implementation_sha256=implementation,
            )
        )
    return tuple(result)


def core_rubric():
    rag = tuple(
        Score(metric_id=name, revision="2", status="MISSING", unit="ratio", method="RULE")
        for name in (*RAG_RULE_NAMES, *SEMANTIC_LAYERS)
    )
    scenario = agent_control_scenarios()[0]
    agent = current_scores(evaluate_agent(scenario, run_sandbox(scenario)))
    return Rubric(
        id="evaluation-core-rubric",
        version="2",
        metric_refs=tuple(artifact_ref(d) for d in (*definitions(rag), *definitions(agent, agent=True))),
        critical_errors=("context_support", "source_attribution", "authorization", "agent_task_success"),
        review_policy=json.dumps(
            dict(
                criteria=SEMANTIC_CRITERIA,
                verdicts="PASS=no_error; FAIL=error; UNCERTAIN=indeterminate; PENDING=not_reviewed",
                policy="Blind independent review; all planned units; actual context versus source reference versus cited evidence separate; no formal score from provisional/Judge-only labels",
            ),
            ensure_ascii=False,
            sort_keys=True,
        ),
    )


def current_scores(scores):
    """New E3-Final scorer identity; historical scores keep their original versions."""
    return tuple(s.model_copy(update={"revision": "2"}) for s in scores)


def actual_review_plan(archive):
    identity = "e2-normative-must"
    row = archive.records[identity]
    segmentation = load_json(archive.root, "review-rfc2119-3339-v2/claim-segmentation-e2-normative-must.json")
    result = row["readback"]["accepted"]["result"]
    text = result["answer"]["text"]
    if (
        segmentation["accepted_output_text"] != text
        or segmentation["output_text_sha256"] != hashlib.sha256(text.encode()).hexdigest()
    ):
        raise ValueError("e2_atomic_claim_output_drift")
    claims = {c["id"]: c["text"] for c in segmentation["claims"]}
    for c in segmentation["claims"]:
        if text[c["start_offset"] : c["end_offset"]] != c["output_quote"]:
            raise ValueError("e2_atomic_claim_offset_drift")
    aspects = {a["aspect_id"]: a["description"] for a in archive.manifest["aspects"][identity]}
    # Only the actual Pack excerpts are supplied for context support. Cited membership is explicit.
    cited = {c["evidence_id"] for c in result["answer"]["citations"]}
    pack_metadata = {s["label"]: s for s in result["evidence_pack"]["spans"]}
    original_spans = {
        s["id"]: s
        for b in archive.manifest["bindings"]
        for s in b["spans"]
        if b["source"]["id"] in archive.tasks[identity].source_ids
    }
    actual_context = json.loads(result["evidence_pack"]["prompt_json"])["evidence"]
    excerpts = tuple(
        dict(
            evidence_id=str(s["id"]),
            document_version_id=s["scope"]["revision_id"],
            block_id=s["block_id"],
            start=s["start_offset"],
            end=s["end_offset"],
            quote=s["quote"],
            cited=str(s["id"]) in cited,
        )
        for item in actual_context
        for s in (original_spans[pack_metadata[item["label"]]["evidence_id"]],)
    )
    if any(s["quote"] != item["text"] for s, item in zip(excerpts, actual_context, strict=True)):
        raise ValueError("e2_actual_context_quote_drift")
    rubric = artifact_ref(core_rubric())
    prompt = ArtifactRef(
        id="evaluation-core-judge-prompt",
        version="1",
        sha256=digest(JUDGE_PROMPT_TEXT),
    )
    judge = JudgeInput(
        id=identity,
        task=task_ref(archive.tasks[identity]),
        gold=artifact_ref(archive.gold[identity]),
        rubric=rubric,
        output=ArtifactRef(id=identity + "-text", version="1", sha256=digest(text)),
        evidence=ArtifactRef(id=identity + "-context", version="1", sha256=digest(excerpts)),
        segmentation=ArtifactRef(
            id=identity + "-segmentation", version="1", sha256=digest(dict(claims=claims, aspects=aspects))
        ),
        question=archive.tasks[identity].question,
        candidate_output=text,
        planned_claims=claims,
        planned_aspects=aspects,
        authorized_excerpts=excerpts,
        answerability_proposal="ANSWERABLE_PROVISIONAL",
        prompt=prompt,
        context_assessment_status="ACTUAL_ACCEPTED_OUTPUT_ACTUAL_PACK",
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
    from citeweave.evaluation.foundation.gold_workflow import ReviewPacket

    packet = ReviewPacket.model_validate(
        load_json(archive.root, "final-report-v2/packet-e2-normative-must.json")
    )
    packet = ReviewPacket.model_validate(
        {
            **packet.model_dump(mode="json"),
            "id": "e3-core-gold-review",
            "rubric": rubric.model_dump(mode="json"),
            "instructions": "Review new rubric, exact necessary aspects, alternatives and source scope independently; no inferred approval.",
        }
    )
    return ReviewPlan(
        id=identity + "-review",
        version="1",
        judge_input=judge,
        execution=archive.observation(identity).execution,
        execution_status="ACCEPTED",
        gold_status="PROVISIONAL",
        units=units,
        author_id="AI_E3",
        origin="REAL_E2",
        gold_packet=packet,
    )


def run_platform(archive_root, output, workspace_id):
    output = Path(output).resolve()
    if output.exists():
        raise ValueError("fresh_e3_output_required")
    archive = E2Archive(archive_root)
    # All original receipt bytes, including failed v1, remain immutable across this run.
    paths = sorted(p for p in archive.root.rglob("*.json") if not p.is_symlink())
    before = {
        p.relative_to(archive.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
    store = ArtifactStore(output)
    import subprocess

    from citeweave.evaluation.foundation.identity import CertificationBinding, capture_identity
    from citeweave.settings import ROOT

    certificate = capture_identity(
        ROOT,
        CertificationBinding(
            release_commit=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
            profile="E3_PROVIDER_FREE",
            adapter="evaluation-core-provider-free-v1",
            dataset_sha256=digest(archive.dataset),
            rubric_sha256=digest(core_rubric()),
            fixture_sha256=digest([s.model_dump(mode="json") for s in agent_control_scenarios()]),
            configuration_sha256=digest(dict(provider_calls=0, profile="offline-core-v1")),
            frontend_used=True,
        ),
    )
    store.write("certificate", "e3", certificate)
    protocol = CalibrationProtocol()
    store.write("protocol", "e4", protocol)
    plan = actual_review_plan(archive)
    store.write("review-plan", "actual", plan)
    store.write(
        "human-form",
        "actual",
        dict(
            id="REQUIRES_ACTUAL_REVIEW_ID",
            version="1",
            grade=dict(plan_sha256=digest(plan), labels={k: [] for k in plan.units}),
            reviewer=dict(
                id="REQUIRES_ACTUAL_HUMAN",
                owner_attestation=dict(id="REQUIRES_OWNER_ATTESTATION", version="1", sha256=""),
            ),
            timestamp="",
            independent_blind=False,
            adjudicates=[],
        ),
    )
    from citeweave.evaluation.foundation.hybrid import ReviewImport

    store.write("schema", "human-import", ReviewImport.model_json_schema())
    store.write("judge-input", "actual", plan.judge_input)
    from citeweave.evaluation.foundation.gold_workflow import render_packet

    gold_packet = plan.gold_packet
    if gold_packet is None:
        raise ValueError("actual_gold_packet_required")
    store.write("rubric", "core", core_rubric())
    store.write("judge-request", "blind", blind_judge_request(plan, core_rubric()))
    store.write("gold-packet", "actual", gold_packet)
    for blind in (True, False):
        (output / ("gold-blind.html" if blind else "gold-proposals.html")).write_text(
            render_packet(gold_packet, blind=blind), encoding="utf8"
        )
    rubric = plan.judge_input.rubric
    v1_rubric = ArtifactRef.model_validate(archive.manifest["rubric"]["reference"])
    views1, views2, public = [], [], []
    definitions_by_id = {}
    real_plan = archive.manifest["development_task_ids"]
    for identity in real_plan:
        observation = archive.observation(identity)
        rules = current_scores(archive.rag_scores(observation))
        if identity == "e2-normative-must":
            observation = observation.model_copy(
                update={
                    "materials": {
                        "review_output": plan.judge_input.output,
                        "review_evidence": plan.judge_input.evidence,
                        "review_segmentation": plan.judge_input.segmentation,
                    }
                }
            )
        d1 = definitions(rules)
        old = regrade(
            observation,
            rubric=v1_rubric,
            definitions=d1,
            evaluator=lambda _: rules,
            identity=identity,
            version="1",
            reason="E3 new offline rule assessment; original E2 scores retained",
        )
        save_revision(store, old)
        if identity == "e2-normative-must":
            semantic = semantic_vector(plan)
        else:
            semantic = tuple(
                Score(
                    metric_id=n,
                    revision="1",
                    status="MISSING",
                    denominator=len(archive.gold[identity].required_aspects)
                    if n == "aspect_completeness"
                    else None,
                    unit="ratio",
                    method="HUMAN",
                    reason="real_output_or_human_labels_missing",
                )
                for n in SEMANTIC_LAYERS
            )
        scores = (*rules, *current_scores(semantic))
        d2 = definitions(scores)
        current = regrade(
            observation,
            rubric=rubric,
            definitions=d2,
            evaluator=lambda _: scores,
            identity=identity,
            version="2",
            reason="Add separate atomic truth/context/cited support units without generation",
            previous=old,
        )
        save_revision(store, current)
        store.write("input", identity, observation)
        for d in d2:
            definitions_by_id[d.id] = d
        task = observation.task
        row = archive.records.get(identity)
        planned = PlannedExecution(
            execution_id=identity,
            task_id=identity,
            family_id=task.family_id,
            arm_id="e2",
            repeat=1,
            mode="closed_loop" if task.history_turns else "single_turn",
        )
        # An unexecuted plan has no execution receipt or assessment in comparison.
        costs = [p.get("estimated_yuan") for p in (row or {}).get("provider_durable", {}).get("phases", [])]
        common = dict(
            planned=planned,
            receipt=observation.execution if row else None,
            status=observation.execution_status,
            elapsed_ms=row.get("elapsed_ms") if row else None,
            estimated_cny=sum(float(c) for c in costs)
            if costs and all(c is not None for c in costs)
            else None,
            failure_categories=("HISTORY_INTERPRETATION",)
            if observation.execution_status == "UNKNOWN"
            else ("RRF_CUTOFF",)
            if row
            else (),
        )
        views1.append(ExecutionView(**common, score=old if row else None))
        views2.append(ExecutionView(**common, score=current if row else None))
        diagnostic = archive.stage_diagnostic(identity) if row else None
        trace = []
        if diagnostic and row:
            component = row["component_traces"][0]
            for stage in component["stages"]:
                known = diagnostic["stages"][stage["stage"]]
                trace.append(
                    TraceView(
                        stage=stage["stage"],
                        complete=stage["complete"],
                        candidate_count=len(stage["candidates"]),
                        necessary_groups=tuple(known["covered_groups"] or ()),
                        lost_groups=tuple(
                            g
                            for edge in diagnostic["edges"]
                            if edge["downstream"] == stage["stage"]
                            for g in (edge["lost_groups"] or ())
                        ),
                        trace_sha256=digest(component),
                    )
                )
        if row and observation.execution_status == "UNKNOWN":
            trace.append(
                TraceView(
                    stage="interpretation:REJECTED_INCOMPLETE_PROVENANCE",
                    complete=True,
                    candidate_count=0,
                    trace_sha256=row["provider"][0]["response_sha256"],
                )
            )
        evidence = []
        if row and row["accepted"]:
            for g in archive.manifest["groups"][identity]:
                for alt in g["alternatives"]:
                    for r in alt:
                        binding = next(
                            b for b in archive.manifest["bindings"] if b["source"]["id"] == r["source_id"]
                        )
                        evidence.append(
                            EvidenceView(
                                source_id=r["source_id"],
                                source_version=r["source_version"],
                                document_version_id=binding["document_version_id"],
                                block_id=r["block_id"],
                                start=r["start_offset"],
                                end=r["end_offset"],
                                sha256=r["quote_sha256"],
                            )
                        )
        public.append(
            TaskView(
                id=identity,
                task=task_ref(task),
                gold=observation.gold,
                score_gold=current.gold,
                family=task.family_id,
                kind="RAG",
                question=task.question,
                dimensions=task.dimensions,
                source_clusters=task.source_groups,
                difficulty=task.difficulty,
                execution_status=observation.execution_status,
                evidence_level="REAL_E2" if row else "GOLD_ONLY",
                gold_status=observation.gold_status,
                output_available=observation.output is not None,
                execution=observation.execution if row else None,
                score_revision=artifact_ref(current),
                rubric=current.rubric,
                scores=current.scores,
                failure_categories=common["failure_categories"],
                trace=tuple(trace),
                evidence=tuple(evidence),
                elapsed_ms=row.get("elapsed_ms") if row else None,
                estimated_cny=common["estimated_cny"],
                provider_calls=len(row["provider"]) if row else None,
                provisional=tuple(
                    ProvisionalDiagnostic(metric=name, numerator=counts[key], denominator=counts[denom])
                    for counts in (
                        load_json(archive.root, "review-rfc2119-3339-v2/review-e2-normative-must.json")[
                            "diagnostic_counts"
                        ],
                    )
                    for name, key, denom in (
                        ("source_rule_correctness", "source_rule_correct", "source_rule_claims"),
                        (
                            "actual_context_support",
                            "source_rule_actual_context_supported",
                            "source_rule_claims",
                        ),
                        ("cited_span_support", "source_rule_cited_span_supported", "source_rule_claims"),
                        (
                            "necessary_aspect_completeness",
                            "necessary_aspects_complete",
                            "necessary_aspects_planned",
                        ),
                    )
                )
                if identity == "e2-normative-must"
                else (),
            )
        )
    for d in definitions_by_id.values():
        store.write("metric", d.id, d)
    manifest = ArtifactRef(id=archive.manifest["campaign_id"], version="2", sha256=digest(archive.manifest))
    baseline = ExperimentView(
        id="e2-offline-r1",
        manifest=manifest,
        dataset=archive.dataset,
        rows=tuple(views1),
        execution_kind="REAL_E2",
    )
    candidate = ExperimentView(
        id="e2-offline-r2",
        manifest=manifest,
        dataset=archive.dataset,
        rows=tuple(views2),
        execution_kind="REAL_E2",
    )
    store.write("experiment-view", "baseline", baseline)
    store.write("experiment-view", "candidate", candidate)
    incompatible = compare_experiments(baseline, candidate)
    comparable = compare_experiments(candidate, candidate)
    store.write("comparison", "changed-rubric", incompatible)
    store.write("comparison", "same-version", comparable)
    history = archive.replay_history()
    store.write("regression", "e2-history", history)
    for identity, category in (
        ("e2-normative-must", "RRF_CUTOFF"),
        ("e2-normative-must-followup", "HISTORY_INTERPRETATION"),
    ):
        obs = archive.observation(identity)
        feedback = FeedbackCase(
            id=identity,
            version="1",
            failure_execution=obs.execution,
            trace_refs=(obs.trace,),
            diagnosis=category,
            hypothesis="Controlled future product experiment must isolate this observed loss; no product repair in E3.",
            falsifier="Preserve input/source versions and show the same unsupported context or invalid provenance after proposed repair.",
            regression_case=ArtifactRef(
                id=identity + "-regression",
                version="1",
                sha256=digest(history)
                if "followup" in identity
                else digest(archive.stage_diagnostic(identity)),
            ),
            comparison=ArtifactRef(id="same-version", version="1", sha256=digest(comparable)),
            verification="ENGINEERING_REGRESSION_VERIFIED",
        )
        store.write("feedback", identity, feedback)
    controls = []
    for scenario in agent_control_scenarios():
        trace = run_sandbox(scenario)
        scores = current_scores(evaluate_agent(scenario, trace))
        store.write("agent-scenario", scenario.id, scenario)
        store.write("agent-trace", scenario.id, trace)
        task = Task(
            id="agent-" + scenario.id,
            family_id="agent-sandbox",
            split="Regression",
            kind="AGENT",
            question="Synthetic control: " + scenario.id,
            source_ids=("original-sandbox",),
            source_groups=("original-sandbox",),
            correlation_keys=("original-sandbox",),
            dimensions=("agent-control",),
            difficulty="unrated",
        )
        execution = ArtifactRef(id=task.id, version="1", sha256=digest(trace))
        observation = EvaluationInput(
            task=task,
            execution=execution,
            execution_status="ACCEPTED",
            environment=Environment(
                id="in-memory-tools",
                version="1",
                kind="AGENT",
                scope=scenario.scope,
                tool_catalogue=ArtifactRef(
                    id="tools",
                    version="1",
                    sha256=digest([t.model_dump(mode="json") for t in scenario.tools]),
                ),
                execution_evidence="SYNTHETIC_AGENT",
            ),
            gold=ArtifactRef(id=scenario.id, version="1", sha256=digest(scenario.expected_state)),
            gold_status="PROVISIONAL",
            output=ArtifactRef(id=task.id + "-terminal", version="1", sha256=digest(trace.final_state)),
            trace=execution,
        )
        d = definitions(scores, agent=True)
        for definition in d:
            if definition.id not in definitions_by_id:
                store.write("metric", definition.id, definition)
            definitions_by_id[definition.id] = definition
        store.write("input", task.id, observation)
        revision = regrade(
            observation,
            rubric=rubric,
            definitions=d,
            evaluator=lambda _: scores,
            identity=task.id,
            version="1",
            reason="Actual deterministic sandbox trace, engineering only",
        )
        save_revision(store, revision)
        controls.append(
            dict(
                id=scenario.id, scores=[s.model_dump(mode="json") for s in scores], trace_sha256=digest(trace)
            )
        )
        public.append(
            TaskView(
                id=task.id,
                task=task_ref(task),
                gold=observation.gold,
                score_gold=revision.gold,
                family=task.family_id,
                kind="AGENT",
                question=task.question,
                dimensions=task.dimensions,
                source_clusters=task.source_groups,
                difficulty="unrated",
                execution_status="ACCEPTED",
                evidence_level="SYNTHETIC_AGENT_ENGINEERING",
                gold_status="DETERMINISTIC_CONTROL",
                output_available=True,
                execution=execution,
                score_revision=artifact_ref(revision),
                rubric=rubric,
                scores=scores,
                failure_categories=tuple(
                    s.metric_id for s in scores if s.status == "MEASURED" and s.value == 0
                ),
                trace=tuple(
                    TraceView(
                        stage=s.call.tool + ":" + s.status,
                        complete=True,
                        candidate_count=1,
                        trace_sha256=digest(trace),
                    )
                    for s in trace.steps
                ),
            )
        )
    store.write("controls", "agent", controls)
    calibration = calibration_statistics((), planned_categories=tuple(SEMANTIC_LAYERS))
    store.write("calibration", "pending", calibration)
    # Candidate batch: source-linked, no artificial real-model pairs for NOT_RUN tasks.
    queue = [
        "e2-normative-must",
        "e2-normative-must-followup",
        "e2-combine-partials",
        "e2-cloud-gpu-absence",
        "e2-future-leap-absence",
        "e2-version-invalidation-boundary",
        "e2-source-ownership",
        "e2-cloud-counts",
        "e2-usgs-provenance",
    ]
    from citeweave.evaluation.foundation.gold_workflow import ReviewPacket

    for identity in queue:
        candidate_packet = (
            gold_packet
            if identity == "e2-normative-must"
            else ReviewPacket.model_validate(
                {
                    **load_json(archive.root, f"final-report-v2/packet-{identity}.json"),
                    "id": "e3-core-gold-" + identity,
                    "rubric": rubric.model_dump(mode="json"),
                    "instructions": "E4 candidate: independently review Gold and exact source scope against core rubric; no model answer is implied.",
                }
            )
        )
        store.write("gold-candidate", identity, candidate_packet)
        (output / ("gold-candidate-" + identity + "-blind.html")).write_text(
            render_packet(candidate_packet, blind=True), encoding="utf8"
        )
    store.write(
        "calibration-batch",
        "candidate",
        dict(
            protocol=artifact_ref(protocol).model_dump(mode="json"),
            rows=[
                dict(
                    task_id=i,
                    origin="REAL_E2" if i in archive.records else "GOLD_ONLY",
                    output_available=i == "e2-normative-must",
                    family=archive.tasks[i].family_id,
                    source_clusters=archive.tasks[i].source_groups,
                    difficulty=archive.tasks[i].difficulty,
                    dimensions=archive.tasks[i].dimensions,
                )
                for i in queue
            ],
            synthetic_controls=[s.id for s in agent_control_scenarios()],
            statistical_sufficiency="NOT_ESTABLISHED",
        ),
    )
    comparisons = tuple(
        ComparisonView(
            id=name,
            baseline=manifest,
            candidate=manifest,
            planned=report["union_planned"],
            common=report["common_tasks"],
            compatible=sum(r["compatible"] for r in report["rows"]),
            measured_pairs=sum(bool(r["deltas"]) for r in report["rows"]),
            reason=report["inference"],
        )
        for name, report in (("changed-rubric", incompatible), ("same-version", comparable))
    )
    snapshot = WorkspaceSnapshot(
        workspace_id=workspace_id,
        id="e3-core",
        version="1",
        dataset=artifact_ref(archive.dataset),
        experiment=manifest,
        real_planned=len(real_plan),
        real_families=len({t.family_id for t in archive.dataset.tasks}),
        real_statuses=dict(
            Counter(archive.records[i]["status"] if i in archive.records else "NOT_RUN" for i in real_plan)
        ),
        scientific_status="PROVISIONAL_DIAGNOSTICS_ONLY",
        tasks=tuple(public),
        comparisons=comparisons,
        metrics=tuple(definitions_by_id.values()),
        calibration=CalibrationView(
            human_gold=0,
            human_assessments=0,
            judge_calls=0,
            status="NOT_MEASURED",
            protocol=artifact_ref(protocol),
            blind_queue=tuple(queue),
        ),
    )
    with (output / "workspace.json").open("xb") as stream:
        from citeweave.evaluation.foundation.contracts import canonical

        stream.write(canonical(snapshot))
    after = {
        p.relative_to(archive.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths
    }
    if before != after:
        raise ValueError("e2_original_receipts_changed")
    result = dict(
        status="PROVIDER_FREE_PLATFORM_RUN_COMPLETE",
        e2_manifest=manifest.model_dump(mode="json"),
        planned=len(real_plan),
        original_json_files_verified=len(before),
        original_hash_manifest=digest(before),
        real_statuses=snapshot.real_statuses,
        agent_controls=len(controls),
        history=history,
        original_e2_cost=durable_cost_report(list(archive.records.values())),
        provider_calls_this_run=0,
        certificate_sha256=certificate.identity_sha256,
        formal_semantic="MISSING",
        calibration="NOT_MEASURED",
        workspace_sha256=digest(snapshot),
    )
    store.write("validation", "run", result)
    return result
