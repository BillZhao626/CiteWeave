"""Small independent Evidence study; original Memory in every arm."""

from decimal import Decimal
from pathlib import Path

from benchmarks import memory_study as base
from benchmarks import system_quality as quality
from citeweave.evaluation.foundation.settled_budget import exposure
from citeweave.settings import ROOT

ARMS = {"A": "current-v1", "T": "current-v1", "E": "current-v1"}
base.PROFILE.update(ARMS)


def spec():
    value = quality.frozen_spec()
    micro = base.read(ROOT / "benchmarks/evidence_microstudy_cases.json")
    value["sources"].update(micro["sources"])
    value["micro_cases"] = micro["cases"]
    return value


def verified_history():
    total, calls = Decimal(0), 0
    for name in (
        "system-quality",
        "system-quality-final",
        "system-quality-verified",
        "system-quality-boundary",
    ):
        root = ROOT / ".runtime" / name
        from citeweave.evaluation.foundation.e2_budget import RecoveryCampaignGrant

        grant = RecoveryCampaignGrant.model_validate(base.read(root / "grant.json"))
        rows = base.StudyBudget(root, grant).evidence()
        reserved = [r for r in rows if r["kind"] == "RESERVED"]
        if any(s != "COMPLETED" for s in base.StudyBudget._states(rows).values()):
            raise ValueError("micro_prior_external_outcome_not_settled")
        total += exposure(root, rows, reserved)
        calls += len(reserved)
    if calls != 150 or total != Decimal("2.019970") or total + Decimal("1.50") > 10:
        raise ValueError("micro_prior_authorization_identity")
    return dict(
        prior_calls=calls,
        prior_peak_usage_yuan=str(total),
        maximum_new_calls=24,
        maximum_new_peak_exposure_yuan="1.50",
        lifetime_calls=300,
        lifetime_safe_yuan="10",
        old_journals_unchanged=True,
    )


class MicroStudy(base.Study):
    def execute(self, workspace, run):
        arm = self.by_conversation[run.conversation_id]["arm"]
        if arm not in ARMS:
            raise ValueError("micro_profile_not_authorized")
        self.config.interpretation_memory_lifecycle = False
        self.config.structural_scoped_clause_completion = arm == "E"
        self.config.structural_ordinary_seed_profile = "adjacent-ranked-v1"
        self.config.structural_context_tokenizer = "gateway" if arm == "A" else "local-bge-v1"
        models = base.read(ROOT / ".runtime/models.json")
        self.config.structural_context_tokenizer_path = (
            Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
        )
        if arm != "A":
            from citeweave.local_context_tokens import load

            load(str(self.config.structural_context_tokenizer_path.resolve()))
        self.observation_context.root = self.out / "runs" / str(run.id)
        base.save(
            self.observation_context.root / "effective-profile.json",
            dict(
                arm=arm,
                memory="current-v1",
                lifecycle=False,
                retrieval="adjacent-ranked-v1" if arm == "E" else "original",
                context_tokenizer=self.config.structural_context_tokenizer,
            ),
        )
        try:
            return super().execute(workspace, run)
        finally:
            self.observation_context.root = None


def execute_command(study, command, destination):
    if command["mode"] == "install-confirmation-source":
        original = study.spec["sources"]
        study.spec["sources"] = {"asyncio": original["asyncio"]}
        try:
            with base.client_for(study) as client:
                base.install_sources(study, client, base.read(study.args.rights))
        finally:
            study.spec["sources"] = original
        return dict(kind="LICENSED_OFFICIAL_SOURCE_INSTALLED_NO_PRODUCT_MODEL_CALL")
    if command["mode"] != "cases":
        raise ValueError("micro_command_not_authorized")
    chosen = command["ids"]
    by_id = {
        c["id"]: c for c in study.spec["historical"] + study.spec["confirmation"] + study.spec["micro_cases"]
    }
    allowed = base.read(ROOT / "benchmarks/evidence_microstudy_cases.json")["schedule"]
    rows = []
    for identity in chosen:
        if identity not in allowed or command["arms"] != allowed[identity]:
            raise ValueError("micro_schedule_not_frozen")
        for arm in command["arms"]:
            rows.append(quality.case_run(study, by_id[identity], arm))
            base.save(destination / "matrix.json", rows)
    return rows
