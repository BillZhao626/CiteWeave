"""Provider-free replay of exact actual ranks against a read-only owned product DB.

No provider object, new Run, grant, database restore or answer generation exists
in this probe. Candidate contexts are measured separately from actual old answers.
"""

import argparse
import hashlib
import json
import time
import zipfile
from pathlib import Path
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from benchmarks.memory_study import read, save
from citeweave.answering import citation_for
from citeweave.conversation_evidence import CurrentEvidence, validate_evidence
from citeweave.evidence_selection import select_evidence
from citeweave.local_context_tokens import count, load
from citeweave.local_research import configure_research
from citeweave.query_evidence import StructuralCandidate, StructuralSnapshot
from citeweave.settings import ROOT, settings
from citeweave.source_corridor_sentence import REVISION, verify
from citeweave.source_corridors import REVISION as CORRIDOR_REVISION
from citeweave.source_corridors import verify as verify_corridor
from citeweave.structural_repository import StructuralRepository
from citeweave.trace import bounded_stage


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--service", type=Path, required=True)
    parser.add_argument("--traces", type=Path, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if ".runtime" not in args.out.resolve().parts or len(args.traces) > 8:
        raise ValueError("new_ignored_output_and_at_most_eight_traces_required")
    args.out.mkdir(parents=True, exist_ok=False)
    config = settings()
    configure_research(config)
    config.structural_scoped_clause_completion = False
    config.structural_source_corridor_completion = True
    config.refusal_protocol = "terminal-optional-v2"
    tokenizer = Path(read(ROOT / ".runtime/models.json")["BAAI/bge-reranker-v2-m3"]["local_path"])
    tokenizer /= "tokenizer.json"
    load(str(tokenizer.resolve()))

    class LocalTokens:
        def count(self, texts):
            return count(texts, tokenizer)

    private, service = read(args.configuration), read(args.service)
    url = make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=service["database"])
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    rows = []
    try:
        with Session(engine) as db, db.begin():
            db.execute(text("SET TRANSACTION READ ONLY"))
            owner = db.scalar(
                text(
                    "SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
                )
            )
            if not (owner or "").startswith("citeweave-evaluation-owner:"):
                raise ValueError("owned_product_database_required")
            for path in args.traces:
                actual = read(path)
                snapshot = StructuralSnapshot.model_validate(actual["snapshot"])
                repository = StructuralRepository(snapshot, session=db)
                repository.builds()
                children = repository.children(set(actual["ordered"]))
                atoms = repository.atoms({eid for c in children.values() for eid in c["span_ids"]})
                packs, durations = {}, {}
                for mode in ("retained", "sentence"):
                    config.structural_source_corridor_sentence_completion = mode == "sentence"
                    candidates = {
                        c["child_id"]: StructuralCandidate.model_validate(c) for c in actual["candidates"]
                    }
                    started = time.perf_counter()
                    with bounded_stage(2):
                        _, pack = select_evidence(
                            actual["ordered"],
                            candidates,
                            children,
                            repository,
                            LocalTokens(),
                            seed_atoms=atoms,
                            fallback_paragraph_completion=True,
                            paragraph_budget_order=True,
                            native_parent_completion=True,
                            native_source_identity=True,
                        )
                        for receipt in pack.decisions:
                            if receipt.get("reason") == CORRIDOR_REVISION:
                                verify_corridor(repository, pack, children, receipt)
                            elif receipt.get("reason") == REVISION:
                                verify(repository, pack, receipt)
                    durations[mode] = round(1000 * (time.perf_counter() - started), 3)
                    selected = repository.atoms({s.evidence_id for s in pack.spans})
                    citations = tuple(
                        citation_for(selected[s.evidence_id], s.label, session=db) for s in pack.spans
                    )
                    material = CurrentEvidence(snapshot=snapshot, pack=pack, citations=citations)
                    from citeweave.conversation_contract import Scope

                    validate_evidence(
                        UUID(snapshot.workspace_id),
                        Scope(
                            kb_id=snapshot.kb_id, version_ids=tuple(b.version_id for b in snapshot.bindings)
                        ),
                        material,
                    )
                    packs[mode] = material.model_dump(mode="json")
                before, after = (packs[m]["pack"] for m in ("retained", "sentence"))
                old = [s["evidence_id"] for s in before["spans"]]
                new = [s["evidence_id"] for s in after["spans"]]

                def identities(values, key):
                    return {v[key]: {k: item for k, item in v.items() if k != "label"} for v in values}

                old_spans, new_spans = (identities(p["spans"], "evidence_id") for p in (before, after))
                old_cites, new_cites = (
                    identities(packs[m]["citations"], "evidence_id") for m in ("retained", "sentence")
                )
                run_id = path.parent.parent.name
                accepted = db.execute(
                    text("SELECT result FROM cw5_acceptances WHERE run_id=:run"), {"run": UUID(run_id)}
                ).scalar_one_or_none()
                row = dict(
                    trace=str(path.resolve()),
                    trace_sha256=sha(path.read_bytes()),
                    run_id=run_id,
                    query=actual["query"],
                    full_rank_order=actual["ordered"],
                    original_actual_pack=actual["pack"],
                    retained_prompt_exact=before["prompt_json"] == actual["pack"]["prompt_json"],
                    retained_pack_exact=before == actual["pack"],
                    seeds_unchanged=before["seed_child_ids"] == after["seed_child_ids"],
                    original_spans_and_labels_exact=before["spans"] == after["spans"][: len(old)],
                    original_citations_exact=packs["retained"]["citations"]
                    == packs["sentence"]["citations"][: len(old)],
                    original_span_identities_preserved=all(
                        new_spans.get(k) == v for k, v in old_spans.items()
                    ),
                    original_physical_citations_preserved=all(
                        new_cites.get(k) == v for k, v in old_cites.items()
                    ),
                    label_reassignments=[
                        dict(evidence_id=s["evidence_id"], old_label=s["label"], new_label=t["label"])
                        for s in before["spans"]
                        for t in after["spans"]
                        if s["evidence_id"] == t["evidence_id"] and s["label"] != t["label"]
                    ],
                    added_evidence_ids=[e for e in new if e not in old],
                    tokens=[before["serialized_tokens"], after["serialized_tokens"]],
                    characters=[before["serialized_chars"], after["serialized_chars"]],
                    measured_local_ms=durations,
                    source_reproof="REAL_READ_ONLY_POSTGRES_AND_PRODUCTION_PREGENERATION_VALIDATION",
                    actual_prior_accepted_result=accepted,
                    candidate_answer=None,
                    candidate_answer_status="NOT_GENERATED_NO_MODEL_AUTHORIZATION",
                    materials=packs,
                )
                rows.append(row)
                save(args.out / "report.json", dict(provider_requests=0, new_safe_cost_yuan="0", rows=rows))
                print(
                    json.dumps(
                        {
                            k: row[k]
                            for k in (
                                "run_id",
                                "retained_pack_exact",
                                "seeds_unchanged",
                                "original_spans_and_labels_exact",
                                "added_evidence_ids",
                                "tokens",
                                "measured_local_ms",
                            )
                        }
                    )
                )
    finally:
        engine.dispose()
    lines = [
        "# Provider-free actual source-corridor comparison",
        "",
        "These are exposed development inputs, not new answer-quality results. No model calls, new Runs or Acceptances.",
        "Every original answer and failure remains unchanged. Candidate answers are absent.",
    ]
    for row in rows:
        lines += [
            "",
            f"## {row['run_id']}",
            "",
            row["query"],
            "",
            "Actual prior accepted result (null means not published):",
            "```json",
            json.dumps(row["actual_prior_accepted_result"], ensure_ascii=False, indent=2),
            "```",
            "",
            "Candidate answer: NOT GENERATED. Final correctness, publication, model latency and model cost are unmeasured.",
        ]
        for mode, material in row["materials"].items():
            lines += [
                "",
                f"### {mode}: complete actual assembled context and physical citations",
                "",
                "```json",
                json.dumps(material, ensure_ascii=False, indent=2),
                "```",
            ]
    (args.out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    manifest = {p.name: sha(p.read_bytes()) for p in args.out.iterdir() if p.is_file()}
    save(args.out / "hash-manifest.json", manifest)
    with zipfile.ZipFile(args.out / "source-corridor-sentence.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in [*manifest, "hash-manifest.json"]:
            bundle.write(args.out / name, name)
    with zipfile.ZipFile(args.out / "source-corridor-sentence.zip") as bundle:
        if bundle.testzip() or any(sha(bundle.read(n)) != h for n, h in manifest.items()):
            raise ValueError("portable_report_hash_mismatch")
    if not all(
        r["retained_pack_exact"]
        and r["original_span_identities_preserved"]
        and r["original_physical_citations_preserved"]
        for r in rows
    ):
        raise ValueError("retained_profile_or_original_identity_regression")


if __name__ == "__main__":
    main()
