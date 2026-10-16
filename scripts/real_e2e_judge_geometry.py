"""Finite Judge-only recovery for inputs blocked before any Provider dispatch."""

import asyncio
import copy
import hashlib
from datetime import datetime, timezone

from evaluation_development_judge import judge_one
from evaluation_e4a import answer_form
from real_e2e_environment import RUN, load
from real_e2e_execution import PilotBudget, Store
from real_e2e_wire import RecordingTransport

from citeweave.evaluation.foundation.contracts import Rubric, digest
from citeweave.evaluation.foundation.e2_budget import CampaignGrant
from citeweave.evaluation.foundation.hybrid import ReviewPlan, blind_judge_request
from citeweave.llm import DeepSeekProvider, completion_payload
from citeweave.provider_accounting import DeepSeekAccounting
from citeweave.settings import ROOT


def geometry_projection(value):
    removed = []

    def project(v, path):
        if isinstance(v, list):
            return [project(x, path + [i]) for i, x in enumerate(v)]
        if isinstance(v, dict):
            result = {}
            for k, x in v.items():
                if k == "boxes":
                    removed.append(dict(path=path + [k], value=x))
                else:
                    result[k] = project(x, path + [k])
            return result
        return v

    projected = project(value, [])
    restored = copy.deepcopy(projected)
    for item in removed:
        cursor = restored
        for key in item["path"][:-1]:
            cursor = cursor[key]
        cursor[item["path"][-1]] = item["value"]
    assert restored == value
    return projected, removed


def main():
    original = RUN / "execution-01"
    assert (RUN / "database-context-finished.json").exists()
    assert not (RUN / "judge-geometry-02").exists()
    source = load(original / "manifest.json")
    grant = CampaignGrant.model_validate(load(original / "grant.json"))
    budget = PilotBudget(grant.journal_directory, grant)
    assert list(budget.evidence()) == load(original / "budget-final.json")["journal"]
    assert not any(k in budget.summary()["states"].values() for k in {"UNKNOWN", "DISPATCHED", "RESERVED"})
    store = Store(RUN / "judge-geometry-02")
    account = DeepSeekAccounting(ROOT / ".runtime/provider-accounting/static_tokenizers_v41_tokenizer.json")
    rubric_path = (
        ROOT
        / ".runtime/evaluation/recovery-20261015/precision-20261016/v6-r2/PRIMARY_DOMAIN_DATASET_VNEXT/core-development/rubric.json"
    )
    rubric = Rubric.model_validate(load(rubric_path))
    prompt = (ROOT / "prompts/evaluation-judge-predicate-v4.txt").read_text("utf8")
    initial = load(original / "judge-summary.json")
    eligible = [
        r
        for r in initial
        if r["status"] == "BLOCKED"
        and (original / ("blind-" + r["arm"] + "-" + r["case_id"] + ".json")).exists()
    ]
    assert budget.summary()["judge_calls"] + len(eligible) <= 30
    frozen_files = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in original.glob("*.json")}
    frozen_files[str(ROOT / "scripts/real_e2e_judge_geometry.py")] = hashlib.sha256(
        (ROOT / "scripts/real_e2e_judge_geometry.py").read_bytes()
    ).hexdigest()

    def guard():
        assert datetime.now(timezone.utc) < grant.expires_at
        assert all(
            hashlib.sha256((ROOT / k).read_bytes()).hexdigest() == v
            for k, v in source["source_files"].items()
        )
        assert all(
            hashlib.sha256(__import__("pathlib").Path(k).read_bytes()).hexdigest() == v
            for k, v in frozen_files.items()
        )

    store.write(
        "manifest",
        dict(
            revision="judge-geometry-elision-v2",
            same_original_grant=grant.model_dump(mode="json"),
            original_source_manifest_sha256=digest(source),
            eligible=eligible,
            frozen_files=frozen_files,
            policy="Only boxes audit geometry removed from actual excerpts. Every quote/source/version/offset and full generation prompt_json unchanged. Exact removed values retained and expansion equality proven. No generation or Agent calls. Original BLOCKED attempts immutable. Judge-only offline receipt scoring after proven original owned-DB execution/cleanup; no business/resource reads or writes required.",
        ),
    )
    results = []
    try:
        for old in eligible:
            key = old["arm"] + "-" + old["case_id"]
            plan = ReviewPlan.model_validate(load(original / ("plan-" + key + ".json")))
            old_blind = load(original / ("blind-" + key + ".json"))
            old_body = completion_payload(
                [
                    dict(role="system", content=prompt),
                    dict(
                        role="user",
                        content=__import__("json").dumps(
                            old_blind, ensure_ascii=False, separators=(",", ":")
                        ),
                    ),
                ],
                "deepseek-flash",
                4096,
            )
            old_measure = account.measure(old_body)
            assert old_measure["input_tokens"] > 32000
            projected, removed = geometry_projection(list(plan.judge_input.authorized_excerpts))
            assert removed
            ji = plan.judge_input.model_copy(
                update=dict(
                    authorized_excerpts=tuple(projected),
                    evidence=plan.judge_input.evidence.model_copy(
                        update=dict(version="2-geometry-elided", sha256=digest(projected))
                    ),
                )
            )
            new_plan = plan.model_copy(update=dict(version="2-geometry-elided", judge_input=ji))
            blind = blind_judge_request(new_plan, rubric, prompt_text=prompt)
            for k in ("source_reference", "reference_role", "actual_history", "actual_interpretation_output"):
                blind[k] = old_blind[k]
            blind["scoring_projection"] = dict(
                revision="judge-geometry-elision-v2",
                rule="Bounding-box audit coordinates omitted; quote/source/version/offsets and every actual generation text unchanged. Full exact original plus reversible audit in Owner packet. No new evidence.",
            )
            store.write(
                "projection-" + key,
                dict(
                    original_plan_sha256=digest(plan),
                    original_input_measurement=old_measure,
                    original_failure="exploratory_judge_input_limit_KNOWN_NOT_SENT_NO_RESERVATION",
                    removed=removed,
                    expansion_equal=True,
                ),
            )
            store.write("plan-" + key, new_plan)
            store.write("owner-form-" + key, answer_form(new_plan))
            store.write("blind-" + key, blind)
            budget.active_case = old["arm"] + ":" + old["case_id"]
            result = dict(
                case_id=old["case_id"],
                arm=old["arm"],
                original_attempt=old,
                projection="judge-geometry-elision-v2",
                human="HUMAN_PENDING",
            )
            try:
                actual = asyncio.run(
                    judge_one(
                        new_plan,
                        blind,
                        budget,
                        account,
                        store,
                        key,
                        prompt=prompt,
                        output_limit=4096,
                        input_limit=32000,
                        guard=guard,
                        provider_factory=lambda **kw: DeepSeekProvider(
                            transport=RecordingTransport(store), **kw
                        ),
                    )
                )
                result.update(actual)
                result["status"] = result["result"]["status"]
            except Exception as exc:
                result.update(status="BLOCKED", error_class=type(exc).__name__)
            store.write("judge-logical-" + key, result)
            results.append(result)
            print("GEOMETRY_JUDGE", key, result["status"], flush=True)
            if any(k in budget.summary()["states"].values() for k in {"UNKNOWN", "DISPATCHED", "RESERVED"}):
                break
        store.write("judge-summary", results)
    finally:
        store.write("budget-final", dict(summary=budget.summary(), journal=budget.evidence()))


if __name__ == "__main__":
    main()
