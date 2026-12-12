"""One approved eight-call state-use confirmation; no old slot is reused."""

from decimal import Decimal
from pathlib import Path

from benchmarks import memory_replacement as previous
from benchmarks import memory_study as base
from benchmarks import system_quality as quality
from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant
from citeweave.evaluation.foundation.settled_budget import SettledCampaignBudget, exposure
from citeweave.settings import ROOT


def spec():
    value = quality.frozen_spec()
    value["memory_replacement"] = base.read(ROOT / "benchmarks/memory_transition_cases.json")
    return value


def source_identity():
    paths = [
        "src/citeweave/history_relevance.py",
        "src/citeweave/settings.py",
        "src/citeweave/state_replacements.py",
        "src/citeweave/state_use_contract.py",
        "src/citeweave/state_actions.py",
        "src/citeweave/state_fact_writes.py",
        "src/citeweave/memory_lifecycle.py",
        "benchmarks/memory_transition_cases.json",
    ]
    return {path: base.sha((ROOT / path).read_bytes()) for path in paths}


def verified_history():
    authority = previous.verified_history()
    root = ROOT / ".runtime/memory-replacement-live-20261212"
    grant = RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
    budget = SettledCampaignBudget(root, grant)
    rows = budget.evidence()
    budget.check_unresolved(rows)
    reserved = [r for r in rows if r["kind"] == "RESERVED"]
    held = exposure(root, rows, reserved)
    if (
        len(reserved) != 9
        or held != Decimal("0.137642")
        or set(budget._states(rows).values()) != {"COMPLETED"}
        or not (root / "closed-phase.json").is_file()
    ):
        raise ValueError("state_use_prior_actual_budget_identity")
    return dict(
        prior_calls=199,
        prior_peak_usage_yuan="2.747546",
        maximum_new_calls=8,
        maximum_new_peak_exposure_yuan="0.65",
        shared_phase_peak_exposure_yuan="1.50",
        prior_shared_calls=49,
        prior_shared_peak_yuan="0.727576",
        old_unused_slot_not_repurposed=True,
        lifetime_calls=authority["lifetime_calls"],
        lifetime_safe_yuan=authority["lifetime_safe_yuan"],
        old_journals_unchanged=True,
    )


class TransitionStudy(base.Study):
    configure_runtime_policy = previous.ReplacementStudy.configure_runtime_policy

    def execute(self, workspace, run):
        if self.by_conversation[run.conversation_id]["arm"] != "M" or source_identity() != base.read(
            self.out / "candidate-source-identity.json"
        ):
            raise ValueError("state_use_frozen_source_identity")
        cfg = self.config
        cfg.interpretation_memory_lifecycle = cfg.interpretation_state_replacements = True
        cfg.interpretation_state_use_profile = "exclusive-v1"
        cfg.structural_scoped_clause_completion = cfg.structural_source_corridor_completion = False
        cfg.refusal_protocol = "terminal-optional-v2"
        cfg.structural_context_tokenizer = "local-bge-v1"
        models = base.read(ROOT / ".runtime/models.json")
        cfg.structural_context_tokenizer_path = (
            Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
        )
        from citeweave.local_context_tokens import load

        load(str(cfg.structural_context_tokenizer_path.resolve()))
        self.observation_context.root = self.out / "runs" / str(run.id)
        base.save(
            self.observation_context.root / "effective-profile.json",
            dict(
                memory="current-v1",
                lifecycle=True,
                state_replacement="explicit-grounded-state-replacement-v2",
                state_use="exclusive-state-use-v1",
                retrieval="original",
                no_reviewed_interpretation=True,
                no_seeded_state=True,
                context_tokenizer="local-bge-v1",
            ),
        )
        try:
            return super().execute(workspace, run)
        finally:
            self.observation_context.root = None


def execute_command(study, command, destination):
    return previous.execute_command(study, command, destination)
