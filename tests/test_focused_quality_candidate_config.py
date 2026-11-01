"""Explicit candidate selection; no Provider, database, grant or live admission."""

import importlib
from contextlib import nullcontext
from pathlib import Path
from uuid import uuid4

import pytest
from conversation_evidence_fixtures import FakeModel, Fixture
from test_navigation_query import catalogue

from citeweave.conversation_contract import Scope
from citeweave.navigation_contract import NavigationRoute, NavigationSelection
from citeweave.navigation_retrieval import NavigationRetriever
from citeweave.settings import Settings


def test_required_source_agent_profile_is_explicit_and_preserves_defaults(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    from real_e2e_execution import release_agent_tools

    from citeweave.agent_closure import GuidedBoundedClosureTools, SemanticClosureTools
    from citeweave.agent_required_evidence import RequiredEvidenceClosureTools

    assert release_agent_tools({}) is SemanticClosureTools
    assert release_agent_tools({"agent_profile": "bounded-v3"}) is GuidedBoundedClosureTools
    assert release_agent_tools({"agent_profile": "required-evidence-v1"}) is RequiredEvidenceClosureTools
    from citeweave.agent_source_acquisition import SourceAcquisitionTools

    assert release_agent_tools({"agent_profile": "shared-source-v1"}) is SourceAcquisitionTools
    assert Settings(_env_file=None).structural_navigation_route_coverage is False
    assert Settings.model_fields["structural_navigation_source_dependencies"].default is False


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


@pytest.mark.parametrize("profile", ["semantic-v1", "navigation-v2", "navigation-v8"])
def test_source_dependency_candidate_refuses_other_profiles_before_resources(monkeypatch, tmp_path, profile):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    runner = importlib.import_module("release_quality_run")
    monkeypatch.setattr(runner, "RUN", tmp_path / "unused")
    monkeypatch.setattr(
        "sys.argv",
        ["release_quality_run.py", "--phase", "guard", "--profile", profile, "--source-dependencies"],
    )
    with pytest.raises(ValueError, match="source_dependencies_requires_navigation_v7"):
        runner.main()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("capacity, anchors", [("legacy-v1", "6"), ("rule-extension-v1", "12")])
def test_source_dependency_candidate_refuses_incompatible_capacity_before_resources(
    monkeypatch, tmp_path, capacity, anchors
):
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
            "--source-dependencies",
            "--pack-capacity",
            capacity,
            "--anchor-limit",
            anchors,
        ],
    )
    with pytest.raises(ValueError, match="source_dependencies_require.*whole_rules"):
        runner.main()
    assert not list(tmp_path.iterdir())


def test_source_dependency_explicit_candidate_reaches_ownership_gate_only(monkeypatch, tmp_path):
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
            "--source-dependencies",
            "--pack-capacity",
            "whole-rules-v1",
            "--anchor-limit",
            "8",
        ],
    )
    with pytest.raises(ValueError, match="explicit_release_quality_root_required"):
        runner.main()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "options",
    [
        dict(unit_profile=True, unique_anchor_units=True, version_blend=True),
        dict(unit_profile=True, unique_anchor_units=True, capacity_profile="whole-rules-v1", anchor_limit=8),
    ],
)
def test_source_dependency_retriever_requires_explicit_whole_rules_and_blend(options):
    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selected = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="receiver conditions"),)
    )
    with pytest.raises(ValueError, match="source_dependencies_require_explicit_whole_rules_blended_units"):
        NavigationRetriever(
            fixture.snapshot, selection=selected, model=FakeModel(), source_dependencies=True, **options
        )


@pytest.mark.parametrize("enabled", [False, True])
def test_product_adapter_passes_source_dependency_option_only_to_navigation(monkeypatch, enabled):
    from citeweave import conversation_evidence_pg as adapter
    from citeweave import conversations
    from citeweave.settings import settings

    fixture = Fixture(uuid4(), Scope(kb_id=uuid4(), version_ids=(uuid4(),)))
    selected = NavigationSelection(
        catalogue=catalogue(fixture), routes=(NavigationRoute(alias="N1", query="receiver conditions"),)
    )
    monkeypatch.setattr(adapter, "transaction", lambda: nullcontext(object()))
    monkeypatch.setattr(conversations, "_scope", lambda *args, **kwargs: None)
    monkeypatch.setattr(adapter, "capture", lambda *args: fixture.snapshot)
    monkeypatch.setattr(settings(), "structural_navigation_query", True)
    monkeypatch.setattr(settings(), "structural_navigation_source_dependencies", enabled)
    received = []

    class Captured(Exception):
        pass

    def capture(*args, **kwargs):
        received.append(kwargs)
        raise Captured

    monkeypatch.setattr(adapter, "NavigationRetriever", capture)
    monkeypatch.setattr(adapter, "StructuralRetriever", capture)
    runtime = adapter.StructuralEvidenceRetriever(model=FakeModel())
    with pytest.raises(Captured):
        runtime.retrieve(fixture.workspace, fixture.scope, "Explain the receiver.", navigation=selected)
    assert received[-1]["source_dependencies"] is enabled
    with pytest.raises(Captured):
        runtime.retrieve(fixture.workspace, fixture.scope, "Explain the receiver.")
    assert "source_dependencies" not in received[-1]
