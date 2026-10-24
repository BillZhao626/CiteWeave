"""Explicit candidate selection; no Provider, database, grant or live admission."""

import importlib
from pathlib import Path

import pytest

from citeweave.settings import Settings


def test_required_source_agent_profile_is_explicit_and_preserves_defaults(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from real_e2e_execution import release_agent_tools

    from citeweave.agent_closure import GuidedBoundedClosureTools, SemanticClosureTools
    from citeweave.agent_required_evidence import RequiredEvidenceClosureTools

    assert release_agent_tools({}) is SemanticClosureTools
    assert release_agent_tools({"agent_profile": "bounded-v3"}) is GuidedBoundedClosureTools
    assert release_agent_tools({"agent_profile": "required-evidence-v1"}) is RequiredEvidenceClosureTools
    assert Settings(_env_file=None).structural_navigation_route_coverage is False


@pytest.mark.parametrize("profile", ["semantic-v1", "navigation-v2"])
def test_route_obligation_candidate_refuses_wrong_profile_before_resources(monkeypatch, tmp_path, profile):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    runner = importlib.import_module("release_quality_run")
    monkeypatch.setattr(runner, "RUN", tmp_path / "unused")
    monkeypatch.setattr(
        "sys.argv", ["release_quality_run.py", "--phase", "guard", "--profile", profile, "--route-coverage"]
    )
    with pytest.raises(ValueError, match="route_coverage_requires_navigation_v7"):
        runner.main()
    assert not list(tmp_path.iterdir())


def test_focused_profiles_reach_ownership_gate_without_authorizing_calls(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    runner = importlib.import_module("release_quality_run")
    monkeypatch.setattr(runner, "RUN", tmp_path / "unused")
    monkeypatch.setattr(
        "sys.argv",
        [
            "release_quality_run.py",
            "--phase",
            "guard",
            "--profile",
            "navigation-v7",
            "--route-coverage",
            "--agent-profile",
            "required-evidence-v1",
        ],
    )
    with pytest.raises(ValueError, match="explicit_release_quality_root_required"):
        runner.main()
    assert not list(tmp_path.iterdir())
