"""Exact R1 receipt readout. No provider, retry, acceptance or grading model."""

import argparse
import json
import statistics
from pathlib import Path

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from benchmarks import memory_study as base


def collect_browser(root, run_id, case_id, family):
    private, service = base.read(root / "configuration-private.json"), base.read(root / "service.json")
    engine = create_engine(make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=service["database"]))
    with engine.connect() as db:
        row = (
            db.execute(
                text(
                    "SELECT r.conversation_id,r.turn_id,r.key,r.created_at,r.completed_at,t.request FROM cw5_runs r JOIN cw5_turns t ON t.id=r.turn_id WHERE r.id=:r"
                ),
                dict(r=run_id),
            )
            .mappings()
            .one()
        )
    engine.dispose()
    dest = root / "positions" / case_id / "mechanism-2"
    dest.mkdir(parents=True, exist_ok=False)
    cid = str(row["conversation_id"])
    url = f"/v1/conversations/{cid}"
    base.save(
        dest / "request.json",
        dict(
            url=url + "/turns",
            idempotency_key=row["key"],
            body=row["request"],
            origin="ACTUAL_POSTGRES_BROWSER_TURN_NOT_SYNTHETIC_SUBMISSION",
        ),
    )
    with httpx.Client(
        base_url=service["url"],
        headers={"Authorization": "Bearer " + private["CW_ADMIN_TOKEN"]},
        timeout=10,
        trust_env=False,
    ) as client:
        for suffix in ("", "/result", "/trace", "/context"):
            response = client.get(f"{url}/runs/{run_id}{suffix}")
            base.save(
                dest / ((suffix[1:] or "run") + ".json"),
                dict(status=response.status_code, body=response.json()),
            )
        for name, endpoint in (
            ("conversation", url),
            ("native-candidate", f"/v1/native-candidates/conversation/{run_id}"),
        ):
            response = client.get(endpoint)
            base.save(dest / (name + ".json"), dict(status=response.status_code, body=response.json()))
    base.save(dest / "phase-ledger.json", base.read(root / "runs" / run_id / "phase-ledger.json"))
    body = base.read(dest / "run.json")["body"]
    base.save(
        dest / "outcome.json",
        dict(
            run_id=run_id,
            conversation_id=cid,
            status=body["status"],
            http_status=None,
            submission_http_body="NOT_CAPTURED_BROWSER_UI",
            elapsed_ms=round((row["completed_at"] - row["created_at"]).total_seconds() * 1000, 3),
            actual_browser_input=True,
        ),
    )
    base.save(
        dest / "frozen-case.json",
        dict(
            id=case_id,
            family=family,
            question=row["request"]["question"],
            exposure="BROWSER_DEVELOPMENT_OR_ORDINARY_CONTROL_NOT_INDEPENDENT_CONFIRMATION",
        ),
    )


def normal(value):
    return " ".join(value.casefold().split())


def covered(groups, texts):
    corpus = normal(" ".join(texts))
    return [all(normal(needle) in corpus for needle in g["needles"]) for g in groups]


def position(root, case, arm):
    path = root / "positions" / case["id"] / arm
    if not (path / "outcome.json").exists():
        return dict(case=case["id"], arm=arm, status="NOT_EXECUTED_OR_NOT_ADMITTED", answer=None)
    outcome = base.read(path / "outcome.json")
    result = base.read(path / "result.json").get("body", {}).get("result")
    answer = result.get("text") if result else None
    assessment = base.read(root / "assessments.json")["positions"].get(case["id"] + "/" + arm)
    if assessment and assessment["answer_sha256"] != (
        base.sha(answer.encode()) if answer is not None else None
    ):
        raise ValueError("r1_assessment_answer_identity")
    run = root / "runs" / outcome["run_id"]
    traces = [base.read(p) for p in sorted((run / "retrieval").glob("*.json"))]
    stage_groups = {}
    if traces and case.get("groups"):
        trace = traces[-1]
        atoms = trace["atoms"]
        candidates = trace["candidates"]
        by_id = {c["child_id"]: c for c in candidates}

        def texts(ids):
            return [atoms[e]["text"] for cid in ids for e in by_id[cid]["evidence_ids"]]

        for branch in ("dense", "bm25"):
            ranked = sorted(
                (h["rank"], c["child_id"])
                for c in candidates
                for h in c["retrieval"]
                if h["branch"] == branch
            )
            stage_groups[branch + "@10"] = covered(
                case["groups"], texts([cid for rank, cid in ranked if rank <= 10])
            )
        stage_groups["rrf@20"] = covered(
            case["groups"],
            texts([c["child_id"] for c in sorted(candidates, key=lambda c: c["rrf_rank"])[:20]]),
        )
        stage_groups["bge@10"] = covered(case["groups"], texts(trace["ordered"][:10]))
        stage_groups["bge_full"] = covered(case["groups"], texts(trace["ordered"]))
        prompt = json.loads(trace["pack"]["prompt_json"])
        stage_groups["pack"] = covered(case["groups"], [e["text"] for e in prompt["evidence"]])
    providers = []
    phases = base.read(path / "phase-ledger.json")
    for folder in sorted((run / "provider").iterdir()):
        wire = (folder / "request.json").read_bytes()
        purpose = next((p["phase"] for p in phases if p["request_hash"] == base.sha(wire)), "UNKNOWN")
        providers.append(
            dict(
                call_id=folder.name,
                purpose=purpose,
                request_wire=wire.decode("utf8"),
                request_sha256=base.sha(wire),
                native_output=(folder / "output.txt").read_text(encoding="utf8")
                if (folder / "output.txt").exists()
                else None,
                events=base.read(folder / "events.json"),
                transport_attempts=base.read(folder / "transport-attempts.json"),
                latency=base.read(folder / "latency.json"),
            )
        )
    return dict(
        case=case["id"],
        arm=arm,
        criterion=case,
        outcome=outcome,
        status=outcome["status"],
        request=base.read(path / "request.json"),
        answer=answer,
        answer_sha256=base.sha(answer.encode()) if answer is not None else None,
        assessment=assessment,
        result=result,
        trace=base.read(path / "trace.json"),
        context_readback=base.read(path / "context.json"),
        retrieval=traces,
        stage_groups=stage_groups,
        provider=providers,
        phase_ledger=phases,
        runtime_policy=base.read(run / "runtime-policy.json"),
        history=base.read(run / "history.json") if (run / "history.json").exists() else None,
    )


def cohort(root, freeze, candidate):
    cases = base.read(freeze)["cases"]
    rows = [position(root, c, arm) for c in cases for arm in ("baseline", candidate)]
    measures = {}
    for arm in ("baseline", candidate):
        chosen = [r for r in rows if r["arm"] == arm]
        assessed = [r["assessment"] for r in chosen]
        if any(a is None for a in assessed):
            raise ValueError("r1_complete_frozen_assessment_required")
        costs, tokens, times, retrieved, group_totals = [], [], [], {}, {}
        for r in chosen:
            times.append(r["outcome"]["elapsed_ms"] / 1000)
            if r["retrieval"]:
                tokens.append(r["retrieval"][-1]["pack"]["serialized_tokens"])
            for stage, hits in r["stage_groups"].items():
                retrieved[stage] = retrieved.get(stage, 0) + sum(hits)
                group_totals[stage] = group_totals.get(stage, 0) + len(hits)
            for provider in r["provider"]:
                costs.extend(
                    a["estimated_yuan"]
                    for a in provider["transport_attempts"]
                    if a.get("estimated_yuan") is not None
                )
        strict = sum(a["strict"] for a in assessed)
        measures[arm] = dict(
            parents=len(cases),
            strict=strict,
            aspects=sum(sum(a["aspects"]) for a in assessed),
            aspect_total=sum(len(a["aspects"]) for a in assessed),
            published=sum(r["status"] == "ACCEPTED" for r in chosen),
            material_errors=sum(len(a["material_errors"]) for a in assessed),
            source_groups=retrieved,
            source_group_denominators=group_totals,
            pack_bge_median=statistics.median(tokens),
            e2e_seconds_median=statistics.median(times),
            usage_estimated_yuan=sum(costs),
            unit_strict_answer_estimate=sum(costs) / strict if strict else None,
            semantic_supported=sum(a["semantic_supported"] for a in assessed),
            semantic_asserted=sum(a["semantic_asserted"] for a in assessed),
            semantic_partial=sum(a.get("semantic_partial", 0) for a in assessed),
            missing_published_answers=sum(r["status"] != "ACCEPTED" for r in chosen),
            general_mrr_ndcg="NOT_ASSESSED_NO_EXHAUSTIVE_RELEVANCE_LABELS",
            irrelevant_context_ratio="NOT_ASSESSED_NO_ATOM_RELEVANCE_LABELS",
        )
    return dict(rows=rows, metrics=measures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--collect-browser", action="store_true")
    args = parser.parse_args()
    if args.collect_browser:
        collect_browser(args.root, "cf92709d-3aff-438f-8657-25bbe8cd1ae8", "BROWSER-ASY05", "asyncio")
        collect_browser(args.root, "2a2da5a3-52b7-4d5f-b0a8-e4d2e27c6636", "BROWSER-F02", "hyperfine")
        print("R1_BROWSER_READBACK_COLLECTED_WITH_ZERO_SENDS")
        return
    initial = cohort(args.root, args.root / "frozen-confirmation.json", "mechanism-1")
    reserve = cohort(args.root, args.root / "frozen-reserve.json", "mechanism-2")
    result = dict(
        revision="r1-retrieval-readout-v1",
        decision="HOLD",
        initial=initial,
        reserve=reserve,
        accounting=base.read(args.root / "accounting-summary.json"),
        assessment_scope=base.read(args.root / "assessments.json")["method"],
    )
    base.save(args.root / "readout.json", result)
    print(
        json.dumps(dict(initial=initial["metrics"], reserve=reserve["metrics"]), ensure_ascii=False, indent=2)
    )


if __name__ == "__main__":
    main()
