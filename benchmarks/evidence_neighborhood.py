"""Second bounded Evidence iteration; shared tokenizer and original Memory."""

from decimal import Decimal
from pathlib import Path

from benchmarks import memory_study as base
from benchmarks import system_quality as quality
from benchmarks.evidence_microstudy import spec as micro_spec
from benchmarks.evidence_microstudy import verified_history as prior_history
from citeweave.evaluation.foundation.settled_budget import exposure
from citeweave.settings import ROOT

ARMS = {"T": "current-v1", "U": "current-v1"}
base.PROFILE.update(ARMS)
CASES = ROOT / "benchmarks/evidence_neighborhood_cases.json"


def spec():
    value = micro_spec()
    value["neighborhood"] = base.read(CASES)
    value["micro_cases"].extend(value["neighborhood"]["cases"])
    return value


def source_identity():
    paths = [
        "src/citeweave/source_corridors.py",
        "src/citeweave/evidence_selection.py",
        "src/citeweave/conversation_evidence_pg.py",
        "src/citeweave/local_context_tokens.py",
    ]
    return {p: base.sha((ROOT / p).read_bytes()) for p in paths}


def verified_history():
    old = prior_history()
    from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant

    root = ROOT / ".runtime/evidence-micro-20261212"
    grant = RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
    rows = base.StudyBudget(root, grant).evidence()
    reserved = [r for r in rows if r["kind"] == "RESERVED"]
    held = exposure(root, rows, reserved)
    if (
        len(reserved) != 24
        or held != Decimal("0.318416")
        or any(s != "COMPLETED" for s in base.StudyBudget._states(rows).values())
    ):
        raise ValueError("neighborhood_prior_actual_identity")
    return dict(
        prior_calls=old["prior_calls"] + 24,
        prior_peak_usage_yuan=str(Decimal(old["prior_peak_usage_yuan"]) + held),
        maximum_new_calls=16,
        maximum_new_peak_exposure_yuan=str(Decimal("1.50") - held),
        shared_phase_call_limit=40,
        shared_phase_peak_exposure_yuan="1.50",
        lifetime_calls=300,
        lifetime_safe_yuan="10",
        old_journals_unchanged=True,
    )


class NeighborhoodStudy(base.Study):
    def execute(self, workspace, run):
        arm = self.by_conversation[run.conversation_id]["arm"]
        if arm not in ARMS or source_identity() != base.read(self.out / "candidate-source-identity.json"):
            raise ValueError("neighborhood_frozen_profile_identity")
        self.config.interpretation_memory_lifecycle = False
        self.config.refusal_protocol = "terminal-optional-v2"
        self.config.structural_scoped_clause_completion = False
        self.config.structural_source_corridor_completion = arm == "U"
        self.config.structural_context_tokenizer = "local-bge-v1"
        models = base.read(ROOT / ".runtime/models.json")
        self.config.structural_context_tokenizer_path = (
            Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
        )
        from citeweave.local_context_tokens import load

        load(str(self.config.structural_context_tokenizer_path.resolve()))
        self.observation_context.root = self.out / "runs" / str(run.id)
        base.save(
            self.observation_context.root / "effective-profile.json",
            dict(
                arm=arm,
                memory="current-v1",
                lifecycle=False,
                refusal_protocol="terminal-optional-v2",
                retrieval="bounded_ranked_source_corridor_v1" if arm == "U" else "original",
                original_seeds=True,
                original_pack_retained=True,
                context_tokenizer="local-bge-v1",
            ),
        )
        try:
            return super().execute(workspace, run)
        finally:
            self.observation_context.root = None


def execute_command(study, command, destination):
    if command["mode"] != "cases":
        raise ValueError("neighborhood_command_not_authorized")
    frozen = study.spec["neighborhood"]
    by_id = {c["id"]: c for c in study.spec["micro_cases"]}
    rows = []
    for identity in command["ids"]:
        if identity not in frozen["schedule"] or command["arms"] != frozen["schedule"][identity]:
            raise ValueError("neighborhood_schedule_not_frozen")
        if identity in frozen["confirmation"]:
            gate = base.read(study.out / "development-gate.json")
            if gate["decision"] != "CONTINUE_TO_FROZEN_CONFIRMATION":
                raise ValueError("neighborhood_development_benefit_not_established")
            expected = {f"positions/{cid}/{arm}/result.json" for cid in frozen["development"] for arm in ARMS}
            if set(gate["actual_result_sha256"]) != expected or any(
                base.sha((study.out / p).read_bytes()) != sha
                for p, sha in gate["actual_result_sha256"].items()
            ):
                raise ValueError("neighborhood_development_gate_identity")
        for arm in command["arms"]:
            rows.append(quality.case_run(study, by_id[identity], arm))
            base.save(destination / "matrix.json", rows)
    return rows
