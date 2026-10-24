"""Current release checks exclude ignored history but still reject tracked identity drift."""

import importlib.util
import json
from pathlib import Path
from subprocess import CompletedProcess

import pytest

from citeweave.release import DISPLAY_VERSION, PYTHON_VERSION

ROOT = Path(__file__).resolve().parents[1]


def metadata_fixture(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("release_metadata", ROOT / "scripts/check_release.py")
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    monkeypatch.setattr(check, "ROOT", tmp_path)
    (tmp_path / ".git").mkdir()
    (tmp_path / "pyproject.toml").write_text(f'[project]\nversion = "{PYTHON_VERSION}"\n', encoding="utf-8")
    (tmp_path / "uv.lock").write_text(
        f'[[package]]\nname = "citeweave-rag"\nversion = "{PYTHON_VERSION}"\n', encoding="utf-8"
    )
    for relative in ("apps/web/package.json", "apps/web/openapi.json", "contracts/openapi.json"):
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"version": DISPLAY_VERSION, "info": {"version": DISPLAY_VERSION}}), encoding="utf-8"
        )
    (tmp_path / "README.md").write_text("Current release 0.2.0", encoding="utf-8")
    history = tmp_path / "docs/ignored-history.md"
    history.parent.mkdir()
    history.write_text("Historical identity " + "0." + "3.0a1", encoding="utf-8")
    monkeypatch.setattr(check.subprocess, "run", lambda *a, **k: CompletedProcess(a, 0, b"README.md\0", b""))
    return check


def test_ignored_historical_metadata_does_not_block_current_checkout(monkeypatch, tmp_path):
    check = metadata_fixture(monkeypatch, tmp_path)
    check.check_release_metadata()


def test_tracked_obsolete_identity_still_blocks_release(monkeypatch, tmp_path):
    check = metadata_fixture(monkeypatch, tmp_path)
    (tmp_path / "README.md").write_text("Obsolete active identity " + "0." + "3.0a1", encoding="utf-8")
    with pytest.raises(SystemExit, match="Obsolete release identity"):
        check.check_release_metadata()


def test_named_future_evaluation_spec_keeps_current_release_metadata(monkeypatch, tmp_path):
    check = metadata_fixture(monkeypatch, tmp_path)
    path = tmp_path / "docs/V03_EVALUATION_SPEC.md"
    path.write_text("Future v0.3.0 evaluation design; current release v0.2.0", encoding="utf-8")
    monkeypatch.setattr(
        check.subprocess,
        "run",
        lambda *a, **k: CompletedProcess(a, 0, b"README.md\0docs/V03_EVALUATION_SPEC.md\0", b""),
    )
    check.check_release_metadata()


def test_future_spec_allowance_does_not_allow_alpha_or_active_readme(monkeypatch, tmp_path):
    check = metadata_fixture(monkeypatch, tmp_path)
    (tmp_path / "README.md").write_text("Active release v0.3.0", encoding="utf-8")
    with pytest.raises(SystemExit, match="Obsolete release identity"):
        check.check_release_metadata()
    path = tmp_path / "docs/V03_EVALUATION_SPEC.md"
    path.write_text("Old v0.3.0a1", encoding="utf-8")
    monkeypatch.setattr(
        check.subprocess, "run", lambda *a, **k: CompletedProcess(a, 0, b"docs/V03_EVALUATION_SPEC.md\0", b"")
    )
    with pytest.raises(SystemExit, match="Obsolete release identity"):
        check.check_release_metadata()


def test_rc_component_identity_drift_blocks_preparation(monkeypatch, tmp_path):
    check = metadata_fixture(monkeypatch, tmp_path)
    (tmp_path / "apps/web/package.json").write_text(json.dumps({"version": "0.2.0"}), encoding="utf8")
    with pytest.raises(SystemExit, match="Release version mismatch"):
        check.check_release_metadata()


@pytest.mark.parametrize(
    "name",
    [
        "docs/FINAL_OWNER_GOLD_DECISION.md",
        "docs/V030_QUALITY_RECOVERY_DECISION.md",
        "docs/V030_RELEASE_QUALITY_DECISION.md",
        "scripts/real_e2e_reports.py",
        "docs/V030_ANSWER_QUALITY_BASELINE_REPORT.md",
        "docs/V030_CLAIM_BINDING_COMPARISON_REPORT.md",
        "docs/V030_CLARIFICATION_RECOVERY_REPORT.md",
        "docs/V030_COMPLETE_ATOM_JSON_CONTROL_REPORT.md",
        "docs/V030_FROZEN_VALIDATION_PAIR_REPORT.md",
        "docs/V030_RFC_AND_3GPP_TRANSFER_REPORT.md",
        "docs/V030_SEMANTIC_ROUTE_AND_PROMPT_RECOVERY_REPORT.md",
        "docs/V030_STORAGE_AND_LEAN_REVIEW_REPORT.md",
        "docs/V030_UNIT_ADMISSION_REJECTION_REPORT.md",
    ],
)
def test_exact_historical_title_does_not_exempt_other_active_claims(monkeypatch, tmp_path, name):
    check = metadata_fixture(monkeypatch, tmp_path)
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    title = "\n".join(check.HISTORICAL_MILESTONE_LINES[name])
    path.write_text(title + "\n", encoding="utf8")
    monkeypatch.setattr(
        check.subprocess, "run", lambda *a, **k: CompletedProcess(a, 0, (name + "\0").encode(), b"")
    )
    check.check_release_metadata()
    path.write_text(title + "\nActive release v0.3.0\n", encoding="utf8")
    with pytest.raises(SystemExit, match="Obsolete release identity"):
        check.check_release_metadata()
