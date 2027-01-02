"""Stage and scan an explicit local source candidate; never publish or tag."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from citeweave.settings import ROOT, settings

DIRECTORIES = {
    "src",
    "tests",
    "experiments",
    "deploy",
    "docs",
    "contracts",
    "apps",
    "scripts",
    "migrations",
    "prompts",
    "evals",
    "corpus",
    "benchmarks",
    ".github",
}
FILES = {
    ".dockerignore",
    ".gitignore",
    ".env.example",
    "README.md",
    "CHANGELOG.md",
    "RESEARCH_HANDOFF.md",
    "AGENTS.md",
    "HANDOFF.md",
    "alembic.ini",
    "pyproject.toml",
    "uv.lock",
    "requirements-models.lock",
    "requirements-worker.lock",
    "LICENSE",
    "CONTRIBUTING.md",
    "THIRD_PARTY.md",
    "THIRD_PARTY_NOTICES.md",
    ".gitattributes",
}
EXCLUDED_DOCS = {
    "docs/01_调研论证与合规边界.md",
    "docs/02_架构与技术决策.md",
    "docs/03_实施路线与求职交付.md",
    "docs/04_官方参考资料.md",
}
REPORT = "docs/reports/m3-manifest.json"
PUBLIC_REVIEW_FIXTURES = {
    "evals/reviews/m1-baseline-human.json",
    "evals/reviews/m2-dev-24/M2_Dev24_人工复核.md",
    "evals/reviews/m2-dev-24/M2_Dev24_人工复核_已填写.md",
    "evals/reviews/m2-dev-24/M2_Dev24_人工复核_标签.json",
    "evals/reviews/m2-dev-24/m2-dev-24-review-template.json",
}
FORBIDDEN = {".git", ".runtime", ".cache", ".venv", "node_modules", "dist", "__pycache__", "审计私有"}

# Explicit reviewed documentation, never an automatic recursive docs publication.
PUBLIC_DOCS = {
    "docs/LOCAL_READER.md",
    "docs/assets/product/local-comparison.png",
    "docs/assets/product/local-hours.png",
    "docs/assets/product/local-find.png",
    "docs/adr/0297-version-bound-reading.md",
    "docs/adr/0298-scoped-reading-and-annotations.md",
    "docs/adr/0299-reading-maps-and-extracts.md",
    "docs/adr/0300-ordinary-reading.md",
    "docs/adr/0301-reading-selection-coverage.md",
    "docs/adr/0302-native-main-media-type.md",
    "docs/adr/0303-source-bound-table-reading.md",
    "docs/adr/0304-reading-scope-shortcuts.md",
    "docs/adr/0305-quantified-follow-ups.md",
    "docs/adr/0306-reader-arithmetic.md",
    "docs/adr/0307-pdf-reader.md",
    "docs/adr/0308-reader-examples.md",
    "docs/adr/0309-reader-comparison.md",
    "docs/adr/0310-explicit-reading-scope.md",
    "docs/adr/0311-amounts-and-excluded-readings.md",
    "docs/adr/0312-start-and-resume-reading.md",
    "docs/adr/0313-body-subject-overlap.md",
    "docs/adr/0314-order-of-meeting-records.md",
    "docs/adr/0315-record-scope-and-corrections.md",
    "docs/adr/0316-cpu-document-reader.md",
    "docs/adr/0317-service-hours.md",
    "docs/adr/0318-related-clauses.md",
    "docs/adr/0319-find-in-originals.md",
    "docs/V03_RC_RELEASE_NOTES.md",
    "docs/assets/product/local-forum-check.png",
    "docs/assets/product/local-forum-privacy.png",
    "docs/assets/product/local-forum-topics.png",
    "docs/assets/product/local-meeting-context.png",
    "docs/assets/product/local-meeting-proposals.png",
    "docs/assets/product/local-meeting-return.png",
    "docs/assets/product/local-meeting-sources.png",
    "docs/assets/product/local-past-questions.png",
    "docs/assets/product/local-edition-lookup.png",
    "docs/assets/product/local-edition-cell.png",
    "docs/assets/product/local-proposal-scope.png",
    "docs/assets/product/local-gallery-conditions.png",
    "docs/assets/product/local-station-reasons.png",
    "docs/assets/product/local-station-selection.png",
    "docs/assets/product/guide-meeting-comparison.png",
    "docs/assets/product/guide-proposal-followup.png",
    "docs/assets/product/guide-qualification.png",
    "docs/assets/product/guide-topic-return.png",
    "docs/assets/product/guide-reading-together.png",
    "docs/assets/product/guide-proposed-limit.png",
    "docs/assets/product/local-book-fair.png",
    "docs/assets/product/local-resume-group.png",
    "docs/assets/product/local-resume-home.png",
    "docs/adr/0320-current-publication-bindings.md",
    "docs/adr/0321-meeting-assignments.md",
    "docs/adr/0322-agenda-reading.md",
    "docs/adr/0323-utf8-lines.md",
    "docs/adr/0324-agenda-proceedings.md",
    "docs/adr/0325-report-overview.md",
    "docs/adr/0326-comparison-and-receipts.md",
    "docs/adr/0327-attributed-proposals.md",
    "docs/adr/0328-shared-proposal-topic.md",
    "docs/adr/0329-named-editions.md",
    "docs/adr/0330-recorded-agenda.md",
    "docs/adr/0331-anchored-alternatives.md",
    "docs/adr/0332-source-confirmation.md",
    "docs/adr/0333-exact-chapter-scan.md",
    "docs/adr/0334-reading-receipts.md",
    "docs/adr/0335-confirmed-opening.md",
    "docs/adr/0336-example-collections.md",
    "docs/adr/0337-local-recovery.md",
    "docs/adr/0338-reading-groups.md",
    "docs/adr/0339-verified-docx-layout.md",
    "docs/adr/0340-previous-answer-originals.md",
    "docs/adr/0341-reading-maintenance.md",
    "docs/adr/0342-reading-resume.md",
    "docs/adr/0343-proposal-topics.md",
    "docs/adr/0344-proposal-positions.md",
    "docs/adr/0345-compact-statements.md",
    "docs/adr/0346-signed-trial.md",
    "docs/adr/0347-inline-evidence.md",
    "docs/adr/0348-compact-reader.md",
    "docs/adr/0349-finding-originals.md",
    "docs/adr/0350-past-questions.md",
    "docs/adr/0351-check-mentions.md",
    "docs/adr/0352-proposal-sections.md",
    "docs/adr/0353-word-projection.md",
    "docs/adr/0354-proposal-scope.md",
    "docs/adr/0355-read-same-paragraph.md",
    "docs/adr/0356-counted-parties.md",
    "docs/adr/0357-section-openings.md",
    "docs/adr/0358-subject-followups.md",
    "docs/adr/0359-signed-positions.md",
    "docs/adr/0360-reading-replies.md",
    "docs/adr/0361-source-condition.md",
    "docs/adr/0362-reading-evidence.md",
    "docs/adr/0363-reading-record-context.md",
    "docs/adr/0364-proposal-rationale.md",
    "docs/adr/0365-reading-delivery-identity.md",
    "docs/adr/0366-history-by-version.md",
    "docs/adr/0367-proposal-question.md",
    "docs/adr/0368-cause-clauses.md",
    "docs/adr/0369-evidence-sections.md",
    "docs/adr/0370-question-evidence.md",
    "docs/adr/0371-scoped-reading.md",
    "docs/adr/0372-guided-review.md",
    "docs/adr/0373-source-roles.md",
    "docs/adr/0376-contribution-trace.md",
    "docs/adr/0377-direct-contribution-followups.md",
    "docs/adr/0378-preview-file-covers.md",
    "docs/adr/0379-meeting-option-check.md",
    "docs/RESEARCH_WORKSPACE.md",
    "docs/adr/0395-investigation-workspace.md",
    "docs/adr/0396-research-progress.md",
    "docs/adr/0397-source-conditions.md",
    "docs/adr/0398-quantity-review.md",
    "docs/adr/0399-table-discussion.md",
    "docs/adr/0401-reopen-source-projections.md",
    "docs/adr/0403-reader-selected-passage.md",
    "docs/adr/0404-browse-research-sections.md",
    "docs/adr/0405-review-same-condition.md",
    "docs/adr/0406-passage-origin.md",
    "docs/adr/0407-compare-selections.md",
    "docs/adr/0408-structural-skim.md",
    "docs/adr/0409-review-measurements.md",
    "docs/adr/0410-comparisons-in-one-source.md",
    "docs/adr/0411-continued-measurements.md",
    "docs/adr/0412-experiment-context.md",
    "docs/adr/0415-pdf-study-areas.md",
    "docs/adr/0416-compare-original-areas.md",
    "docs/adr/0417-review-revised-sources.md",
    "docs/adr/0418-open-study-document.md",
    "docs/adr/0419-find-source-pages.md",
    "docs/adr/0420-check-pdf-reference.md",
    "docs/adr/0421-follow-paper-figures.md",
    "docs/adr/0422-follow-selected-area.md",
    "docs/adr/0423-linked-table-readout.md",
    "docs/adr/0424-source-table-fallback.md",
    "docs/adr/0425-author-comparison.md",
    "docs/adr/0427-research-pairs.md",
    "docs/adr/0428-stable-page-comparisons.md",
    "docs/adr/0429-page-save-navigation.md",
    "docs/adr/0430-paired-originals.md",
    "docs/adr/0431-same-original.md",
    "docs/adr/0432-reading-arithmetic.md",
    "docs/adr/0433-saved-locations.md",
    "docs/adr/0435-verified-section-pages.md",
    "docs/adr/0436-local-paired-readings.md",
    "docs/adr/0437-recheck-a-subset.md",
    "docs/adr/0438-reconcile-runs.md",
    "docs/adr/0439-note-originals.md",
    "docs/adr/0440-reading-spot.md",
    "docs/assets/product/packet-rows.png",
    "docs/assets/product/packet-segment.png",
    "docs/assets/product/run-conditions.png",
    "docs/assets/product/receiver-study.png",
    "docs/assets/product/research-issue.png",
    "docs/assets/product/research-progress.png",
    "docs/assets/product/research-pairs.png",
    "docs/assets/product/research-results.png",
    "docs/assets/product/research-review.png",
    "docs/RESEARCH_BOTTLENECKS.md",
    "docs/RESEARCH_ROUTES_AND_EXPERIMENTS.md",
    "docs/RESEARCH_SOURCES.md",
    "docs/RESEARCH_GIT_AND_RUN.md",
    "docs/ADR_C3_STRUCTURAL_QUERY_EVIDENCE.md",
    "docs/ADR_C4_DURABLE_EVALUATION.md",
    "docs/ADR_C5_PRODUCT_INSPECTION.md",
    "docs/ADR_PUBLIC_TELECOM_CORPUS_DELTA.md",
    "docs/ADR_PUBLIC_TELECOM_FINAL_REPLACEMENT.md",
    "docs/ADR_STRUCTURAL_GLYPH_GROUPS.md",
    "docs/ADR_STRUCTURAL_INGESTION.md",
    "docs/AI_DEVELOPMENT_PLAYBOOK.md",
    "docs/API.md",
    "docs/ARCHITECTURE.md",
    "docs/CORPUS.md",
    "docs/CURRENT_ARCHITECTURE.md",
    "docs/CURRENT_OPERATIONS.md",
    "docs/DATA_NOTICES.md",
    "docs/ENGINEERING_GOVERNANCE.md",
    "docs/M1_API_USAGE.md",
    "docs/M2_API_USAGE.md",
    "docs/M2_LIMITATIONS.md",
    "docs/M3_API_USAGE.md",
    "docs/PROVENANCE.md",
    "docs/QUICKSTART.md",
    "docs/README.md",
    "docs/V02B_CONCURRENCY_PERFORMANCE_M3.md",
    "docs/V02B_OPERATIONAL_OBSERVABILITY_M2.md",
    "docs/V02B_RUNTIME_RELIABILITY_EVIDENCE.md",
    "docs/V02B_RUNTIME_RELIABILITY_M1.md",
    "docs/V02_0012_REVISION_REVIEW.md",
    "docs/V02_BLUEPRINT.md",
    "docs/V02_COMPARISON_PROTOCOL.md",
    "docs/V02_CONVERSATIONAL_CALIBRATION_PLAN.md",
    "docs/V02_CONVERSATIONAL_RAG_ARCHITECTURE.md",
    "docs/V02_DEV_CAMPAIGN_IDENTITY_REVIEW.md",
    "docs/V02_DEV_DATA_REVIEW.md",
    "docs/V02_DEV_DATA_REVIEW_V1.md",
    "docs/V02_DEV_DATA_REVIEW_V2.md",
    "docs/V02_DEV_DATA_REVIEW_V3_PRE_FREEZE.md",
    "docs/V02_DEV_HUMAN_GOLD_FREEZE.md",
    "docs/V02_DEV_PAID_EXECUTION_AUTHORIZATION.md",
    "docs/V02_DEV_READINESS.md",
    "docs/V02_DEV_READINESS_BLOCKER.md",
    "docs/V02_DEV_READINESS_V1.md",
    "docs/V02_DEV_READINESS_V2.md",
    "docs/V02_DEV_READINESS_V3_PRE_FREEZE.md",
    "docs/V02_DEV_TEST_FIRST_AUDIT.md",
    "docs/V02_DEV_TEST_FIRST_AUDIT_V3.md",
    "docs/V02_DYNAMIC_PROVENANCE_CONTRACT.md",
    "docs/V02_FOUNDATION.md",
    "docs/V02_LOCAL_CALIBRATION_EXECUTION_PLAN.md",
    "docs/V02_P0_INTERPRETATION_REPAIR.md",
    "docs/V02_PROVIDER_OBSERVATION_REMEDIATION_REVIEW.md",
    "docs/V02_RC_NARROW_CLOSURE.md",
    "docs/V02_RELEASE_READINESS.md",
    "docs/V02_RESIDUAL_ROOT_CAUSE_CLOSURE.md",
    "docs/V02_RUNTIME_RECONCILIATION.md",
    "docs/V02_RUNTIME_STABILIZATION.md",
    "docs/adr/0005-runtime-convergence.md",
    "docs/adr/0006-conversation-state-and-effective-commit.md",
    "docs/adr/0007-memory-and-documentary-evidence.md",
    "docs/adr/0008-bounded-conversational-context.md",
    "docs/adr/0009-conversation-profile-and-trace.md",
    "docs/adr/0010-conversation-core-storage.md",
    "docs/adr/0011-conversation-provider-ledger.md",
    "docs/adr/0012-dev-campaign-settlement.md",
    "docs/adr/0013-dev-campaign-execution-namespace.md",
    "docs/adr/0014-interpretation-wire-format.md",
    "docs/adr/0015-interpretation-runtime-stabilization.md",
    "docs/adr/0016-selective-runtime-reconciliation.md",
    "docs/adr/0017-rc-narrow-closure.md",
    "docs/adr/0018-residual-runtime-normal-form.md",
    "docs/adr/0023-runtime-reliability-and-recovery.md",
    "docs/adr/0024-operational-trace-and-recovery-inspection.md",
    "docs/adr/0025-acceptance-evidence-session.md",
    "docs/adr/0026-shared-conversation-scope-readers.md",
    "docs/adr/0027-production-interpretation-wire-origins.md",
    "docs/adr/0028-bounded-accepted-history-projection.md",
    "docs/adr/0029-explicit-candidate-history-relevance.md",
    "docs/adr/0030-read-only-runtime-observations.md",
    "docs/adr/0031-read-only-publication-and-reliability-inspection.md",
    "docs/adr/0032-read-only-context-observations.md",
    "docs/assets/architecture/readme-architecture.svg",
    "docs/assets/product/context-inspection.png",
    "docs/assets/product/multiturn-followup.png",
    "docs/assets/product/product-workspace.png",
    "docs/data/public_telecom_sources.md",
    "docs/history/ARCHITECTURE_IMPLEMENTATION_RECORDS.md",
    "docs/images/answer-evidence.png",
    "docs/images/pdf-location.png",
    "docs/provenance/independent-development.md",
    "docs/provenance/third-party.md",
    "docs/specs/07_V02_First_Conversational_Slice.md",
    "docs/specs/08_V02_Conversational_Evaluation.md",
}


def check_content(name, data):
    if Path(name).suffix.lower() in {".png", ".pdf"}:
        return
    value = data.decode("utf-8", errors="strict")
    # Match concrete machine paths, not portable examples or regex definitions.
    if re.search(
        r"[A-Za-z]:[\\/](?:Users|TEMP|Projects|Material)[\\/]|/(?:Users|home)/[A-Za-z0-9_.-]+/", value
    ):
        raise ValueError("private_machine_path: " + name)
    if re.search(r"-{5}BEGIN (?:RSA )?PRIVATE KEY-{5}", value):
        raise ValueError("private_key_material: " + name)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def candidate_files():
    raw = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT
    )
    selected = []
    for name in sorted(set(raw.decode("utf-8").split("\0")) - {"", REPORT}):
        relative = Path(name)
        if relative.parts[0] == "docs" and name not in PUBLIC_DOCS:
            continue
        if name.startswith("evals/results/") or (
            name.startswith("evals/reviews/") and name not in PUBLIC_REVIEW_FIXTURES
        ):
            continue
        if name in EXCLUDED_DOCS or relative.name.endswith("CHECKPOINT.md"):
            continue
        if relative.parts[0] not in DIRECTORIES and name not in FILES:
            raise ValueError("outside_public_allowlist: " + name)
        if FORBIDDEN.intersection(relative.parts) or (
            relative.name.startswith(".env") and name != ".env.example"
        ):
            raise ValueError("forbidden_candidate_path: " + name)
        if (
            relative.suffix.lower()
            in {".pdf", ".sqlite", ".sqlite3", ".dump", ".safetensors", ".exe", ".whl"}
            and name != "apps/web/public/original-handbook.pdf"
        ):
            raise ValueError("unapproved_binary: " + name)
        path = ROOT / relative
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("unsafe_candidate_path: " + name)
        selected.append(name)
    return selected


def stage():
    directory = ROOT / ".runtime/releases" / uuid4().hex
    source = directory / "source"
    source.mkdir(parents=True)
    config = settings()
    secrets = [
        v.encode()
        for v in (
            config.admin_token.get_secret_value(),
            config.db_password.get_secret_value(),
            config.deepseek_api_key.get_secret_value(),
            config.gateway_token(),
        )
        if v
    ]
    hashes = {}
    for name in candidate_files():
        original = ROOT / name
        data = original.read_bytes()
        check_content(name, data)
        if any(secret in data for secret in secrets):
            raise ValueError("active_secret_in_candidate: " + name)
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    return directory, source, hashes


def scan(directory, source, scanner):
    if not scanner.is_file():
        raise ValueError("gitleaks_binary_required")
    version = subprocess.check_output([str(scanner), "version"], text=True, timeout=20).strip()
    report = directory / "gitleaks-redacted.json"
    result = subprocess.run(
        [
            str(scanner),
            "dir",
            str(source),
            "--redact=100",
            "--no-banner",
            "--report-format",
            "json",
            "--report-path",
            str(report),
        ],
        capture_output=True,
        timeout=120,
    )
    findings = json.loads(report.read_text(encoding="utf-8")) if report.exists() else None
    # Reviewed source metadata (upstream revision / SHA-256), pinned by full line hash.
    allowed = {
        (
            "src/citeweave/provider_accounting.py",
            "generic-api-key",
            "06567a2dd726f6e961a2582f616dc0d5946448f337b8180809cd8bf9b89aabd8",
        ),
        (
            "evals/m3-revisit-selection.json",
            "generic-api-key",
            "5d7481065de05501208d604c8b4840d402650eeb6ccc6f8928e49d793754c49a",
        ),
        (
            "evals/m3-revisit-selection.json",
            "generic-api-key",
            "5afbcf82fb9aaf3cbde7afb41f9c5484b35593d537274d88aca4900a77997774",
        ),
    }
    unresolved = []
    for finding in findings or []:
        path = Path(finding["File"])
        if not path.is_absolute():
            path = source / path
        path = path.resolve()
        if not path.is_relative_to(source.resolve()):
            raise ValueError("scanner_path_outside_candidate")
        line = path.read_text(encoding="utf-8").splitlines()[finding["StartLine"] - 1]
        identity = (
            path.relative_to(source).as_posix(),
            finding["RuleID"],
            hashlib.sha256(line.encode()).hexdigest(),
        )
        if finding["StartLine"] != finding["EndLine"] or identity not in allowed:
            unresolved.append(identity[:2])
    if result.returncode not in (0, 1) or findings is None or unresolved:
        # Never print scanner output; even a detector can include a sensitive line.
        raise RuntimeError("candidate_secret_scan_failed; inspect redacted local report")
    return dict(
        tool="gitleaks",
        version=version,
        binary_sha256=sha(scanner),
        raw_findings=len(findings),
        reviewed_nonsecret_hash_lines=len(findings),
        unresolved_findings=0,
        scope="allowlisted source directory, default detection rules; Git history is not included in the candidate",
        actual_local_secret_scan="passed",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage-only", action="store_true", help="local candidate only; no publication")
    parser.add_argument(
        "--allow-dirty", action="store_true", help="diagnostic candidate, never release evidence"
    )
    parser.add_argument("--scanner", type=Path, default=ROOT / ".runtime/tools/gitleaks.exe")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    from benchmarks.manifest import source_identity

    identity = source_identity()
    if identity["dirty"] and not args.allow_dirty:
        raise ValueError("candidate_requires_clean_tree")
    directory, source, hashes = stage()
    result = scan(directory, source, args.scanner.resolve())
    report = dict(
        at=datetime.now(timezone.utc).isoformat(),
        source=identity,
        candidate_files=len(hashes),
        sha256=hashes,
        secret_scan=result,
        path_scan="PASS",
        documentation_allowlist=sorted(PUBLIC_DOCS),
        lockfiles={name: digest for name, digest in hashes.items() if name.endswith((".lock", "lock.yaml"))},
        publication="local candidate; no archive, Git history, tag or remote publication",
        excluded="private audits, historical reports/images, runtime, credentials, raw third-party PDFs, private evaluation exports and dependency binaries",
        status="DIAGNOSTIC" if identity["dirty"] else "LOCAL_CANDIDATE",
    )
    (directory / "manifest.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            dict(
                status=report["status"],
                directory=str(directory),
                files=len(hashes),
                secret_scan="PASS",
                path_scan="PASS",
            )
        )
    )


if __name__ == "__main__":
    main()
