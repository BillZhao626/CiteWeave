"""Read sealed receipts without a provider, a database, or copied raw responses.

Output is a private index of byte hashes and derived observations. Needle-group
presence diagnoses transport/selection, not entailment or new answer quality.
"""

import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require_checkout():
    from citeweave.settings import ROOT

    if ROOT.resolve() != Path(__file__).resolve().parents[1]:
        raise ValueError("wrong_citeweave_checkout_set_PYTHONPATH_to_this_src")


class Receipts:
    def __init__(self):
        self.inputs = {}

    def ref(self, path):
        path = path.resolve()
        self.inputs[str(path)] = dict(sha256=digest(path.read_bytes()), bytes=path.stat().st_size)
        return str(path)

    def json(self, path):
        self.ref(path)
        return read(path)


def objects(content):
    """Writer user content contains intent JSON, newline, then EvidencePack JSON."""
    decoder = json.JSONDecoder()
    values = []
    while content.strip():
        value, end = decoder.raw_decode(content.lstrip())
        values.append(value)
        content = content.lstrip()[end:]
    return values


def present(group, texts):
    corpus = " ".join(" ".join(texts).casefold().split())
    return all(" ".join(n.casefold().split()) in corpus for n in group["needles"])


def providers(receipts, run):
    rows = []
    for path in sorted((run / "provider").glob("*/request.json")):
        wire = receipts.json(path)
        raw = path.with_name("output.txt")
        events_path = path.with_name("events.json")
        events = receipts.json(events_path) if events_path.exists() else []
        output = raw.read_text(encoding="utf-8") if raw.exists() else None
        rows.append(
            dict(
                call_id=path.parent.name,
                request=receipts.ref(path),
                request_sha256=digest(path.read_bytes()),
                output=receipts.ref(raw) if raw.exists() else None,
                output_sha256=digest(raw.read_bytes()) if raw.exists() else None,
                native_output_characters=len(output) if output is not None else None,
                purpose="interpretation"
                if "output_schema" in wire["messages"][1]["content"]
                else "generation",
                model=wire.get("model"),
                output_limit=wire.get("max_tokens"),
                terminal_events=[
                    e for e in events if any(k in e for k in ("finish_reason", "usage", "done"))
                ],
                payloads=objects(wire["messages"][1]["content"]),
                native=output,
            )
        )
    return rows


def source_range(atom):
    e = atom.get("evidence", {})
    return {k: e.get(k) for k in ("id", "block_id", "start_offset", "end_offset", "quote_sha256")}


def evidence_oracle(trace, case, writer, tokenizer):
    """Gold-informed passage upper bound, explicitly NOT a product selector."""
    from citeweave.local_context_tokens import count
    from citeweave.provider_accounting import serialize_request

    prompt = json.loads(trace["pack"]["prompt_json"])
    if len(trace["snapshot"]["bindings"]) != 1:
        raise ValueError("oracle_single_source_required")
    evidence = list(prompt["evidence"])
    selected_ids = {s["evidence_id"] for s in trace["pack"]["spans"]}
    selected_children = []
    candidates = trace["candidates"]
    atoms = trace["atoms"]
    for group in case.get("groups", []):
        while not present(group, [e["text"] for e in evidence]):
            missing = [
                n for n in group["needles"] if not present({"needles": [n]}, [e["text"] for e in evidence])
            ]
            options = []
            for c in candidates:
                if c["child_id"] in selected_children:
                    continue
                body = [atoms[e]["text"] for e in c["evidence_ids"]]
                gain = sum(present({"needles": [n]}, body) for n in missing)
                if gain:
                    options.append((-gain / (1 + sum(map(len, body))), c["child_id"], c))
            if not options:
                break
            child = min(options)[2]
            selected_children.append(child["child_id"])
            for eid in child["evidence_ids"]:
                if eid not in selected_ids:
                    evidence.append(
                        dict(
                            label=f"E{len(evidence) + 1}",
                            source=prompt["evidence"][0]["source"],
                            text=atoms[eid]["text"],
                        )
                    )
                    selected_ids.add(eid)
    altered = {**prompt, "evidence": evidence}
    new_prompt = json.dumps(altered, ensure_ascii=False, separators=(",", ":"))
    original_body = read(Path(writer["request"]))
    original_user = original_body["messages"][1]["content"]
    old_prompt = trace["pack"]["prompt_json"]
    if original_user.count(old_prompt) != 1:
        raise ValueError("oracle_original_pack_not_exact_in_wire")
    original_body["messages"][1]["content"] = original_user.replace(old_prompt, new_prompt, 1)
    bge = count([new_prompt], tokenizer)[0]["bge"]
    append_hash = digest(serialize_request(original_body))
    append_reservation = len(serialize_request(original_body)) + 2048

    # A separate SOURCE upper bound may read atoms outside the ranked pool.
    # Keep it separate from the append-only candidate intervention above.
    def position(item):
        boxes = item[1].get("evidence", {}).get("boxes", [])
        return min((b["page_index"], b["top"], b["left"]) for b in boxes) if boxes else (10**9, 0, 0)

    physical = sorted(atoms.items(), key=position)
    source_ids = set()
    for group in case.get("groups", []):
        windows = []
        for start in range(len(physical)):
            for end in range(start + 1, min(start + 25, len(physical)) + 1):
                window = physical[start:end]
                if present(group, [a["text"] for _, a in window]):
                    windows.append((sum(len(a["text"]) for _, a in window), start, end))
                    break
        if windows:
            _, start, end = min(windows)
            source_ids.update(eid for eid, _ in physical[start:end])
    source_evidence = [
        dict(label=f"E{i + 1}", source=prompt["evidence"][0]["source"], text=a["text"])
        for i, (eid, a) in enumerate((v for v in physical if v[0] in source_ids))
    ]
    source_prompt = json.dumps(
        {**prompt, "evidence": source_evidence}, ensure_ascii=False, separators=(",", ":")
    )
    source_bge = count([source_prompt], tokenizer)[0]["bge"]
    original_body["messages"][1]["content"] = original_user.replace(old_prompt, source_prompt, 1)
    source_oracle = dict(
        kind="SOURCE_WINDOW_REPLACEMENT_ORACLE_NOT_PRODUCT_NOT_CANDIDATE_POOL",
        evidence_ids=[eid for eid, _ in physical if eid in source_ids],
        necessary_group_presence=[
            present(g, [e["text"] for e in source_evidence]) for g in case.get("groups", [])
        ],
        bge_proxy=source_bge,
        serialized_characters=len(source_prompt),
        atoms=len(source_evidence),
        within_ordinary_envelope=source_bge <= 2048
        and len(source_prompt) <= 6400
        and len(source_evidence) <= 96,
        prospective_wire_sha256=digest(serialize_request(original_body)),
        retained_original_pack=False,
        actual_new_provider_prompt_tokens=None,
        new_writer_answer=None,
        validity="SOURCE_IDENTITIES_NEED_PG_REVALIDATION; window/needle coverage still requires semantic review",
    )
    return dict(
        kind="FROZEN_GROUP_INFORMED_ARCHIVED_CHILD_BUNDLE_NOT_DEPLOYABLE_SELECTOR",
        selected_child_ids=selected_children,
        added_evidence_ids=sorted(selected_ids - {s["evidence_id"] for s in trace["pack"]["spans"]}),
        necessary_group_presence=[present(g, [e["text"] for e in evidence]) for g in case.get("groups", [])],
        bge_proxy=bge,
        serialized_characters=len(new_prompt),
        atoms=len(evidence),
        within_ordinary_envelope=bge <= 2048 and len(new_prompt) <= 6400 and len(evidence) <= 96,
        prospective_wire_sha256=append_hash,
        conservative_wire_bytes_plus_2048=append_reservation,
        actual_new_provider_prompt_tokens=None,
        new_writer_answer=None,
        source_validation="ARCHIVE_IDENTITIES_ONLY; live PG revalidation pending",
        semantic_sufficiency="REQUIRES_CONDITION_AND_EXCEPTION_REVIEW; needle presence is not entailment",
        source_oracle=source_oracle,
    )


def retrieval_position(receipts, root, position, case):
    outcome = receipts.json(position / "outcome.json")
    run = root / "runs" / outcome["run_id"]
    calls = providers(receipts, run)
    writers = [p for p in calls if p["purpose"] == "generation"]
    writer = writers[-1] if writers else None
    result_path = position / "result.json"
    result = receipts.json(result_path).get("body", {}).get("result") if result_path.exists() else None
    result = result or {}
    citations = result.get("citations", [])
    answer = result.get("text")
    trace_paths = sorted((run / "retrieval").glob("*.json"))
    row = dict(
        case=case["id"],
        arm=position.name,
        run_id=outcome["run_id"],
        status=outcome["status"],
        position=receipts.ref(position / "outcome.json"),
        answer_sha256=digest(answer.encode()) if answer is not None else None,
        published_answer_present=answer is not None,
        calls=[{k: v for k, v in p.items() if k not in ("payloads", "native")} for p in calls],
    )
    if not trace_paths:
        return row
    trace = receipts.json(trace_paths[-1])
    candidates = trace["candidates"]
    atoms = trace["atoms"]
    by_id = {c["child_id"]: c for c in candidates}

    def texts(ids):
        return [atoms[e]["text"] for cid in ids for e in by_id[cid]["evidence_ids"]]

    ordered = trace["ordered"]
    pack = trace["pack"]
    pack_evidence = read_prompt = json.loads(pack["prompt_json"])["evidence"]
    writer_evidence = [e for p in (writer["payloads"] if writer else []) for e in p.get("evidence", [])]
    stage_texts = {}
    for branch in ("dense", "bm25"):
        hits = sorted(
            (h["rank"], c["child_id"]) for c in candidates for h in c["retrieval"] if h["branch"] == branch
        )
        stage_texts[branch + "@10"] = texts([cid for rank, cid in hits if rank <= 10])
    stage_texts.update(
        union_full=texts(list(by_id)),
        rrf20=texts([c["child_id"] for c in sorted(candidates, key=lambda c: c["rrf_rank"])[:20]]),
        bge_input=texts([c["child_id"] for c in candidates if c.get("bge")]),
        bge_full=texts(ordered),
        bge10=texts(ordered[:10]),
        seed=texts(pack["seed_child_ids"]),
        pack=[e["text"] for e in pack_evidence],
        writer_evidence=[e["text"] for e in writer_evidence],
        final_cited_ranges=[c["span"]["quote"] for c in citations],
    )
    groups = []
    for index, group in enumerate(case.get("groups", [])):
        matching = [c for c in candidates if present(group, texts([c["child_id"]]))]
        stages = {
            s: present(group, ts) if s != "writer_evidence" or writer else None
            for s, ts in stage_texts.items()
        }
        chain = ["union_full", "bge_input", "bge_full", "seed", "pack", "writer_evidence"]
        first = next((s for s in chain if stages[s] is False), None)
        groups.append(
            dict(
                group=index + 1,
                needles=group["needles"],
                stages=stages,
                earliest_absence_on_full_candidate_path=first,
                absence_can_be_recovered_by_later_expansion=True,
                matching_candidates=[
                    {
                        k: c.get(k)
                        for k in ("child_id", "retrieval", "rrf_rank", "bge", "seed_rank", "selection_reason")
                    }
                    for c in matching
                ],
                source_atoms=[
                    dict(evidence_id=e, **source_range(a))
                    for e, a in atoms.items()
                    if any(present({"needles": [n]}, [a["text"]]) for n in group["needles"])
                ],
            )
        )
    physical = []
    for c in citations:
        span = c["span"]
        atom = atoms.get(c["evidence_id"])
        physical.append(
            dict(
                label=c["label"],
                evidence_id=c["evidence_id"],
                quote_hash_valid=digest(span["quote"].encode()) == span["quote_sha256"],
                quote_in_saved_atom=span["quote"] in atom["text"] if atom else None,
                immutable_version_matches=atom["version_id"] == c["document_version_id"] if atom else None,
                semantic_support="NOT_INFERRED_FROM_PHYSICAL_IDENTITY",
            )
        )
    row.update(
        query=trace["query"],
        snapshot=trace["snapshot"],
        groups=groups,
        pack_atoms=len(read_prompt),
        pack_bge_proxy=pack["serialized_tokens"],
        seed_child_ids=pack["seed_child_ids"],
        budget_decisions=pack["decisions"],
        writer_pack_evidence_exact=pack_evidence == writer_evidence if writer else None,
        published_equals_native_writer=answer == writer["native"] if writer and answer is not None else None,
        physical_citations=physical,
        label_position_fraction={
            e["label"]: i / max(1, len(pack_evidence) - 1) for i, e in enumerate(pack_evidence)
        },
        context_noise="NO_ATOM_RELEVANCE_GOLD; additional atoms are not automatically noise",
    )
    return row


def memory_position(receipts, campaign, position):
    outcome = receipts.json(position / "outcome.json")
    if not outcome.get("run_id"):
        return dict(position=str(position), outcome=outcome, status="NO_DURABLE_RUN_ID", calls=[])
    run = campaign / "runs" / outcome["run_id"]
    calls = providers(receipts, run)
    interp = next((p for p in calls if p["purpose"] == "interpretation"), None)
    writer = next((p for p in calls if p["purpose"] == "generation"), None)
    row = dict(position=str(position), run_id=outcome["run_id"], status=outcome["status"])
    if interp:
        payload = interp["payloads"][0]
        native = json.loads(interp["native"]) if interp["native"] else None
        row.update(
            available_state=payload.get("effective_state_status"),
            actual_declared_state_uses=native.get("state_uses") if native else None,
            actual_relation=native.get("topic_relation") if native else None,
            actual_dependency=native.get("dependency") if native else None,
            actual_selected_sources=native.get("relevant_sources") if native else None,
            offered_navigation_aliases=[r[0] for r in payload.get("published_outline", {}).get("rows", [])],
            actual_navigation_queries=native.get("navigation_queries") if native else None,
        )
    if writer:
        intent = writer["payloads"][0]
        row["writer_intent"] = {
            k: intent.get(k)
            for k in ("original_question", "validated_query", "interpretation", "working_state")
        }
    state = run / "published-state.json"
    if state.exists():
        published = receipts.json(state)
        row["published_state"] = published["state"] if published else None
    row["calls"] = [{k: v for k, v in p.items() if k not in ("payloads", "native")} for p in calls]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r1-root", type=Path, required=True)
    parser.add_argument("--memory-root", type=Path, required=True, help="Existing Memory worktree .runtime")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--bge-tokenizer", type=Path, help="Pinned cached tokenizer; no model server")
    args = parser.parse_args()
    require_checkout()
    if ".runtime" not in args.out.resolve().parts:
        raise ValueError("private_runtime_output_required")
    if args.out.exists():
        raise ValueError("new_output_required")
    receipts = Receipts()
    receipts.ref(Path(__file__))
    source = Path(__file__).resolve().parent
    cases = {}
    for name in ("confirmation", "reserve", "development"):
        for case in receipts.json(source / f"r1_retrieval_{name}.json")["cases"]:
            cases[case["id"]] = case
    for name in ("evidence_neighborhood_cases.json", "evidence_microstudy_cases.json"):
        for case in receipts.json(source / name)["cases"]:
            cases.setdefault(case["id"], case)
    r1 = []
    for position in sorted((args.r1_root / "positions").glob("*/*")):
        if (position / "outcome.json").exists():
            case = cases.get(position.parent.name, dict(id=position.parent.name, groups=[]))
            r1.append(retrieval_position(receipts, args.r1_root, position, case))
    memory = []
    campaign = args.memory_root / "product-candidate-final-20261212"
    for turn in (16, 17):
        memory.append(memory_position(receipts, campaign, campaign / f"validation/L01/turn-{turn:02}"))
    campaign = args.memory_root / "cw01-closure-20261213"
    for path in sorted((campaign / "positions").rglob("outcome.json")):
        memory.append(memory_position(receipts, campaign, path.parent))
    observations = dict(
        revision="research-prep-receipt-diagnosis-v1",
        provider_requests=0,
        database_writes=0,
        quality_score="NO_NEW_MODEL_OR_INDEPENDENT_SEMANTIC_SCORE",
        retrieval=r1,
        memory=memory,
        publication_control=receipts.json(args.r1_root / "publication-adapter-readonly-control.json"),
        original_model_ledgers_reopened=False,
    )
    journal_path = args.r1_root / "campaign-journal.jsonl"
    receipts.ref(journal_path)
    journal = [json.loads(line) for line in journal_path.read_text(encoding="utf-8").splitlines()]
    from citeweave.evaluation.foundation.e2_budget import BudgetBlocked
    from citeweave.evaluation.foundation.terminal_rejection import prove

    terminals = []
    for reserved in (r for r in journal if r["kind"] == "RESERVED"):
        folder = args.r1_root / "runs" / reserved["task_id"] / "provider" / reserved["call_id"]
        attempt_path = folder / "transport-attempts.json"
        if attempt_path.exists() and any(
            a.get("error_code") == "llm_output_length" for a in receipts.json(attempt_path)
        ):
            proof = prove(folder, reserved)
            for p in folder.glob("response-wire-*.*"):
                receipts.ref(p)
            try:
                prove(folder, {**reserved, "request_sha256": "0" * 64})
                raise ValueError("tampered_request_not_rejected")
            except BudgetBlocked:
                rejected = True
            terminals.append(
                dict(
                    call_id=reserved["call_id"],
                    task_id=reserved["task_id"],
                    proof=proof,
                    tampered_request_rejected=rejected,
                )
            )
    observations["actual_length_proof_replays_without_ledger_transition"] = terminals
    if args.bge_tokenizer:
        receipts.ref(args.bge_tokenizer)
        oracles = []
        for row in r1:
            if row["case"] not in ("RC02", "RC03", "ASY05") or row["arm"] not in (
                "baseline",
                "baseline-fixed-intent",
                "sentence",
            ):
                continue
            writers = [p for p in row["calls"] if p["purpose"] == "generation"]
            if writers:
                path = args.r1_root / "runs" / row["run_id"] / "retrieval"
                trace = receipts.json(next(path.glob("*.json")))
                oracles.append(
                    dict(
                        case=row["case"],
                        arm=row["arm"],
                        diagnostic=evidence_oracle(
                            trace, cases[row["case"]], writers[-1], args.bge_tokenizer
                        ),
                    )
                )
        observations["evidence_oracles"] = oracles
    by_wire = {}
    for row in r1:
        for call in row["calls"]:
            if call["purpose"] == "generation":
                by_wire.setdefault(call["request_sha256"], []).append(
                    dict(
                        case=row["case"],
                        arm=row["arm"],
                        status=row["status"],
                        native_sha256=call["output_sha256"],
                    )
                )
    observations["identical_writer_wire_different_outcomes"] = {
        key: value
        for key, value in by_wire.items()
        if len({(v["status"], v["native_sha256"]) for v in value}) > 1
    }
    args.out.mkdir(parents=True)
    (args.out / "diagnosis.json").write_text(
        json.dumps(observations, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.out / "input-manifest.json").write_text(
        json.dumps(receipts.inputs, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    lines = [
        "# Sealed receipt diagnosis",
        "",
        "Zero new provider calls and database writes. Original raw files are referenced by hash.",
        "",
        "| Case/arm | Published | Necessary groups Pack / Writer | BGE proxy |",
        "|---|---|---|---|",
    ]
    for row in r1:
        groups = row.get("groups", [])
        pack = sum(g["stages"]["pack"] for g in groups)
        writer = sum(g["stages"]["writer_evidence"] is True for g in groups)
        lines.append(
            f"| {row['case']}/{row['arm']} | {row['status']} | {pack}/{len(groups)} / {writer}/{len(groups)} | {row.get('pack_bge_proxy')} |"
        )
    (args.out / "readout.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        json.dumps(
            dict(
                retrieval_positions=len(r1),
                memory_positions=len(memory),
                referenced_files=len(receipts.inputs),
                provider_requests=0,
            )
        )
    )


if __name__ == "__main__":
    main()
