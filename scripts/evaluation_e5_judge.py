"""Six explicit exploratory cases share the RAG journal; no Core parser changes."""

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "scripts"))
import evaluation_development_judge as transport
import httpx
from evaluation_e4a import answer_form
from evaluation_e4bc import load
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from evaluation_e5_dev import RUN, E5Store

from citeweave.evaluation.foundation.contracts import ArtifactRef, Rubric, digest
from citeweave.evaluation.foundation.development_format import json_format_probe
from citeweave.evaluation.foundation.e2_budget import CampaignBudget, CampaignGrant
from citeweave.evaluation.foundation.hybrid import (
    SEMANTIC_CRITERIA,
    JudgeIdentity,
    JudgeProviderAdapter,
    ReviewPlan,
    blind_judge_request,
)
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT

PROMPT = """Exploratory UNCALIBRATED development Judge v2. Return one JSON StructuredGrade object only, no fences or prose. Copy plan_sha256 exactly and label all planned metric/item_id units exactly once. All verdicts need specific evidence rationales. Do not infer Human labels or statistical accuracy.
Keep three authorities separate: source_reference for factual correctness, input.authorized_excerpts for ACTUAL generation context, and only excerpts with cited=true for citation support. Never borrow source_reference-only text to pass context_support, cited_span_support or context_sufficiency. A related heading or literal valid quote does not prove a complete proposition.
For each necessary aspect, split its wording into mandatory conjuncts and check the candidate answer explicitly expresses EVERY one. Cite the answer words that cover each. If any required predicate, qualification, institution or exception is absent, aspect_completeness is FAIL even if the correct detail appears in source_reference or another cited document. An author's personal name, document title, standard number or date does not alone name the issuing organization. A definition ending at “mean that” does not state what the definition means. Preserve positive versus negative normative conditions: evidence for the opposite rule cannot satisfy the requested rule.
Evaluate volunteered facts as well as requested ones. For condition-heavy claims, context and cited support require the whole condition, not only its keyword. If actual evidence lacks a necessary condition, context_sufficiency fails even when the full source reference contains it. Missing Human answerability remains UNCERTAIN for refusal_correctness. Do not fill absent history with imagined context. Use PASS/FAIL/UNCERTAIN/PENDING according to the exact per-metric polarity. A rationale must agree with its verdict. Example JSON envelope: {"plan_sha256":"<copy>","labels":{"<metric>":[{"item_id":"<unit>","verdict":"FAIL","reference":"The required conjunct is absent from candidate output; source-only availability is insufficient."}]}}. Use the exact output_schema fields rather than the placeholder keys.
Criteria: """ + json.dumps(SEMANTIC_CRITERIA, ensure_ascii=False, sort_keys=True)


V3_RULES = """
Revision 3 checks semantic conjuncts separately and permits faithful paraphrases.
For normative conditions, distinguish WHAT must be understood, WHAT must be weighed,
and BEFORE WHICH decision. "Its meaning" is not automatically "the full implications";
"weigh before implementing labeled behavior" is not "understand and weigh the full
implications before choosing a different course". Do not combine an opposite rule's
sentence with an incomplete positive rule to manufacture a complete necessary aspect.
For every necessary conjunct, point to answer words with the same subject/object and
temporal qualification; missing conjuncts fail completeness. A complete source-only
paragraph cannot make an incomplete ACTUAL context sufficient.
Avoid overly literal grading: explicit document title "The NIST Definition of Cloud
Computing" plus issuing National Institute of Standards and Technology DOES express
that it is the NIST cloud definition. Do not demand an extra copular sentence.
Source attribution uses bound immutable references and citations; never require raw
DocumentVersion UUIDs to be printed in the candidate answer.
Conversation metrics need actual supplied history/identity evidence. A plausible
self-contained follow-up answer cannot prove carryover, entity provenance, correction
or conversation success when actual history evidence is missing; use UNCERTAIN.
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--attempt", default="attempt-01")
    p.add_argument("--before", type=Path, required=True)
    p.add_argument("--after", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--revision", choices=("2", "3"), default="2")
    args = p.parse_args()
    prompt = PROMPT if args.revision == "2" else PROMPT.replace("Judge v2", "Judge v3") + V3_RULES
    if args.output.exists():
        raise ValueError("e5_fresh_judge_output_required")
    store = E5Store(args.output)
    grant = CampaignGrant.model_validate(load(RUN / args.attempt / "grant.json"))
    budget = CampaignBudget(RUN / args.attempt / "budget", grant)
    if any(s in {"RESERVED", "DISPATCHED", "UNKNOWN"} for s in budget.summary()["states"].values()):
        raise ValueError("e5_unresolved_transport_blocks_judge")
    accounting = DeepSeekAccounting(
        ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json"
    )
    with httpx.Client(trust_env=False, timeout=20) as c:
        response = c.get(PRICE_URL)
        response.raise_for_status()
        price = price_identity(response.content)
    store.write("price-verification", price)
    old = ROOT / ".runtime/evaluation/e3/recovery-20261010/judge-01"
    cases = [
        (
            "old-must",
            old / "review-plan-e2-normative-must.json",
            ROOT / ".runtime/evaluation/e3/recovery-20261010/projection-03/rubric.json",
        ),
        (
            "old-organization",
            old / "review-plan-e2-source-ownership.json",
            ROOT / ".runtime/evaluation/e3/recovery-20261010/projection-03/rubric.json",
        ),
        (
            "before-should",
            args.before / "review-plan-final-e2-normative-must-followup.json",
            args.before / "rubric.json",
        ),
        (
            "after-should",
            args.after / "review-plan-final-e2-normative-must-followup.json",
            args.after / "rubric.json",
        ),
        ("after-must", args.after / "review-plan-final-e2-normative-must.json", args.after / "rubric.json"),
        (
            "after-organization",
            args.after / "review-plan-final-e2-source-ownership.json",
            args.after / "rubric.json",
        ),
    ]
    if args.revision == "3":
        cases = [("v3-" + i, pp, rp) for i, pp, rp in cases if i in {"before-should", "old-organization"}]
    store.write(
        "manifest",
        dict(
            id="e5-uncalibrated-judge-v" + args.revision,
            version="1",
            cases=[dict(id=i, plan_path=str(pp), rubric_path=str(rp)) for i, pp, rp in cases],
            prompt=prompt,
            prompt_sha256=digest(prompt),
            model="deepseek-flash",
            maximum_calls=len(cases),
            no_retries=True,
            human_labels=0,
            combined_ceiling_cny=5,
            script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        ),
    )
    transport.PROMPT = prompt

    def identity(**kwargs):
        return JudgeIdentity(**{**kwargs, "id": "e5-development-exploratory", "version": args.revision})

    transport.JudgeIdentity = identity
    rows = []
    for tid, path, rubric_path in cases:
        if not path.exists():
            rows.append(dict(task_id=tid, transport="NOT_RUN", reason="accepted_plan_unavailable"))
            continue
        original = ReviewPlan.model_validate(load(path))
        rubric = Rubric.model_validate(load(rubric_path))
        plan = original.model_copy(
            update={
                "id": "e5-judge-" + tid,
                "version": args.revision + "-uncalibrated",
                "judge_input": original.judge_input.model_copy(
                    update={
                        "prompt": ArtifactRef(
                            id="e5-judge-prompt", version=args.revision, sha256=digest(prompt)
                        )
                    }
                ),
            }
        )
        blind = blind_judge_request(plan, rubric, prompt_text=prompt)
        store.write("review-plan-" + tid, plan)
        store.write("blank-human-form-" + tid, answer_form(plan))
        store.write("blind-request-" + tid, blind)
        row = asyncio.run(transport.judge_one(plan, blind, budget, accounting, store, tid))
        rows.append(row)
        if row["transport"] == "COMPLETED":
            receipt = load(store.root / ("provider-result-" + row["call_id"] + ".json"))
            try:
                probe = json_format_probe(receipt["text"])
                derived_identity = identity(**row["result"]["judge"])
                derived = JudgeProviderAdapter(derived_identity).grade(
                    plan,
                    probe["normalized"],
                    accounting=ArtifactRef.model_validate(row["result"]["accounting"]),
                )
                store.write(
                    "format-probe-" + tid,
                    dict(
                        probe=probe,
                        derived_result=derived.model_dump(mode="json"),
                        original_status=row["result"]["status"],
                        calibration="UNCALIBRATED",
                    ),
                )
            except ValueError:
                store.write(
                    "format-probe-" + tid, dict(status="FORMAT_PROBE_REJECTED", historical_rewritten=False)
                )
        print(
            json.dumps(dict(case=tid, transport=row["transport"], parser=row["result"]["status"])), flush=True
        )
        if row["transport"] == "UNKNOWN":
            break
    store.write(
        "summary",
        dict(
            rows=rows,
            actual_calls=sum("call_id" in r for r in rows),
            planned=len(cases),
            budget=budget.summary(),
            calibration="UNCALIBRATED",
            human_labels=0,
            accuracy="NOT_MEASURED",
            f1="NOT_MEASURED",
        ),
    )


if __name__ == "__main__":
    main()
