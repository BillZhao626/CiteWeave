"""Frozen CLI configuration and expansion evidence gates, provider-free."""

import importlib.util
import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from citeweave.evaluation.foundation.contracts import digest
from citeweave.settings import ROOT, settings


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("e2_cli_test", ROOT / "scripts/evaluation_e2.py")
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def test_forged_pass_receipt_cannot_override_derived_failure(cli):
    value = dict(
        pilot_task_ids=["task"],
        expansion_rules=dict(required_gates=["trace"], allowed_scoring_bases=["PROVISIONAL_TASK_SPEC"]),
    )
    summary = dict(planned=["task"], unknown=0, not_run=0, failed=999)
    derived = dict(gate_statuses=dict(trace="FAIL"), scoring_basis="PROVISIONAL_TASK_SPEC")
    receipt = dict(
        manifest_sha256="a" * 64,
        pilot_summary_sha256=digest(summary),
        derived_gates_sha256=digest(derived),
        gate_statuses=dict(trace="PASS"),
    )
    with pytest.raises(ValueError, match="not_admitted"):
        cli.validate_expansion(value, "a" * 64, summary, receipt, derived)


def test_provider_configuration_fingerprints_do_not_contain_keys(cli, monkeypatch):
    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-provider-secret"))
    monkeypatch.setattr(settings(), "model_token", SecretStr("synthetic-model-secret"))
    observed = cli.observed_configuration(settings())
    assert "synthetic-provider-secret" not in json.dumps(observed)
    assert "synthetic-model-secret" not in json.dumps(observed)
    assert len(observed["provider_key_sha256"]) == 64
    assert observed["settings"]["deepseek_model"] == "deepseek-flash"


def test_manifest_path_outside_ignored_runtime_is_rejected(cli, tmp_path):
    with pytest.raises(ValueError, match="ignored_manifest"):
        cli.load_manifest(Path(tmp_path) / "manifest.json")
