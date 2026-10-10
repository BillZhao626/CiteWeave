"""E4-B/C preparation over frozen Core artifacts. Never promotes expert summaries.

Prepare and preflight are provider-free. The guarded pilot adapter is separate;
no ordinary app startup or legacy E2 campaign dispatch is used here.
"""

import argparse
import hashlib
import json
import re
import shutil
from collections import Counter
from html import escape
from pathlib import Path
from zipfile import ZipFile

from evaluation_e4a import answer_form, components, page

from citeweave.document_profiles import canonical_blocks_hash
from citeweave.evaluation.foundation.contracts import ArtifactRef, Dataset, canonical, digest
from citeweave.evaluation.foundation.database_safety import test_admin_url
from citeweave.evaluation.foundation.e2_regrading import E2Archive
from citeweave.evaluation.foundation.e2_scoring import artifact_ref
from citeweave.evaluation.foundation.expert_projection import AnswerReviewView, CampaignView, ExpertReviewView
from citeweave.evaluation.foundation.gold_workflow import ReviewPacket
from citeweave.evaluation.foundation.hybrid import ReviewPlan
from citeweave.evaluation.foundation.real_evidence import EvidenceResolver, ProductEvidenceBinding
from citeweave.evaluation.foundation.workspace import WorkspaceSnapshot
from citeweave.settings import ROOT, settings

BASE = ROOT / ".runtime/evaluation/e3/e4a-20261010/review-03"
ARCHIVE = ROOT / ".runtime/evaluation/e2/session-20261010"
REGISTER = ROOT / "docs/EVALUATION_E4BC_SCOPE_REGISTER.json"
ORDER = (
    "e2-normative-must",
    "e2-combine-partials",
    "e2-cloud-gpu-absence",
    "e2-future-leap-absence",
    "e2-version-invalidation-boundary",
    "e2-source-ownership",
    "e2-cloud-counts",
    "e2-usgs-provenance",
    "e2-normative-must-followup",
)


def load(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open("xb") as stream:
        stream.write(canonical(value))


def fresh_output(path):
    path = Path(path).absolute()
    if any(p.is_symlink() or p.is_junction() for p in (path, *path.parents)):
        raise ValueError("e4bc_unsafe_output")
    path = path.resolve()
    if path.exists() or not path.is_relative_to((ROOT / ".runtime/evaluation/e3").resolve()):
        raise ValueError("e4bc_fresh_ignored_output_required")
    path.mkdir(parents=True)
    return path


def pilot_manifest(dataset, packets, register):
    """New experiment identity; original task/Gold bytes remain applicable."""
    return dict(
        id="e4bc-development-diagnostic-20261010",
        version="1",
        dataset=dataset.model_dump(mode="json"),
        gold={p.task.id: artifact_ref(p.proposed_gold).model_dump(mode="json") for p in packets},
        rubric=packets[0].rubric.model_dump(mode="json"),
        scope_register=ArtifactRef(
            id="e4bc-scope",
            version=register.get("revision", "v1").rsplit("v", 1)[-1],
            sha256=digest(register),
        ).model_dump(mode="json"),
        order=list(ORDER),
        initial_tasks=list(ORDER[:8]),
        extension_tasks=list(ORDER[8:]),
        modes={t: "closed_loop" if t.endswith("followup") else "single_turn" for t in ORDER},
        prerequisites={"e2-normative-must-followup": "e2-normative-must"},
        limits=dict(
            new_rag_turns=12,
            planned_turns=9,
            physical_rag_calls=24,
            initial_physical_calls=16,
            judge_calls=0,
            total_cny=20,
            input_tokens_per_phase=12000,
            interpretation_output_tokens=2048,
            generation_output_tokens=4096,
            execution_seconds=120,
            history_scan_limit=16,
            history_statement_ms=3000,
            context_max_bytes=65536,
        ),
        provider="DeepSeek",
        requested_model="deepseek-flash",
        thinking="disabled",
        gold_status="PROVISIONAL_NOT_HUMAN_APPROVED",
        use="DEVELOPMENT_DIAGNOSTIC_ONLY",
        stop_on=[
            "UNKNOWN",
            "non_ACCEPTED",
            "citation_rejection",
            "identity_drift",
            "usage_overage",
            "trace_missing",
            "resource_risk",
            "budget_or_call_limit",
        ],
        no_retry=True,
        judge_admission="Actual Human answer labels and paid preflight required; currently0",
        legacy_e2_restart=False,
        deadline_policy="Fresh campaign expires at min(now+30minutes,2026-10-10T23:59:00+08:00); no revival",
    )


def preflight():
    """Do not open a connection, resolve business credentials or call a provider."""
    blocks = []
    try:
        test_admin_url()
    except ValueError as exc:
        blocks.append(str(exc))
    config = settings()
    if not config.deepseek_api_key.get_secret_value():
        blocks.append("configured_deepseek_key_missing")
    if config.deepseek_model != "deepseek-flash":
        blocks.append("configured_deepseek_model_mismatch")
    return dict(
        status="BLOCKED" if blocks else "PRELIMINARY_CONFIGURATION_PRESENT_NOT_DISPATCH_ADMISSION",
        blocks=blocks,
        provider_calls=0,
        database_connected=False,
        resource_actions=0,
        remaining_live_checks=[
            "fresh_official_price",
            "pinned_tokenizer",
            "source_certificate",
            "owned_OID_marker",
            "READY_index",
            "live_E5_BGE",
            "budget_journal",
            "request_identity",
        ],
    )


def safe_projection(snapshot, packets, register, manifest, admission, claims, plan):
    snapshot = WorkspaceSnapshot.model_validate(snapshot.model_dump(mode="json"))
    data = snapshot.model_dump(mode="json")
    data.update(id="e4bc-expert-development-workspace", version="1")
    checks = {r["task_id"]: r for r in register["rows"]}
    refs = {p.task.id: artifact_ref(p.proposed_gold) for p in packets}
    register_ref = ArtifactRef(
        id="e4bc-scope", version=register.get("revision", "v1").rsplit("v", 1)[-1], sha256=digest(register)
    )
    for row in data["tasks"]:
        if row["id"] not in checks:
            continue
        check = checks[row["id"]]
        row["gold"] = refs[row["id"]].model_dump(mode="json")
        row["expert_review"] = ExpertReviewView(
            scope_register=register_ref,
            reference_answer=next(p.proposed_gold.reference for p in packets if p.task.id == row["id"]),
            **{
                k: check[k]
                for k in (
                    "necessary",
                    "optional",
                    "forbidden",
                    "corrections",
                    "source_sections",
                    "arbitration",
                )
            },
        ).model_dump(mode="json")
        if row["id"] == claims["task_id"]:
            row["answer_review"] = AnswerReviewView(
                plan=artifact_ref(plan),
                claims=claims["claims"],
                dependence_groups=claims["dependence_groups"],
            ).model_dump(mode="json")
    data["campaigns"] = [
        CampaignView(
            id=manifest["id"],
            manifest=ArtifactRef(id=manifest["id"], version=manifest["version"], sha256=digest(manifest)),
            status=admission["status"],
            planned=9,
            accepted=0,
            unknown=0,
            failed=0,
            not_run=9,
            provider_calls=0,
            reserved_cny=0,
            blocks=tuple(admission["blocks"]),
        ).model_dump(mode="json")
    ]
    return WorkspaceSnapshot.model_validate(data)


def intake_zip(path, output):
    """Only named text assets; attachment instructions remain data."""
    names = {
        "CiteWeave_E4BC_Expert_1_OwnerPasted.md",
        "CiteWeave_E4BC_Expert_2_OwnerPasted.md",
        "CiteWeave_E4BC_Expert_Intake_README.md",
    }
    rows = []
    with ZipFile(path) as archive:
        if {i.filename for i in archive.infolist()} != names or len(archive.infolist()) != 3:
            raise ValueError("expert_intake_entries_invalid")
        for entry in archive.infolist():
            if entry.file_size > 100000:
                raise ValueError("expert_intake_size_invalid")
            raw = archive.read(entry)
            text = raw.decode("utf-8-sig")
            matches = list(re.finditer(r"(?:题号：第\s*|题号：\s*)([1-9])", text))
            if "OwnerPasted" in entry.filename and [m[1] for m in matches] != list("123456789"):
                raise ValueError("expert_intake_question_membership_invalid")
            units = [
                dict(
                    question_id=m[1],
                    response_sha256=hashlib.sha256(
                        text[
                            m.start() : matches[n + 1].start() if n + 1 < len(matches) else len(text)
                        ].encode()
                    ).hexdigest(),
                )
                for n, m in enumerate(matches)
            ]
            with (output / entry.filename).open("xb") as stream:
                stream.write(raw)
            rows.append(dict(name=entry.filename, sha256=hashlib.sha256(raw).hexdigest(), units=units))
    receipt = dict(
        zip_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        files=rows,
        transcript_status="OWNER_PASTED_TRANSCRIPT_UNATTESTED",
        transcripts=2,
        question_responses=18,
        original_expert_file_authenticity="NOT_VERIFIED",
        reviewer_identity="UNKNOWN",
        review_time="UNKNOWN",
        independence_attestation="PENDING",
        exposure_disclosure="UNKNOWN",
        human_gold=0,
        human_answer_assessments=0,
    )
    write(output / "intake-receipt.json", receipt)
    return receipt


def prepare(output, expert_summary, request_file, expert_intake=None):
    output = fresh_output(output)
    custody = output / "custody"
    custody.mkdir()
    if expert_intake:
        intake_zip(expert_intake, custody)
    receipts = []
    for name, source in (
        ("owner-mediated-expert-summary.md", expert_summary),
        ("owner-request.txt", request_file),
    ):
        raw = Path(source).read_bytes()
        (custody / name).write_bytes(raw)
        receipts.append(dict(id=name, sha256=hashlib.sha256(raw).hexdigest(), raw_is_local_only=True))
    write(
        custody / "receipt.json",
        dict(
            materials=receipts,
            status="EXPERT_RESPONSES_RECEIVED_OWNER_MEDIATED",
            raw_expert_responses=0,
            actual_human_reviewers=0,
            identity_independence_time="NOT_SUPPLIED",
        ),
    )
    archive = E2Archive(ARCHIVE)
    register = load(REGISTER)
    packets = tuple(ReviewPacket.model_validate(load(BASE / identity / "packet.json")) for identity in ORDER)
    sources = {s["id"]: s for s in load(ARCHIVE / "sources/source-manifest.json")}
    source_checks, ranges = {}, {}
    rows = []
    for packet in packets:
        bindings = tuple(
            ProductEvidenceBinding.model_validate(b)
            for b in archive.manifest["bindings"]
            if b["source"]["id"] in packet.task.source_ids
        )
        resolver = EvidenceResolver(bindings, workspace_id=bindings[0].workspace_id, kb_id=bindings[0].kb_id)
        assert packet.task == archive.tasks[packet.task.id]
        for b in bindings:
            path = Path(sources[b.source.id]["path"]).resolve()
            if path.is_symlink() or not path.is_relative_to((ROOT / ".runtime/evaluation").resolve()):
                raise ValueError("authorized_local_public_source_required")
            if (
                hashlib.sha256(path.read_bytes()).hexdigest() != b.source.sha256
                or canonical_blocks_hash(b.blocks) != b.canonical_sha256
            ):
                raise ValueError("source_or_canonical_identity_conflict")
            source_checks[b.source.id] = dict(
                source=b.source.model_dump(mode="json"),
                canonical_sha256=b.canonical_sha256,
                parser_revision=b.parser_revision,
                verification="EXACT_FROZEN_BYTES_AND_CANONICAL_BLOCKS",
                live_ready="NOT_CHECKED",
            )
        for group in packet.groups:
            for alternative in group.alternatives:
                for span in alternative:
                    resolver.resolve(span)
                    ranges[digest(span)] = span.model_dump(mode="json")
        folder = output / packet.task.id
        folder.mkdir()
        # Keep original packet bytes; corrected boundaries are separate and versioned.
        for name in ("packet.json", "blind.html", "proposal.html", "decision-template.json"):
            src = BASE / packet.task.id / name
            if src.exists():
                shutil.copyfile(src, folder / name)
        rows.append(
            dict(
                task=artifact_ref_like_task(packet.task),
                gold=artifact_ref(packet.proposed_gold).model_dump(mode="json"),
                packet_sha256=digest(packet),
                answerability=packet.answerability,
                source_ids=list(packet.task.source_ids),
                groups=[g.model_dump(mode="json") for g in packet.groups],
                necessary_aspects=[a.model_dump(mode="json") for a in packet.aspects],
                human_status="AWAITING_REAL_HUMAN_REVIEW",
                expert_status="EXPERT_CONSENSUS_PROVISIONAL",
            )
        )
    dataset = Dataset(
        id="e4bc-development-diagnostic",
        version="1",
        exposure="DEVELOPMENT_EXPOSED",
        license=archive.dataset.license,
        provenance="Distinct Owner-authorized E4BC diagnostic; exact9 exposed E2 questions and scopes; not E2 redispatch",
        sources=tuple(s for s in archive.dataset.sources if s.id in source_checks),
        tasks=tuple(p.task for p in packets),
        limitations=(
            "Human Gold0",
            "Two conservative source components",
            "No independent confirmation",
            "Task necessary_evidence_count is historical author metadata, not active Gold denominator",
        ),
    )
    manifest = pilot_manifest(dataset, packets, register)
    admission = preflight()
    plan = ReviewPlan.model_validate(load(BASE / "review-plan-actual.json"))
    claims = load(BASE / "atomic-claims.json")
    snapshot = safe_projection(
        WorkspaceSnapshot.model_validate(load(BASE / "candidate-workspace.json")),
        packets,
        register,
        manifest,
        admission,
        claims,
        plan,
    )
    for name, value in (
        ("dataset.json", dataset),
        ("pilot-manifest.json", manifest),
        ("scope-register.json", register),
        ("gold-governance.json", rows),
        ("source-verification.json", source_checks),
        ("verified-ranges.json", ranges),
        ("source-components.json", components(archive.dataset)),
        ("preflight.json", admission),
        ("workspace.json", snapshot),
        ("review-plan-actual.json", plan),
        ("human-form-actual.json", answer_form(plan)),
    ):
        write(output / name, value)
    for name in (
        "judge-request-blind.json",
        "rubric-core.json",
        "protocol-e4.json",
        "regression-e2-history.json",
        "schema-human-import.json",
        "schema-gold-decision.json",
        "reviewers-template.json",
        "answer-review-blind.html",
        "IMPORT_INSTRUCTIONS.md",
    ):
        shutil.copyfile(BASE / name, output / name)
    body = "<p>EXPERT_RESPONSES_RECEIVED_OWNER_MEDIATED · HUMAN_ATTESTATION_PENDING · Human Gold0 / answer assessment0 / Judge0. Expert conclusions below are AI reconciliations; source-first reviewers should use blind materials before reading them.</p>"
    body += "<p><a href='pilot-manifest.json'>Distinct Pilot manifest</a> · <a href='preflight.json'>Actual preflight</a> · <a href='gold-governance.json'>Exact Gold identities and AND/OR evidence</a> · <a href='human-form-actual.json'>Bound blank answer form</a> · <a href='IMPORT_INSTRUCTIONS.md'>Existing import workflow</a></p>"
    for check in register["rows"]:
        identity = check["task_id"]
        body += f"<article><h2>{escape(identity)}</h2><a href='{identity}/blind.html'>Source-first notes</a> · <a href='{identity}/proposal.html'>Retained Gold proposal</a>"
        for key in ("necessary", "optional", "forbidden", "corrections", "source_sections"):
            body += f"<h3>{key}</h3><ul>" + "".join(f"<li>{escape(v)}</li>" for v in check[key]) + "</ul>"
        body += "</article>"
    (output / "owner-review.html").write_text(
        page("E4BC expert/source reconciliation", body), encoding="utf8"
    )
    write(
        output / "preparation.json",
        dict(
            status="E4BC_APPROVAL_READY_CANDIDATES_NOT_HUMAN_APPROVED",
            tasks=9,
            aspects=sum(len(p.aspects) for p in packets),
            ranges=len(ranges),
            sources=len(source_checks),
            retained_versions=Counter(p.proposed_gold.version for p in packets),
            components=len(components(archive.dataset)),
            new_gold_versions=0,
            raw_expert_responses=0,
            owner_mediated_expert_responses=2,
            actual_human_gold=0,
            actual_human_assessments=0,
            actual_judge_calls=0,
            workspace_sha256=digest(snapshot),
            manifest_sha256=digest(manifest),
            historical_e2=dict(accepted=1, unknown=1, not_run=66),
        ),
    )
    print(json.dumps(dict(prepared=True, tasks=9, pilot=admission["status"], blocks=admission["blocks"])))


def artifact_ref_like_task(task):
    return dict(id=task.id, version=task.revision, sha256=digest(task))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "preflight"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--expert-summary", type=Path)
    parser.add_argument("--request-file", type=Path)
    parser.add_argument("--expert-intake", type=Path)
    args = parser.parse_args()
    if args.action == "preflight":
        print(json.dumps(preflight()))
    elif args.output and args.expert_summary and args.request_file:
        prepare(args.output, args.expert_summary, args.request_file, args.expert_intake)
    else:
        parser.error("prepare requires output, expert-summary and request-file")


if __name__ == "__main__":
    main()
