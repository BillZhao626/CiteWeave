"""Read-only local PG/Qdrant and actual native-draft Acceptance controls.

No service startup, rebuilding, model call, Run creation or Acceptance write.
Private configuration is read in-process; URLs and exceptions are not printed.
"""

import argparse
import json
import subprocess
import types
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from benchmarks.research_diagnosis import Receipts, evidence_oracle, providers, require_checkout
from citeweave.answering import citation_for, validate_citations
from citeweave.conversation_contract import Admission, CoreConflict
from citeweave.conversation_evidence import CurrentEvidence, assemble, make_result
from citeweave.conversation_evidence_pg import validate_durable_result
from citeweave.conversation_history import HistoryQuery, HistorySelection
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.domain import IndexRow, RetrievalChildRow, VersionRow
from citeweave.evidence_selection import EvidencePack
from citeweave.history_relevance import CandidateHistory, resolve_response
from citeweave.local_research import configure_research
from citeweave.navigation_contract import NavigationCatalogue
from citeweave.query_evidence import StructuralSnapshot
from citeweave.schemas import Answer
from citeweave.settings import settings
from citeweave.structural_repository import StructuralRepository


def counts(db):
    return {
        table: db.scalar(text(f"SELECT count(*) FROM {table}"))
        for table in ("cw5_acceptances", "cw5_turns", "cw5_runs")
    }


def reassemble(receipts, root, db, tokenizer, diagnosis):
    from citeweave.evidence_selection import select_evidence
    from citeweave.local_context_tokens import count
    from citeweave.query_evidence import StructuralCandidate
    from citeweave.ranked_paragraph_context import REVISION as PARAGRAPH
    from citeweave.ranked_paragraph_context import verify as verify_paragraph
    from citeweave.source_corridor_sentence import REVISION as SENTENCE
    from citeweave.source_corridor_sentence import verify as verify_sentence
    from citeweave.source_corridors import REVISION as CORRIDOR
    from citeweave.source_corridors import verify as verify_corridor

    class Tokens:
        def count(self, texts):
            return count(texts, tokenizer)

    rows = []
    for case, arm in (
        ("RC02", "baseline"),
        ("RC02", "mechanism-1"),
        ("RC02", "mechanism-2"),
        ("RC03", "baseline"),
        ("RC03", "mechanism-1"),
        ("ASY05", "baseline-fixed-intent"),
        ("ASY05", "sentence"),
    ):
        outcome = receipts.json(root / "positions" / case / arm / "outcome.json")
        trace = receipts.json(next((root / "runs" / outcome["run_id"] / "retrieval").glob("*.json")))
        repo = StructuralRepository(StructuralSnapshot.model_validate(trace["snapshot"]), session=db)
        repo.builds()
        children = repo.children(set(trace["ordered"]))
        atoms = repo.atoms({eid for c in children.values() for eid in c["span_ids"]})
        config = settings()
        reasons = {d.get("reason") for d in trace["pack"]["decisions"]}
        config.structural_ranked_paragraph_completion = PARAGRAPH in reasons
        config.structural_source_corridor_sentence_completion = SENTENCE in reasons
        config.structural_ranked_paragraph_admissions = 3 if arm == "mechanism-2" else 2
        _, pack = select_evidence(
            trace["ordered"],
            {c["child_id"]: StructuralCandidate.model_validate(c) for c in trace["candidates"]},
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
            reason = receipt.get("reason")
            if reason == PARAGRAPH:
                verify_paragraph(repo, pack, receipt)
            elif reason == CORRIDOR:
                verify_corridor(repo, pack, children, receipt)
            elif reason == SENTENCE:
                verify_sentence(repo, pack, receipt)
        row = dict(
            case=case,
            arm=arm,
            exact_pack=pack.model_dump(mode="json") == trace["pack"],
            atoms=len(pack.spans),
            bge_proxy=pack.serialized_tokens,
        )
        if diagnosis:
            oracle = next(
                (o for o in diagnosis.get("evidence_oracles", []) if o["case"] == case and o["arm"] == arm),
                None,
            )
            if oracle:
                ids = oracle["diagnostic"]["source_oracle"]["evidence_ids"]
                actual = repo.atoms(set(ids))
                row["source_oracle_atoms_pg_exact"] = all(
                    actual[e].text == trace["atoms"][e]["text"] for e in ids
                )
                row["source_oracle_atom_count"] = len(ids)
                # The archived atom map is bounded by acquisition and can omit
                # a source tail. Read the FULL immutable PG source separately.
                artifact_ids = [UUID(b["artifact_id"]) for b in trace["snapshot"]["bindings"]]
                all_children = repo.children(
                    set(
                        str(v)
                        for v in db.scalars(
                            select(RetrievalChildRow.id).where(
                                RetrievalChildRow.artifact_id.in_(artifact_ids)
                            )
                        )
                    )
                )
                all_atoms = repo.atoms({eid for c in all_children.values() for eid in c["span_ids"]})
                full_trace = {
                    **trace,
                    "atoms": {
                        eid: dict(text=a.text, version_id=str(a.version_id), evidence=a.evidence)
                        for eid, a in all_atoms.items()
                    },
                }
                observed = next(r for r in diagnosis["retrieval"] if r["case"] == case and r["arm"] == arm)
                criterion = dict(groups=[dict(needles=g["needles"]) for g in observed["groups"]])
                writer = next(
                    p
                    for p in providers(receipts, root / "runs" / outcome["run_id"])
                    if p["purpose"] == "generation"
                )
                complete = evidence_oracle(full_trace, criterion, writer, tokenizer)["source_oracle"]
                complete["validity"] = (
                    "PG_IMMUTABLE_SOURCE_ATOMS; semantic condition review and new Writer still pending"
                )
                row["pg_source_oracle"] = complete
        rows.append(row)
    return rows


def acceptance_controls(receipts, root, db, out):
    position = root / "positions/BROWSER-ASY05/mechanism-2"
    outcome = receipts.json(position / "outcome.json")
    run_id = UUID(outcome["run_id"])
    run = root / "runs" / str(run_id)
    policy = receipts.json(run / "runtime-policy.json")
    trace = receipts.json(next((run / "retrieval").glob("*.json")))
    history = HistorySelection.model_validate(receipts.json(run / "history.json")["selection"])
    if history.candidates or history.state_projection or policy["request"]["expected_head"]:
        raise ValueError("independent_actual_context_required")
    run_view = receipts.json(position / "run.json")["body"]
    context = InterpretationInput(
        conversation_id=outcome["conversation_id"],
        turn_id=run_view["turn_id"],
        request=Admission.model_validate(policy["request"]),
        history=history,
    )
    calls = providers(receipts, run)
    interp = next(p for p in calls if p["purpose"] == "interpretation")
    declared = json.loads(interp["native"])
    if any(
        declared.get(k)
        for k in ("relevant_sources", "state_uses", "put", "facts", "navigation_queries", "corrections")
    ):
        raise ValueError("actual_independent_declaration_required")
    snapshot = StructuralSnapshot.model_validate(trace["snapshot"])
    pack = EvidencePack.model_validate(trace["pack"])
    repo = StructuralRepository(snapshot, session=db)
    atoms = repo.atoms({s.evidence_id for s in pack.spans})
    citations = tuple(citation_for(atoms[s.evidence_id], s.label, session=db) for s in pack.spans)
    material = CurrentEvidence(snapshot=snapshot, pack=pack, citations=citations)
    config = settings()
    configure_research(config)
    config.structural_source_corridor_completion = True
    config.structural_source_corridor_sentence_completion = True
    config.structural_ranked_paragraph_completion = True
    config.structural_ranked_paragraph_admissions = 3
    config.refusal_protocol = "terminal-optional-v2"
    config.interpretation_memory_lifecycle = True
    config.interpretation_state_replacements = True
    config.interpretation_state_use_profile = "exclusive-return-v2"
    config.interpretation_source_balanced_routes = True
    outline = interp["payloads"][0]["published_outline"]
    if outline["rows"]:
        raise ValueError("actual_empty_navigation_required")
    navigation = NavigationCatalogue(
        workspace_id=policy["workspace_id"],
        scope=context.request.scope,
        bindings=snapshot.bindings,
        nodes=(),
        omitted=outline["omitted"],
    )
    if navigation.model_payload() != outline:
        raise ValueError("actual_navigation_digest")
    query = HistoryQuery(
        scope=context.request.scope, expected_head=None, group_member_cap=policy["history_group_member_cap"]
    )
    final, draft, _ = resolve_response(
        interp["native"],
        context=context,
        candidates=CandidateHistory(query=query, history=history),
        navigation=navigation,
        run_id=uuid4(),
        clarification_profile="control-payload-v1",
    )
    decision = interpret(final, draft=draft)
    writer = next(p for p in calls if p["purpose"] == "generation")
    assembled = assemble(
        UUID(policy["workspace_id"]),
        run_id,
        context,
        decision,
        material,
        max_input_bytes=policy["context_max_bytes"],
    )
    answer = Answer(
        run_id=run_id,
        text=writer["native"],
        citations=validate_citations(writer["native"], citations),
        prompt_version="sealed-native-readonly-diagnostic-metadata",
    )
    result = make_result(assembled, answer)
    # Load the project's immediately preceding validator, without checkout or
    # edits. Its adapter alone differs; sources, Pack and native text stay fixed.
    source = subprocess.check_output(
        ["git", "show", "d2daf5f^:src/citeweave/conversation_evidence_pg.py"],
        cwd=Path(__file__).resolve().parents[1],
    ).decode("utf-8")
    previous = types.ModuleType("citeweave_readonly_previous_validator")
    exec(compile(source, "sealed-previous-validator.py", "exec"), previous.__dict__)
    rows = []
    for name, validator, enabled, cap in (
        ("previous_adapter", previous.validate_durable_result, True, 3),
        ("current_adapter", validate_durable_result, True, 3),
        ("disabled_candidate", validate_durable_result, False, 3),
        ("two_admissions", validate_durable_result, True, 2),
    ):
        config.structural_ranked_paragraph_completion = enabled
        config.structural_ranked_paragraph_admissions = cap
        try:
            validator(db, UUID(policy["workspace_id"]), run_id, context, decision, result)
            status = "VALIDATED_ONLY_NOT_PUBLISHED"
        except CoreConflict as exc:
            status = str(exc)
        rows.append(dict(control=name, observed=status))
    return dict(
        run_id=str(run_id),
        actual_native_text_sha256=writer["output_sha256"],
        actual_original_status=outcome["status"],
        controls=rows,
        result_metadata="Diagnostic Answer metadata; actual native text/Pack/source identities unchanged",
        business_success_not_backfilled=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r1-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--service-ports",
        type=Path,
        help="Verified current local container ports; sealed config stays unchanged",
    )
    parser.add_argument("--source-restore", type=Path, help="This study's existing-snapshot restore receipt")
    parser.add_argument("--bge-tokenizer", type=Path)
    parser.add_argument("--diagnosis", type=Path, help="Optional zero-call source Oracle specification")
    args = parser.parse_args()
    require_checkout()
    if ".runtime" not in args.out.resolve().parts or args.out.exists():
        raise ValueError("fresh_private_output_required")
    receipts = Receipts()
    receipts.ref(Path(__file__))
    private = json.loads((args.r1_root / "configuration-private.json").read_text(encoding="utf-8"))
    service = receipts.json(args.r1_root / "service.json")
    url = make_url(private["CW_TEST_POSTGRES_ADMIN_URL"]).set(database=service["database"])
    restored = receipts.json(args.source_restore) if args.source_restore else None
    if restored:
        if restored["kind"] != "TEMPORARY_EXISTING_SOURCE_SNAPSHOT_RESTORE_NO_EXPORT":
            raise ValueError("source_restore_receipt_required")
        url = url.set(database=restored["database"])
    if url.host not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("local_pg_required")
    qurl = private["CW_QDRANT_URL"]
    if args.service_ports:
        ports = receipts.json(args.service_ports)
        for name in ("postgres", "qdrant"):
            original = receipts.json(args.r1_root / f"resource-{name}.json")
            if ports[name]["container_id"] != original["id"] or not 0 < ports[name]["port"] < 65536:
                raise ValueError("current_port_container_identity")
        url = url.set(port=ports["postgres"]["port"])
        qurl = str(httpx.URL(qurl).copy_with(port=ports["qdrant"]["port"]))
    if urlsplit(qurl).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("local_qdrant_required")
    result = dict(provider_requests=0, database_writes=0)
    engine = create_engine(url, connect_args={"connect_timeout": 3})
    try:
        with Session(engine) as db, db.begin():
            db.execute(text("SET TRANSACTION READ ONLY"))
            db.execute(text("SET LOCAL statement_timeout=5000"))
            owner = db.scalar(
                text(
                    "SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
                )
            )
            if not (owner or "").startswith("citeweave-evaluation-owner:"):
                raise ValueError("owned_study_database_required")
            if restored and owner != restored["owner_marker"]:
                raise ValueError("source_restore_owner_mismatch")
            result["database_origin"] = (
                "EXISTING_SOURCE_SNAPSHOT_RESTORE" if restored else "ORIGINAL_CAMPAIGN_DATABASE"
            )
            result["counts_before"] = counts(db)
            bindings = receipts.json(args.r1_root / "document-bindings.json")
            rows = []
            for family, b in bindings.items():
                v = db.get(VersionRow, UUID(b["scope"]["version_ids"][0]))
                index = db.get(IndexRow, v.index_collection) if v else None
                rows.append(
                    dict(
                        family=family,
                        version_id=str(v.id) if v else None,
                        status=v.status if v else "MISSING",
                        source_sha256=v.source_sha256 if v else None,
                        index_name=index.name if index else None,
                        index_status=index.state if index else None,
                        artifact_id=str(index.artifact_id) if index else None,
                        bm25_hash=index.bm25_hash if index else None,
                        embedding_identity=index.embedding_identity if index else None,
                    )
                )
            result["versions"] = rows
            result["acceptance"] = acceptance_controls(receipts, args.r1_root, db, args.out)
            if args.bge_tokenizer:
                receipts.ref(args.bge_tokenizer)
                diagnostic = receipts.json(args.diagnosis) if args.diagnosis else None
                result["pack_reassembly"] = reassemble(
                    receipts, args.r1_root, db, args.bge_tokenizer, diagnostic
                )
            result["counts_after"] = counts(db)
            if result["counts_before"] != result["counts_after"]:
                raise ValueError("read_only_counts_changed")
    except Exception as exc:
        # No provider bodies, credential-containing SQLAlchemy errors or URLs.
        result["pg_blocker"] = dict(
            type=type(exc).__name__,
            code=str(exc) if type(exc) in (ValueError, CoreConflict) else "DETAIL_WITHHELD",
        )
    finally:
        engine.dispose()
    try:
        with httpx.Client(base_url=qurl, timeout=3, trust_env=False) as client:
            response = client.get("/collections")
            response.raise_for_status()
            collections = response.json()["result"]["collections"]
            aliases = client.get("/aliases")
            aliases.raise_for_status()
            result["qdrant"] = dict(collections=collections, aliases=aliases.json()["result"])
            result["qdrant"]["bound_collections"] = []
            for row in result.get("versions", []):
                response = client.get("/collections/" + row["index_name"])
                payload = response.json().get("result") if response.status_code == 200 else None
                result["qdrant"]["bound_collections"].append(
                    dict(
                        family=row["family"],
                        http_status=response.status_code,
                        points=payload.get("points_count") if payload else None,
                        status=payload.get("status") if payload else None,
                    )
                )
    except httpx.HTTPError as exc:
        result["qdrant_blocker"] = dict(type=type(exc).__name__, code="LOCAL_READ_UNAVAILABLE")
    result["inputs"] = receipts.inputs
    args.out.mkdir(parents=True)
    (args.out / "services.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k
                in (
                    "provider_requests",
                    "counts_before",
                    "counts_after",
                    "pg_blocker",
                    "qdrant_blocker",
                    "acceptance",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
