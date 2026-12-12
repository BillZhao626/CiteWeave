"""Authorized finite natural-memory study, independent of Evidence candidates."""

from pathlib import Path
from uuid import UUID

from benchmarks import memory_study as base
from benchmarks import system_quality as quality
from citeweave.conversation_runtime import PhasePlan
from citeweave.settings import ROOT

base.PROFILE["M"] = "current-v1"
CASES = ROOT / "benchmarks/memory_replacement_cases.json"


def spec():
    value = quality.frozen_spec()
    value["memory_replacement"] = base.read(CASES)
    return value


def verified_history():
    from benchmarks.evidence_neighborhood_readout import budget

    current = budget(ROOT / ".runtime/evidence-neighborhood-final-20261212")
    if current["shared_reservations"] != 40 or current["shared_peak_safe_yuan"] != "0.589934":
        raise ValueError("memory_replacement_prior_shared_identity")
    return dict(
        prior_calls=current["lifetime_reservations"],
        prior_peak_usage_yuan=current["lifetime_peak_safe_yuan"],
        maximum_new_calls=10,
        maximum_new_peak_exposure_yuan="0.80",
        shared_phase_call_limit=50,
        shared_phase_peak_exposure_yuan="1.50",
        prior_shared_calls=40,
        prior_shared_peak_yuan="0.589934",
        lifetime_calls=300,
        lifetime_safe_yuan="10",
        old_journals_unchanged=True,
    )


def source_identity():
    paths = [
        "src/citeweave/history_relevance.py",
        "src/citeweave/settings.py",
        "src/citeweave/state_replacements.py",
        "src/citeweave/state_actions.py",
        "src/citeweave/state_fact_writes.py",
        "src/citeweave/memory_lifecycle.py",
        "benchmarks/memory_replacement_cases.json",
    ]
    return {path: base.sha((ROOT / path).read_bytes()) for path in paths}


class ReplacementStudy(base.Study):
    def configure_runtime_policy(self, policy):
        return policy.model_copy(
            update=dict(
                max_input_tokens=54000,
                phases=(
                    PhasePlan(
                        purpose="interpretation", input_tokens=40000, output_tokens=2048, timeout_seconds=45
                    ),
                    PhasePlan(
                        purpose="generation", input_tokens=14000, output_tokens=4096, timeout_seconds=75
                    ),
                ),
            )
        )

    def execute(self, workspace, run):
        if self.by_conversation[run.conversation_id]["arm"] != "M" or source_identity() != base.read(
            self.out / "candidate-source-identity.json"
        ):
            raise ValueError("memory_replacement_frozen_profile_identity")
        config = self.config
        config.interpretation_memory_lifecycle = True
        config.interpretation_state_replacements = True
        config.structural_scoped_clause_completion = False
        config.structural_source_corridor_completion = False
        config.refusal_protocol = "terminal-optional-v2"
        config.structural_context_tokenizer = "local-bge-v1"
        models = base.read(ROOT / ".runtime/models.json")
        config.structural_context_tokenizer_path = (
            Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
        )
        from citeweave.local_context_tokens import load

        load(str(config.structural_context_tokenizer_path.resolve()))
        self.observation_context.root = self.out / "runs" / str(run.id)
        base.save(
            self.observation_context.root / "effective-profile.json",
            dict(
                memory="current-v1",
                lifecycle=True,
                state_replacement="explicit-grounded-state-replacement-v2",
                retrieval="original",
                context_tokenizer="local-bge-v1",
                refusal_protocol="terminal-optional-v2",
                no_reviewed_interpretation=True,
                no_seeded_state=True,
            ),
        )
        try:
            return super().execute(workspace, run)
        finally:
            self.observation_context.root = None


def execute_command(study, command, destination):
    if command.get("mode") != "memory-turn" or type(command.get("round")) is not int:
        raise ValueError("frozen_memory_turn_required")
    cases = {case["id"]: case for case in study.spec["memory_replacement"]["cases"]}
    case = cases[command["id"]]
    index = command["round"]
    if not 1 <= index <= len(case["turns"]):
        raise ValueError("frozen_memory_round_required")
    if case["id"] == "MR02":
        gate = base.read(study.out / "mr01-live-gate.json")
        if gate["decision"] != "CONTINUE_TO_MR02":
            raise ValueError("memory_real_development_gate_required")
        for relative, checksum in gate["actual_result_sha256"].items():
            path = (study.out / relative).resolve()
            if not path.is_relative_to(study.out) or base.sha(path.read_bytes()) != checksum:
                raise ValueError("memory_live_gate_result_identity")
    parent = study.out / "lifecycle" / case["id"] / "M"
    path = parent / f"turn-{index:02}"
    if path.exists():
        raise ValueError("existing_actual_turn_never_resent")
    with base.client_for(study) as client:
        if index == 1:
            cid = base.new_conversation(client, f"memory-replacement-{case['id']}")
            head = None
            study.by_conversation[cid] = dict(arm="M", questions={q: case["family"] for q in case["turns"]})
        else:
            previous = parent / f"turn-{index - 1:02}"
            outcome = base.read(previous / "outcome.json")
            if outcome["status"] != "ACCEPTED":
                raise ValueError("previous_real_memory_turn_not_accepted")
            cid = UUID(outcome["conversation_id"])
            head = quality.head_at(previous)
            if head is None or cid not in study.by_conversation:
                raise ValueError("own_previous_actual_head_required")
        result = quality.durable_turn(
            study,
            client,
            path,
            cid,
            case["turns"][index - 1],
            case["family"],
            head,
            f"memory-replacement-{case['id']}-{index}",
        )
    base.save(destination / "turn-result.json", result)
    print(case["id"], "M", index, result["status"], flush=True)
    return result
