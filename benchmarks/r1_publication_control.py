"""Read-only reproof of one actual unpublished browser draft; NEVER accept it."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from uuid import UUID

from sqlalchemy import text

from benchmarks import cw01_closure as closure
from benchmarks import memory_study as base
from benchmarks import product_candidate as product
from citeweave.answering import citation_for, validate_citations
from citeweave.conversation_contract import Admission, CoreConflict
from citeweave.conversation_evidence import CurrentEvidence, assemble, make_result
from citeweave.conversation_evidence_pg import validate_durable_result
from citeweave.conversation_history import HistorySelection
from citeweave.conversation_interpretation import (
    InterpretationInput,
    NavigationInterpretationDraft,
    interpret,
)
from citeweave.db import transaction
from citeweave.query_evidence import EvidencePack, StructuralSnapshot
from citeweave.schemas import Answer
from citeweave.settings import ROOT, settings
from citeweave.structural_repository import StructuralRepository


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--run", type=UUID, required=True)
    args = parser.parse_args()
    root = args.campaign
    private = base.read(root / "configuration-private.json")
    os.environ.update({k: v for k, v in private.items() if k not in {"CW_DATABASE_URL", "DEEPSEEK_API_KEY"}})
    settings.cache_clear()
    config = settings()
    product.configure(config, "combined")
    config.structural_source_corridor_sentence_completion = True
    config.structural_ranked_paragraph_completion = True
    config.structural_ranked_paragraph_admissions = 3
    run = root / "runs" / str(args.run)
    actual = base.read(next((run / "retrieval").glob("*.json")))
    recorded = base.read(ROOT / ".runtime/interpretation-context" / str(args.run) / "receipt.json")
    old = subprocess.run(
        ["git", "show", "aca2800:src/citeweave/conversation_evidence_pg.py"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    ).stdout.decode("utf8")
    namespace = {"__name__": "citeweave._frozen_r1_publication"}
    exec(compile(old, "frozen_aca2800_publication", "exec"), namespace)
    closure.CAMPAIGN = root
    controls = []
    with closure.campaign_database(private["CW_TEST_POSTGRES_ADMIN_URL"], True), transaction() as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        row = (
            db.execute(
                text(
                    "SELECT r.conversation_id,r.turn_id,t.request,r.status FROM cw5_runs r JOIN cw5_turns t ON t.id=r.turn_id WHERE r.id=:r"
                ),
                dict(r=args.run),
            )
            .mappings()
            .one()
        )
        native = db.execute(
            text("SELECT candidate_text FROM cw7_native_candidates WHERE conversation_run_id=:r"),
            dict(r=args.run),
        ).scalar_one()
        workspace = UUID(actual["snapshot"]["workspace_id"])
        context = InterpretationInput(
            conversation_id=row["conversation_id"],
            turn_id=row["turn_id"],
            request=Admission.model_validate(row["request"]),
            history=HistorySelection.model_validate(recorded["resolved_history"]),
        )
        draft = NavigationInterpretationDraft.model_validate(recorded["navigation_draft"])
        decision = interpret(context, draft=draft)
        snapshot, pack = (
            StructuralSnapshot.model_validate(actual["snapshot"]),
            EvidencePack.model_validate(actual["pack"]),
        )
        repo = StructuralRepository(snapshot, session=db)
        atoms = repo.atoms({s.evidence_id for s in pack.spans})
        citations = tuple(citation_for(atoms[s.evidence_id], s.label, session=db) for s in pack.spans)
        material = CurrentEvidence(snapshot=snapshot, pack=pack, citations=citations)
        assembled = assemble(workspace, args.run, context, decision, material, max_input_bytes=65536)
        answer = Answer(
            run_id=args.run,
            text=native,
            citations=validate_citations(native, citations),
            prompt_version="answer-evidence-first-v1",
        )
        result = make_result(assembled, answer)
        for name, validator, enabled, cap, expected in [
            (
                "exact_old_validator",
                namespace["validate_durable_result"],
                True,
                3,
                "documentary_scope_or_pack_conflict",
            ),
            ("corrected_validator", validate_durable_result, True, 3, None),
            (
                "disabled_profile",
                validate_durable_result,
                False,
                3,
                "documentary_ranked_paragraph_not_enabled",
            ),
            (
                "late_cap_rollback",
                validate_durable_result,
                True,
                2,
                "documentary_ranked_paragraph_not_enabled",
            ),
        ]:
            config.structural_ranked_paragraph_completion, config.structural_ranked_paragraph_admissions = (
                enabled,
                cap,
            )
            failure = None
            try:
                validator(db, workspace, args.run, context, decision, result)
            except CoreConflict as exc:
                failure = str(exc)
            if failure != expected:
                raise ValueError("r1_readonly_publication_control_unexpected_" + name + "_" + str(failure))
            controls.append(dict(name=name, observed=failure or "VALIDATED_ONLY_NOT_PUBLISHED"))
        final_status = db.scalar(text("SELECT status FROM cw5_runs WHERE id=:r"), dict(r=args.run))
        accepted = db.scalar(text("SELECT count(*) FROM cw5_acceptances WHERE run_id=:r"), dict(r=args.run))
        if final_status != row["status"] or accepted:
            raise ValueError("r1_readonly_control_changed_original_failure")
    base.save(
        root / "publication-adapter-readonly-control.json",
        dict(
            run_id=str(args.run),
            provider_requests=0,
            database_writes=0,
            original_status_unchanged=final_status,
            acceptances=accepted,
            controls=controls,
            actual_pack_sha256=base.sha(json.dumps(actual["pack"], sort_keys=True).encode()),
        ),
    )
    print("R1_READONLY_PUBLICATION_CONTROLS", len(controls), "ORIGINAL_UNKNOWN_UNCHANGED", flush=True)


if __name__ == "__main__":
    main()
