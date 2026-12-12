"""Replay exposed actual ranked inputs through PG and the real local tokenizer.

Provider-free development diagnosis. Restores a verified owned DB dump, never
changes rankings or inserts future conversation state. Not an answer evaluation.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from benchmarks.memory_study import read, save
from citeweave.settings import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--traces", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=1, choices=range(1, 4))
    parser.add_argument("--source-corridors", action="store_true")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    private = read(args.configuration)
    os.environ.update({k: v for k, v in private.items() if k not in {"CW_DATABASE_URL", "DEEPSEEK_API_KEY"}})
    os.environ["DEEPSEEK_API_KEY"] = ""
    from citeweave.context_tokens import ContextTokenizer
    from citeweave.db import transaction
    from citeweave.evaluation.foundation.database_safety import owned_database, require_owned_database
    from citeweave.evidence_selection import select_evidence
    from citeweave.local_context_tokens import load
    from citeweave.local_research import configure_research
    from citeweave.model_client import ModelGateway
    from citeweave.query_evidence import StructuralCandidate, StructuralSnapshot
    from citeweave.settings import settings
    from citeweave.structural_repository import StructuralRepository
    from citeweave.trace import bounded_stage

    config = settings()
    configure_research(config)
    models = read(ROOT / ".runtime/models.json")
    tokenizer_path = Path(models["BAAI/bge-reranker-v2-m3"]["local_path"]) / "tokenizer.json"
    config.structural_context_tokenizer_path = tokenizer_path
    start = time.perf_counter()
    load(str(tokenizer_path.resolve()))
    load_ms = (time.perf_counter() - start) * 1000
    checkpoint = read(args.checkpoint / "resume.private.json")
    dump = args.checkpoint / "database.private.dump"
    if hashlib.sha256(dump.read_bytes()).hexdigest() != checkpoint["dump_sha256"]:
        raise ValueError("probe_checkpoint_identity")
    config.blob_root = Path(checkpoint["blob_root"])
    sys.path.insert(0, str(ROOT / "scripts"))
    from ci_owned_services import check

    resource = read(args.configuration.parent / "resource-postgres.json")
    check(resource)
    rows = []
    with owned_database(private["CW_TEST_POSTGRES_ADMIN_URL"]) as db:
        with dump.open("rb") as source:
            result = subprocess.run(
                [
                    "docker",
                    "exec",
                    "-i",
                    resource["id"],
                    "pg_restore",
                    "-U",
                    "postgres",
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--exit-on-error",
                    "--dbname",
                    db.name,
                ],
                stdin=source,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=90,
            )
        if result.returncode:
            raise ValueError("probe_restore_failed_body_withheld")
        with transaction() as session:
            require_owned_database(session.connection())
            from sqlalchemy import text

            accepted = [
                dict(row)
                for row in session.execute(
                    text("SELECT id,run_id,conversation_id,state,result FROM cw5_acceptances ORDER BY id")
                ).mappings()
            ]
        state_hash = hashlib.sha256(
            json.dumps(accepted, sort_keys=True, ensure_ascii=False, default=str).encode("utf8")
        ).hexdigest()
        if state_hash != checkpoint["acceptance_sha256"]:
            raise ValueError("probe_acceptance_identity")
        save(
            args.out / "restored-acceptances.json",
            dict(accepted_rows=len(accepted), acceptance_sha256=state_hash, identity="EXACT_ACTUAL_RESTORE"),
        )
        for trace in args.traces:
            value = read(trace)
            snapshot = StructuralSnapshot.model_validate(value["snapshot"])
            repository = StructuralRepository(snapshot)
            repository.builds()
            ordered = value["ordered"]
            children = repository.children(set(ordered))
            atoms = repository.atoms({eid for c in children.values() for eid in c["span_ids"]})
            for repeat in range(args.repeats):
                modes = (
                    ("baseline-local", "corridor-local")
                    if args.source_corridors
                    else ("gateway", "local-bge-v1")
                )
                for mode in modes if repeat % 2 == 0 else modes[::-1]:
                    candidates = {
                        c["child_id"]: StructuralCandidate.model_validate(c) for c in value["candidates"]
                    }
                    config.structural_context_tokenizer = "local-bge-v1" if args.source_corridors else mode
                    config.structural_scoped_clause_completion = False
                    config.structural_source_corridor_completion = mode == "corridor-local"
                    calls = []
                    gateway = ModelGateway()
                    original = gateway.call

                    def observed(route, body):
                        started = time.perf_counter()
                        response = original(route, body)
                        calls.append(
                            dict(
                                route=route,
                                ms=(time.perf_counter() - started) * 1000,
                                texts=body.get("texts"),
                                response=response,
                            )
                        )
                        return response

                    gateway.call = observed
                    started = time.perf_counter()
                    pack, error = None, None
                    try:
                        with bounded_stage(2):
                            _, pack = select_evidence(
                                ordered,
                                candidates,
                                children,
                                repository,
                                ContextTokenizer(gateway),
                                seed_atoms=atoms,
                                fallback_paragraph_completion=True,
                                paragraph_budget_order=True,
                                native_parent_completion=True,
                                native_source_identity=True,
                            )
                            if args.source_corridors:
                                from citeweave.source_corridors import REVISION, verify

                                for receipt in pack.decisions:
                                    if receipt.get("reason") == REVISION:
                                        verify(
                                            repository,
                                            pack,
                                            {i: children[i] for i in pack.seed_child_ids},
                                            receipt,
                                        )
                    except (TimeoutError, ValueError) as exc:
                        error = type(exc).__name__ + (":" + str(exc) if isinstance(exc, ValueError) else "")
                    item = dict(
                        trace=str(trace),
                        repeat=repeat,
                        mode=mode,
                        elapsed_ms=(time.perf_counter() - started) * 1000,
                        error=error,
                        pack_sha256=hashlib.sha256(pack.prompt_json.encode()).hexdigest() if pack else None,
                        tokens=pack.serialized_tokens if pack else None,
                        gateway_calls=len(calls),
                        actual_calls=calls,
                        pack=pack.model_dump(mode="json") if pack else None,
                    )
                    rows.append(item)
                    save(
                        args.out / "actual-probe.json",
                        dict(
                            kind="PROVIDER_FREE_EXPOSED_RANK_REPLAY_NOT_PRODUCT_ANSWER",
                            tokenizer_cold_load_ms=load_ms,
                            rows=rows,
                        ),
                    )
                    print(
                        json.dumps({k: v for k, v in item.items() if k not in {"actual_calls", "pack"}}),
                        flush=True,
                    )


if __name__ == "__main__":
    main()
