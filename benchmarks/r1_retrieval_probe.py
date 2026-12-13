"""Provider-free mechanism screen on exposed actual ranks; no answer claims."""

import argparse
import time
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from benchmarks import memory_study as base
from citeweave.evidence_selection import select_evidence
from citeweave.local_context_tokens import count, load
from citeweave.local_research import configure_research
from citeweave.query_evidence import StructuralCandidate, StructuralSnapshot
from citeweave.ranked_paragraph_context import REVISION, verify
from citeweave.settings import ROOT, settings
from citeweave.source_corridor_sentence import REVISION as SENTENCE
from citeweave.source_corridor_sentence import verify as verify_sentence
from citeweave.source_corridors import REVISION as CORRIDOR
from citeweave.source_corridors import verify as verify_corridor
from citeweave.structural_repository import StructuralRepository


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("configuration", "service", "previous-probe", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--extra-trace", type=Path, nargs="*", default=[])
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    config = settings()
    configure_research(config)
    config.structural_source_corridor_completion = True
    config.structural_scoped_clause_completion = False
    tokenizer = (
        Path(base.read(ROOT / ".runtime/models.json")["BAAI/bge-reranker-v2-m3"]["local_path"])
        / "tokenizer.json"
    )
    load(str(tokenizer.resolve()))

    class Tokens:
        def count(self, texts):
            return count(texts, tokenizer)

    private, service = base.read(args.configuration), base.read(args.service)
    engine = create_engine(make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=service["database"]))
    rows = []
    with Session(engine) as db, db.begin():
        db.execute(text("SET TRANSACTION READ ONLY"))
        sources = [dict(old, exact="retained") for old in base.read(args.previous_probe)["rows"]]
        sources.extend(dict(trace=str(path), exact="ranked-paragraph") for path in args.extra_trace)
        for old in sources:
            actual = base.read(Path(old["trace"]))
            repo = StructuralRepository(StructuralSnapshot.model_validate(actual["snapshot"]), session=db)
            repo.builds()
            children = repo.children(set(actual["ordered"]))
            atoms = repo.atoms({e for c in children.values() for e in c["span_ids"]})
            row = dict(
                query=actual["query"], trace_sha256=base.sha(Path(old["trace"]).read_bytes()), modes={}
            )
            for mode in ("retained", "sentence", "ranked-paragraph", "ranked-paragraph-v2"):
                config.structural_source_corridor_sentence_completion = mode != "retained"
                config.structural_ranked_paragraph_completion = mode.startswith("ranked-paragraph")
                config.structural_ranked_paragraph_admissions = 3 if mode.endswith("-v2") else 2
                candidates = {
                    c["child_id"]: StructuralCandidate.model_validate(c) for c in actual["candidates"]
                }
                started = time.perf_counter()
                _, pack = select_evidence(
                    actual["ordered"],
                    candidates,
                    children,
                    repo,
                    Tokens(),
                    seed_atoms=atoms,
                    fallback_paragraph_completion=True,
                    paragraph_budget_order=True,
                    native_parent_completion=True,
                    native_source_identity=True,
                )
                for receipt in pack.decisions:
                    if receipt.get("reason") == REVISION:
                        verify(repo, pack, receipt)
                    elif receipt.get("reason") == CORRIDOR:
                        verify_corridor(repo, pack, children, receipt)
                    elif receipt.get("reason") == SENTENCE:
                        verify_sentence(repo, pack, receipt)
                value = pack.model_dump(mode="json")
                if mode == old["exact"] and value != actual["pack"]:
                    raise ValueError("r1_retained_actual_pack_mismatch")
                row["modes"][mode] = dict(pack=value, ms=round((time.perf_counter() - started) * 1000, 3))
            before, after = [row["modes"][m]["pack"] for m in ("ranked-paragraph", "ranked-paragraph-v2")]
            if not {s["evidence_id"] for s in before["spans"]} <= {s["evidence_id"] for s in after["spans"]}:
                raise ValueError("r1_second_candidate_lost_first_candidate_evidence")
            rows.append(row)
            base.save(
                args.out / "probe.json", dict(provider_requests=0, answer_quality="NOT_MEASURED", rows=rows)
            )
            print(
                "PROBE",
                actual["query"][:24],
                [
                    (m, len(v["pack"]["spans"]), v["pack"]["serialized_tokens"])
                    for m, v in row["modes"].items()
                ],
                flush=True,
            )
    engine.dispose()


if __name__ == "__main__":
    main()
