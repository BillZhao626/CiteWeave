"""Bounded exploratory transport delegates to existing blind request/result contracts."""

import argparse
import asyncio
import hashlib
import json
import subprocess
import sys
from contextlib import aclosing
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path.cwd() / "scripts"))
import httpx
from evaluation_development_circuit import MemoryCircuit
from evaluation_e4a import answer_form
from evaluation_e4bc import load, write
from evaluation_e4bc_pilot import PRICE_URL, LocalStore, price_identity

from citeweave.costs import breakdown
from citeweave.evaluation.foundation.contracts import ArtifactRef, Rubric, digest
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.e2_runtime import transport_outcome
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.hybrid import (
    SEMANTIC_CRITERIA,
    JudgeIdentity,
    JudgeProviderAdapter,
    ReviewPlan,
    blind_judge_request,
)
from citeweave.llm import DeepSeekProvider, completion_payload
from citeweave.operational_trace import safe_error_code
from citeweave.provider_accounting import DeepSeekAccounting, request_hash, serialize_request
from citeweave.settings import ROOT

RUN = ROOT / ".runtime/evaluation/e3/recovery-20261010"
PILOT = RUN / "pilot-06"
PROJECTION = RUN / "projection-01"
PROMPT = (
    "Exploratory UNCALIBRATED Development Judge. Return exactly one JSON StructuredGrade matching output_schema, no Markdown. Copy plan_sha256 exactly. Supply every planned metric and item_id exactly once, no extra units. reference is a concise evidence rationale with source/excerpt identifiers. Separate factual correctness against source_reference from entailment by ACTUAL authorized_excerpts and by cited excerpts only. Never assume uncited source reference was supplied to generation. PASS/FAIL/UNCERTAIN/PENDING retain uncertainty; do not infer Human approval, calibration or statistical accuracy. Empty metric-unit arrays stay empty. Evaluate optional volunteered facts too. Refusal must retain source and date scope. Labels always follow the explicit per-metric criteria, including error-rate metrics. Criteria: "
    + json.dumps(SEMANTIC_CRITERIA, ensure_ascii=False, sort_keys=True)
)


async def judge_one(
    plan,
    blind,
    budget,
    accounting,
    store,
    tid,
    *,
    prompt=None,
    output_limit=8192,
    input_limit=120000,
    guard=None,
    provider_factory=DeepSeekProvider,
    adapter_factory=JudgeProviderAdapter,
    judge_identity_id="deepseek-development-exploratory",
    judge_identity_version="1",
    json_mode=False,
):
    body = completion_payload(
        [
            {"role": "system", "content": prompt or PROMPT},
            {"role": "user", "content": json.dumps(blind, ensure_ascii=False, separators=(",", ":"))},
        ],
        "deepseek-flash",
        output_limit,
    )
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    measured = accounting.measure(body)
    if measured["input_tokens"] > input_limit or len(serialize_request(body)) > 1200000:
        raise ValueError("exploratory_judge_input_limit")
    call = uuid4().hex
    store.bytes("request-" + call + ".json", serialize_request(body))
    store.write(
        "request-identity-" + call,
        {
            "purpose": "judge",
            "task_id": tid,
            "plan": artifact_ref(plan).model_dump(mode="json"),
            "measurement": measured,
            "status": "UNCALIBRATED",
        },
    )
    budget.reserve(
        call_id=call,
        task_id=tid,
        request_sha256=request_hash(body),
        input_tokens=measured["input_tokens"],
        output_tokens=output_limit,
        pilot=False,
        judge=True,
    )
    dispatched = False
    parts = []
    raw = ""
    status = "KNOWN_NOT_SENT"
    code = None

    def send():
        nonlocal dispatched
        if guard:
            guard()
        budget.transition(call, "DISPATCHED")
        dispatched = True

    try:
        provider = provider_factory(circuit=MemoryCircuit())
        provider.max_attempts = 1
        async with asyncio.timeout(90):
            async with aclosing(provider.stream_request(body, before_send=send)) as stream:
                async for part in stream:
                    parts.append(dict(part))
                    raw += part.get("text", "")
                    if len(raw.encode()) > 65536:
                        raise ValueError("exploratory_judge_response_limit")
        status = "COMPLETED"
    except BaseException as exc:
        status = transport_outcome(exc, dispatched, bool(parts))
        code = safe_error_code(exc)
    finally:
        usage = next((p["usage"] for p in reversed(parts) if p.get("usage") is not None), None)
        if usage and (
            usage.get("prompt_tokens", 0) > measured["input_tokens"]
            or usage.get("completion_tokens", 0) > output_limit
        ):
            status = "UNKNOWN"
            code = "provider_usage_exceeded_authorization"
        receipt = {
            "call_id": call,
            "task_id": tid,
            "purpose": "judge",
            "plan": artifact_ref(plan).model_dump(mode="json"),
            "status": status,
            "dispatch_committed": dispatched,
            "request_sha256": request_hash(body),
            "response_sha256": hashlib.sha256(raw.encode()).hexdigest(),
            "text": raw,
            "stream_parts": parts,
            "usage": usage,
            "cost": breakdown(usage),
            "error_code": code,
            "observed_models": list(dict.fromkeys(p["model"] for p in parts if p.get("model"))),
            "calibration": "UNCALIBRATED",
            "human_labels": 0,
        }
        store.write("provider-result-" + call, receipt)
        budget.transition(
            call, status, response_sha256=receipt["response_sha256"], usage=usage, error_code=code
        )
    identity = JudgeIdentity(
        id=judge_identity_id,
        version=judge_identity_version,
        provider="deepseek",
        model="deepseek-flash",
        prompt=plan.judge_input.prompt,
        rubric=plan.judge_input.rubric,
        origin="IMPORTED_AUTHORIZED_RESULT",
    )
    result = adapter_factory(identity).grade(
        plan, raw, accounting=ArtifactRef(id="judge-accounting-" + call, version="1", sha256=digest(receipt))
    )
    store.write("judge-result-" + tid, result)
    return {
        "task_id": tid,
        "call_id": call,
        "transport": status,
        "result": result.model_dump(mode="json"),
        "cost": receipt["cost"],
    }


def main():
    global PROJECTION
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projection", type=Path, default=PROJECTION)
    parser.add_argument("--output", type=Path, default=RUN / "judge-01")
    args = parser.parse_args()
    PROJECTION = args.projection
    out = args.output
    out.mkdir()
    store = LocalStore(out)
    rubric = Rubric.model_validate(load(PROJECTION / "rubric.json"))
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    grant = CampaignGrant.model_validate(load(PILOT / "grant.json"))
    budget = CampaignBudget(PILOT / "budget", grant)
    with httpx.Client(trust_env=False, timeout=20) as c:
        response = c.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
    store.write("price-verification", price)
    selected = []
    for tid in ["e2-normative-must", "e2-combine-partials", "e2-source-ownership", "e2-cloud-counts"]:
        p = PROJECTION / ("review-plan-final-" + tid + ".json")
        if p.exists():
            selected.append(tid)
        if len(selected) == 2:
            break
    store.write(
        "manifest",
        {
            "id": "development-exploratory-judge-20261010",
            "version": "1",
            "selected": selected,
            "selection": "First available normative and repaired partials; fallback ownership/counts. Exploratory selection, not independent evaluation.",
            "combined_budget_grant": digest(grant),
            "transport_implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "human_labels": 0,
            "calibration": "UNCALIBRATED",
            "maximum_calls": 2,
            "maximum_input_tokens_per_call": 120000,
            "maximum_output_tokens_per_call": 8192,
            "blind_only": True,
            "no_retries": True,
        },
    )
    rows = []
    for tid in selected:
        original = ReviewPlan.model_validate(load(PROJECTION / ("review-plan-final-" + tid + ".json")))
        plan = original.model_copy(
            update={
                "id": "development-uncalibrated-" + tid,
                "version": "2-uncalibrated",
                "judge_input": original.judge_input.model_copy(
                    update={
                        "prompt": ArtifactRef(
                            id="development-exploratory-judge-prompt", version="1", sha256=digest(PROMPT)
                        )
                    }
                ),
            }
        )
        blind = blind_judge_request(plan, rubric, prompt_text=PROMPT)
        write(out / ("review-plan-" + tid + ".json"), plan)
        write(out / ("blank-human-form-" + tid + ".json"), answer_form(plan))
        write(out / ("blind-request-" + tid + ".json"), blind)
        row = asyncio.run(judge_one(plan, blind, budget, accounting, store, tid))
        rows.append(row)
        print(
            json.dumps(
                {
                    "task": tid,
                    "transport": row["transport"],
                    "judge_result": row["result"]["status"],
                    "calibration": "UNCALIBRATED",
                }
            ),
            flush=True,
        )
        if row["transport"] == "UNKNOWN":
            break
    store.write(
        "summary",
        {
            "rows": rows,
            "actual_calls": len(rows),
            "budget": budget.summary(),
            "human_labels": 0,
            "calibration": "PENDING",
            "accuracy": "NOT_MEASURED",
            "f1": "NOT_MEASURED",
            "independence": "NOT_ESTABLISHED",
            "same_generator_judge_family": True,
        },
    )


if __name__ == "__main__":
    main()
