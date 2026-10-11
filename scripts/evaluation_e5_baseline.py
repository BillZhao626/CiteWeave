"""Provider-free, exact request/output replay; immutable historical receipt audit."""

import argparse
import hashlib
import json
from pathlib import Path
from uuid import UUID

from citeweave.answering import validate_citations
from citeweave.conversation_contract import Acceptance, Admission
from citeweave.conversation_history import HistoryQuery, HistorySource, project_state, select_history
from citeweave.conversation_interpretation import InterpretationInput, interpret
from citeweave.history_relevance import CandidateHistory, candidate_messages, resolve_response
from citeweave.settings import ROOT

HISTORY = ROOT / ".runtime/evaluation/e3/recovery-20261010"


def load(path):
    return json.loads(Path(path).read_bytes())


def historical_files():
    roots = [
        ROOT / ".runtime/evaluation/e2/session-20261010",
        ROOT / ".runtime/evaluation/e3/e4bc-20261010",
        HISTORY,
    ]
    # All small review/receipt files, including failures; exclude credentials and
    # large model/blob/PDF payloads. The measured subset is explicitly recorded.
    for root in roots:
        for p in sorted(root.rglob("*")):
            if (
                p.is_file()
                and p.suffix in {".json", ".jsonl", ".txt", ".html", ".md"}
                and p.stat().st_size < 8_000_000
                and not any(x in p.parts for x in ("blobs", "budget", "__pycache__"))
            ):
                yield p


def context_from_receipt(directory, record):
    call = next(p for p in record["provider"] if p["purpose"] == "interpretation")
    request = load(directory / ("request-" + call["call_id"] + ".json"))
    payload = json.loads(request["messages"][1]["content"])
    admission = Admission.model_validate(
        load(directory / ("admission-" + record["task_id"] + ".json"))["policy"]["request"]
    )
    sources = []
    previous = None
    for group in payload["candidate_history"]["groups"]:
        for source in group["sources"]:
            candidates = [load(p) for p in directory.glob("execution-*.json")]
            prior = next(r for r in candidates if r.get("acceptance_id") == source["source"]["acceptance_id"])
            accepted = Acceptance.model_validate(prior["readback"]["accepted"])
            sources.append(
                HistorySource(
                    acceptance=accepted,
                    request=Admission.model_validate(prior["readback"]["turn"]["request"]),
                )
            )
            if str(accepted.id) == record["expected_head"]:
                previous = accepted
    query = HistoryQuery(scope=admission.scope, expected_head=admission.expected_head)
    history = select_history(
        tuple(sources),
        query,
        project_state(previous.state, admission.scope) if previous else (),
        candidate_mode=True,
    )
    context = InterpretationInput(
        conversation_id=UUID(record["conversation_id"]),
        turn_id=UUID(record["readback"]["turn"]["id"]),
        request=admission,
        history=history,
        previous=previous,
    )
    candidates = CandidateHistory(query=query, history=history)
    reconstructed = json.loads(candidate_messages(context, candidates)[1]["content"])
    if reconstructed != payload:
        raise ValueError("e5_frozen_request_context_reconstruction_mismatch")
    return context, candidates, call


def audit(output):
    output.mkdir(parents=True, exist_ok=False)
    hashes = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in historical_files()
    }
    (output / "historical-hashes.json").write_text(json.dumps(hashes, sort_keys=True), encoding="utf8")
    state = load(ROOT / "docs/EVALUATION_DEVELOPMENT_RECOVERY_STATE.json")
    rows = []
    for ref in state["actual_executions"]:
        p = ROOT / ref["receipt"]["path"]
        if hashlib.sha256(p.read_bytes()).hexdigest() != ref["sha256"]:
            raise ValueError("e5_historical_execution_hash_mismatch")
        record = load(p)
        row = dict(
            task_id=ref["task_id"],
            experiment=ref["experiment"],
            status=record["status"],
            historical_sha256=ref["sha256"],
        )
        if record["status"] == "UNKNOWN":
            context, candidates, call = context_from_receipt(p.parent, record)
            try:
                resolved, draft, _ = resolve_response(
                    call["text"], context=context, candidates=candidates, run_id=UUID(record["run_id"])
                )
                interpret(resolved, draft=draft)
                row["interpretation_replay"] = "VALID"
            except ValueError as exc:
                row["interpretation_replay"] = str(exc)
            generation = next((c for c in record["provider"] if c["purpose"] == "generation"), None)
            if generation:
                try:
                    validate_citations(generation["text"], [])
                    row["generation_replay"] = "VALID_REFUSAL"
                except ValueError as exc:
                    row["generation_replay"] = str(exc)
                row["generation_raw_sha256"] = generation["response_sha256"]
        rows.append(row)
    result = dict(
        rows=rows,
        planned=12,
        historical_files=len(hashes),
        provider_calls=0,
        historical_rewritten=False,
        scope="Small receipt/review files under three named campaign roots; not a full business-data audit",
    )
    (output / "baseline.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    audit(parser.parse_args().output)
