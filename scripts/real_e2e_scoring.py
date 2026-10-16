"""Scoring-only layout derivative, API readback and uncalibrated Core Judge plans."""

import asyncio
import copy
import hashlib
import re
import secrets

from evaluation_development_judge import judge_one
from evaluation_e4a import answer_form
from fastapi.testclient import TestClient
from real_e2e_environment import load
from real_retrieval_baseline import DATA

from citeweave.api import create_app
from citeweave.evaluation.foundation.contracts import ArtifactRef, Rubric, digest
from citeweave.evaluation.foundation.dataset_review import excerpts
from citeweave.evaluation.foundation.e2_scoring import artifact_ref, task_ref
from citeweave.evaluation.foundation.gold_workflow import EvidenceExcerpt, ReviewPacket
from citeweave.evaluation.foundation.hybrid import ReviewPlan, blind_judge_request
from citeweave.evaluation.foundation.judge_preparation import JudgeInput
from citeweave.evaluation.support import contains
from citeweave.settings import ROOT

MQTT_SHA = "e8f8e9d2467618d5c5a6398bdf971cb90cdbe2c8e33242e028f442bee8e5de20"


def margin_label_valid(piece, quote, boxes):
    return (
        piece["source_sha256"] == MQTT_SHA
        and bool(re.fullmatch(r"[0-9]{3,4}", quote))
        and hashlib.sha256(quote.encode()).hexdigest() == piece["quote_sha256"]
        and bool(boxes)
        and all(
            0 <= b["left"] < b["right"] < 0.10 and b["page_index"] + 1 == piece["page_number"] for b in boxes
        )
    )


def project_mqtt(mapping):
    """Only allow exact already-diagnosed left-margin numeric blocks on this PDF."""
    from real_retrieval_metrics import range_union

    diagnosis = load(ROOT / ".runtime/evaluation/retrieval-20261016/mqtt-membership-diagnosis.json")
    derivative = copy.deepcopy(mapping)
    removed = []
    for diagnosis_row in diagnosis["ranges"]:
        rid = diagnosis_row["range_id"]
        row = derivative["ranges"][rid]
        assert row["status"] == "BLOCKED_INDEX_MEMBERSHIP"
        assert row["original"]["source_sha256"] == MQTT_SHA
        for missing in diagnosis_row["missing"]:
            p, quote, boxes = missing["piece"], missing["literal"], missing["boxes"]
            assert margin_label_valid(p, quote, boxes)
            # The new ingestion has different version/canonical IDs but exact physical glyph ranges.
            actual = [
                q
                for q in row["pieces"]
                if all(
                    q[k] == p[k]
                    for k in (
                        "source_id",
                        "source_sha256",
                        "block_id",
                        "start_offset",
                        "end_offset",
                        "quote_sha256",
                        "page_number",
                    )
                )
            ]
            assert len(actual) == 1
            row["pieces"].remove(actual[0])
            removed.append(
                dict(original_range_sha256=rid, exact_product_piece=actual[0], literal=quote, boxes=boxes)
            )
        indexed = range_union([a for c in row["child_ids"] for a in mapping["children"][c]["atoms"]])
        assert row["pieces"] and all(contains(indexed, p) for p in row["pieces"])
        row.update(status="VERIFIED", reason="explicit_nonsemantic_margin_projection_v1")
    for cid, case in derivative["cases"].items():
        old = mapping["cases"][cid]
        assert all(derivative["ranges"][rid]["status"] == "VERIFIED" for rid in case["range_ids"])
        excluded = {
            (
                r["exact_product_piece"]["source_id"],
                r["exact_product_piece"]["block_id"],
                r["exact_product_piece"]["start_offset"],
                r["exact_product_piece"]["end_offset"],
            )
            for r in removed
        }
        for g in case["groups"]:
            g["alternatives"] = [
                [
                    p
                    for p in a
                    if (p["source_id"], p["block_id"], p["start_offset"], p["end_offset"]) not in excluded
                ]
                for a in g["alternatives"]
            ]
            assert all(g["alternatives"])
        case.update(status="VERIFIED", blocked_ranges=[], strict_original_status=old["status"])
    assert len(removed) == 45
    derivative["revision"] = "real-precision-mapping-mqtt-margin-v1"
    derivative["status_counts"] = {"VERIFIED": len(derivative["ranges"])}
    return dict(
        revision="mqtt-nonsemantic-margin-score-projection-v1",
        original_mapping_sha256=digest(mapping),
        original_gold_unchanged=True,
        human_approval="HUMAN_PENDING",
        removed=removed,
        mapping=derivative,
        policy="Only individually hash/geometry-bound numeric marginal blocks; body codepoints, normative strength, scope, original ranges/hashes unchanged; no fuzzy matching",
    )


def api_readback(workspace, row, *, agent_runtime=None):
    token = secrets.token_urlsafe(36)

    app = create_app(admin_token=token, workspace_id=workspace, agent_runtime=agent_runtime)
    with TestClient(app) as client:
        headers = {"Authorization": "Bearer " + token}
        if "view" in row:
            path = "/v1/agent-runs/" + row["view"]["id"]
            r = client.get(path, headers=headers)
            assert r.status_code == 200 and r.json() == row["view"]
            return dict(
                path=path,
                status=r.status_code,
                body=r.json(),
                mode="actual_service_PG_read_then_API_serialization",
            )
        final = row.get("turns", [])[-1] if row.get("turns") else None
        if final is None:
            return dict(status="NOT_RUN", reason="no_admitted_turn")
        path = "/v1/conversations/" + final["conversation_id"] + "/runs/" + final["run_id"]
        r = client.get(path, headers=headers)
        assert r.status_code == 200 and r.json()["status"] == final["status"]
        result = client.get(path + "/result", headers=headers)
        trace = client.get(path + "/trace", headers=headers)
        assert trace.status_code == 200
        assert result.status_code == (200 if final["accepted"] else 409)
        pdfs = []
        if final["accepted"]:
            value = final["readback"]["accepted"]["result"]
            if value.get("snapshot"):
                for b in value["snapshot"]["bindings"]:
                    content = client.get(
                        "/v1/document-versions/" + b["version_id"] + "/content", headers=headers
                    )
                    assert content.status_code == 200 and content.content.startswith(b"%PDF")
                    pdfs.append(
                        dict(
                            version=b["version_id"],
                            sha256=hashlib.sha256(content.content).hexdigest(),
                            bytes=len(content.content),
                        )
                    )
        return dict(
            path=path,
            status=r.status_code,
            body=r.json(),
            result_status=result.status_code,
            result=result.json(),
            trace=trace.json(),
            source_pdfs=pdfs,
        )


def output_parts(row):
    value = row.get("actual_answer")
    if isinstance(value, dict):
        return value["text"], value.get("answer", {}).get("citations", []), value.get("evidence_pack", {})
    return value, row.get("citations", []), None


def review_plan(data, case, row, rubric, prompt):
    text, citations, pack = output_parts(row)
    assert text
    materials = {m.source.id: m for m in data.materials}
    originals = excerpts(
        case, {(m.source.id, m.parser_revision, m.canonical_sha256): m for m in data.materials}
    )
    packet = ReviewPacket(
        id="e2e-" + row["arm"] + "-" + case.task.id,
        task=case.task,
        dataset=ArtifactRef(id=data.id, version=data.version, sha256=digest(data)),
        proposed_gold=case.gold,
        groups=case.groups,
        aspects=case.aspects,
        answerability=case.answerability,
        scope_limitations=case.refusal_boundary,
        evidence=tuple(
            EvidenceExcerpt(
                source_id=e["source"]["id"],
                source_version=e["source"]["version"],
                source_sha256=e["source"]["sha256"],
                document_version_id=e["document_version_id"] or "OFFLINE_REFERENCE_NO_PRODUCT_VERSION",
                canonical_sha256=e["locator"]["canonical_sha256"],
                index_name="OFFLINE_REFERENCE_NOT_GENERATION",
                block_id=e["locator"]["block_id"],
                page_number=e["locator"]["page_number"],
                start_offset=e["locator"]["start_offset"],
                end_offset=e["locator"]["end_offset"],
                quote=e["quote"],
                context=e["context"],
                attribution=e["source"]["license"],
                source_url=e["source"]["provenance"],
            )
            for e in originals
        ),
        source_catalogue=tuple(materials[s].source for s in case.task.source_ids),
        full_source_text={
            s: "\n".join(b.id + ": " + b.text for b in materials[s].blocks) for s in case.task.source_ids
        },
        rubric=artifact_ref(rubric),
        instructions="Review actual output, all necessary conditions and citations independently. AI reference is provisional.",
        author_id="AI_CODEX",
        exposure="DEVELOPMENT_EXPOSED",
    )
    # Paragraph/line units retain every character, including optional assertions.
    claims = {"C" + str(i + 1): t for i, t in enumerate(text.splitlines()) if t.strip()}
    aspects = {a.aspect_id: a.description for a in case.aspects}
    actual = []
    if pack:
        actual = [
            dict(role="ACTUAL_GENERATION_PACK", prompt_json=pack["prompt_json"], actual_citations=citations)
        ]
        actual.extend(dict(role="ACTUAL_CITED_SPAN", cited=True, citation=c) for c in citations)
    elif "view" in row:
        last_request = [e for e in row["view"]["trace"] if e["kind"] == "model_request"][-1]
        actual = [
            dict(role="ACTUAL_AGENT_OBSERVATION_SENT_ONWARD", message=m)
            for m in last_request["body"]["messages"]
            if m["role"] in {"tool", "assistant", "system", "user"}
        ]
        actual.append(dict(role="ACTUAL_FINAL_CITATIONS", cited=True, citations=citations))
    ji = JudgeInput(
        id=packet.id,
        task=task_ref(case.task),
        gold=artifact_ref(case.gold),
        rubric=artifact_ref(rubric),
        output=ArtifactRef(id=packet.id + "-output", version="1", sha256=digest(text)),
        evidence=ArtifactRef(id=packet.id + "-context", version="1", sha256=digest(actual)),
        segmentation=ArtifactRef(
            id=packet.id + "-units", version="1", sha256=digest(dict(claims=claims, aspects=aspects))
        ),
        question=case.task.question,
        candidate_output=text,
        planned_claims=claims,
        planned_aspects=aspects,
        authorized_excerpts=tuple(actual),
        answerability_proposal=case.answerability,
        prompt=ArtifactRef(id="predicate-judge", version="4", sha256=digest(prompt)),
        context_assessment_status="ACTUAL_RECEIPTS",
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
        aspect_completeness=tuple(aspects),
        refusal_correctness=(case.task.id,),
        context_sufficiency=(case.task.id,),
    )
    if case.history:
        units.update(
            {
                n: (case.task.id,)
                for n in (
                    "followup_intent",
                    "history_correction",
                    "historical_contamination",
                    "conversation_success",
                )
            }
        )
    return ReviewPlan(
        id=packet.id,
        version="1",
        judge_input=ji,
        execution=ArtifactRef(id=packet.id + "-execution", version="1", sha256=digest(row)),
        execution_status=row.get("status", "ACCEPTED"),
        gold_status="PROVISIONAL",
        units=units,
        author_id="AI_CODEX",
        origin="REAL_DEVELOPMENT",
        gold_packet=packet,
    )


def judge_campaign(data, bindings, rows, store, budget, account, guard, mapping):
    from real_e2e_wire import RecordingTransport

    from citeweave.llm import DeepSeekProvider

    rubric = Rubric.model_validate(load(DATA / "PRIMARY_DOMAIN_DATASET_VNEXT/core-development/rubric.json"))
    prompt = (ROOT / "prompts/evaluation-judge-predicate-v4.txt").read_text("utf8")
    cases = {c.task.id: c for c in data.cases}
    candidates = [r for r in rows if r["arm"] == "pool60"]
    candidate_ids = {r["case_id"] for r in candidates}
    priority = candidates + [r for r in rows if r["arm"] == "pool20" and r["case_id"] in candidate_ids]
    priority += [r for r in rows if r not in priority]
    results = []
    for row in priority:
        key = row["arm"] + "-" + row["case_id"]
        budget.active_case = row["arm"] + ":" + row["case_id"]
        result = dict(
            case_id=row["case_id"],
            arm=row["arm"],
            status="NOT_RUN",
            reason="actual_final_missing",
            human="HUMAN_PENDING",
        )
        try:
            if (row.get("accepted") or row.get("status") == "REFUSED") and output_parts(row)[0]:
                plan = review_plan(data, cases[row["case_id"]], row, rubric, prompt)
                store.write("plan-" + key, plan)
                store.write("owner-form-" + key, answer_form(plan))
                blind = blind_judge_request(plan, rubric, prompt_text=prompt)
                pages = {
                    e.source_id: {
                        x.page_number for x in plan.gold_packet.evidence if x.source_id == e.source_id
                    }
                    for e in plan.gold_packet.evidence
                }
                blind["source_reference"] = {
                    s: "\n".join(
                        b.id + ": " + b.text
                        for m in data.materials
                        if m.source.id == s
                        for b in m.blocks
                        if b.page in pages.get(s, set())
                    )
                    for s in cases[row["case_id"]].task.source_ids
                }
                blind["reference_role"] = (
                    "Gold source pages for correctness only; never pretend these were sent to generation. Complete local source in packet. Semantic Gold AI_PROPOSED."
                )
                blind["actual_history"] = [
                    dict(
                        question=t["readback"]["turn"]["request"]["question"],
                        actual_accepted_result=t["readback"]["accepted"]["result"] if t["accepted"] else None,
                    )
                    for t in row.get("turns", [])[:-1]
                ]
                blind["actual_interpretation_output"] = [
                    p["text"]
                    for t in row.get("turns", [])[-1:]
                    for p in t["provider"]
                    if p["purpose"] == "interpretation"
                ]
                store.write("blind-" + key, blind)
                if budget.summary()["judge_calls"] < 30:
                    result.update(
                        asyncio.run(
                            judge_one(
                                plan,
                                blind,
                                budget,
                                account,
                                store,
                                key,
                                prompt=prompt,
                                output_limit=4096,
                                input_limit=32000,
                                guard=guard,
                                provider_factory=lambda **kwargs: DeepSeekProvider(
                                    transport=RecordingTransport(store), **kwargs
                                ),
                            )
                        )
                    )
                    result["status"] = result["result"]["status"]
                else:
                    result["reason"] = "frozen_30_judge_request_cap"
        except Exception as exc:
            result.update(status="BLOCKED", error_class=type(exc).__name__)
        store.write("judge-logical-" + key, result)
        results.append(result)
        print("JUDGE", key, result["status"], flush=True)
    store.write("judge-summary", results)
