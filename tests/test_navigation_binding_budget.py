"""Authored budget attribution controls; no models, databases or answer-quality claims."""

from contextlib import nullcontext
from types import SimpleNamespace as NS

import pytest
from test_navigation_version_blend import fixture_retriever

import citeweave.navigation_retrieval as navigation
import citeweave.navigation_unit_retrieval as units
from citeweave.evaluation.foundation.live_observation import LocalStageObservation
from citeweave.trace import bounded_stage, current_trace, network_timeout, stage_deadline


class PackEntered(Exception):
    pass


@pytest.mark.parametrize(
    "prior,components",
    [
        (2.1, dict(builds_members=700.0, children_identity=1400.0)),
        (0.25, dict(builds_members=100.0, children_identity=150.0)),
        (0.25, None),
    ],
)
def test_bge_records_budget_before_unchanged_pack_guard(monkeypatch, prior, components):
    ticks = iter([10.0, 10.3])
    monkeypatch.setattr(units, "time", NS(monotonic=lambda: next(ticks)))
    reads, selections = [], []

    def atoms(ids):
        reads.append(ids)
        return {}

    def selector(*args, **kwargs):
        selections.append(kwargs)
        raise PackEntered

    monkeypatch.setattr(units, "select_evidence", selector)
    retriever = NS(repository=NS(atoms=atoms), model=object(), route_observations=[])
    observer = LocalStageObservation()
    token = current_trace.set(observer)
    try:
        expected = TimeoutError if prior > 2 else PackEntered
        with pytest.raises(expected) as failure:
            if components is None:
                units.retrieve_units(retriever, "authored guard control", {}, prior)
            else:
                units.retrieve_units(
                    retriever, "authored guard control", {}, prior, binding_components_ms=components
                )
        if expected is TimeoutError:
            assert str(failure.value) == "stage_deadline_exhausted"
    finally:
        current_trace.reset(token)

    assert reads == [set()]
    with pytest.raises(StopIteration):
        next(ticks)
    bge = observer.stages[0]
    assert bge["name"] == "navigation_unit_bge" and bge["status"] == "COMPLETED"
    assert bge["prior_binding_ms"] == pytest.approx(prior * 1000)
    assert bge["binding_components_ms"] == {
        "builds_members": components["builds_members"] if components else "NOT_AVAILABLE",
        "children_identity": components["children_identity"] if components else "NOT_AVAILABLE",
        "atoms_route_units": pytest.approx(300.0),
    }
    assert bge["binding_spent_ms"] == pytest.approx((prior + 0.3) * 1000)
    assert bge["binding_budget_ms"] == 2000
    assert bge["binding_remaining_ms"] == pytest.approx((2 - prior - 0.3) * 1000)
    if prior > 2:
        assert bge["binding_remaining_ms"] < 0
        assert len(observer.stages) == 1 and selections == []
    else:
        assert observer.stages[1]["name"] == "navigation_unit_pack"
        assert len(selections) == 1
        assert selections[0]["parent_expansion"] is False
        assert selections[0]["seed_limit"] == 6


def test_navigation_passes_measured_components_without_extra_clock_samples(monkeypatch):
    fixture, _, retriever, _, _, _ = fixture_retriever(monkeypatch)
    ticks = iter([10.0, 10.125, 20.0, 20.375])
    monkeypatch.setattr(navigation, "time", NS(monotonic=lambda: next(ticks)))
    received = []

    def receive(actual_retriever, question, children, binding_spent, *, binding_components_ms):
        received.append((actual_retriever, question, children, binding_spent, binding_components_ms))
        return [], []

    monkeypatch.setattr(units, "retrieve_units", receive)
    assert retriever.retrieve("receiver message conditions", [str(fixture.version)]) == ([], [])
    assert len(received) == 1
    actual_retriever, question, children, prior, components = received[0]
    assert actual_retriever is retriever and question == "receiver message conditions"
    assert str(fixture.child_id) in children
    assert prior == 0.5
    assert components == dict(builds_members=125.0, children_identity=375.0)
    with pytest.raises(StopIteration):
        next(ticks)


@pytest.mark.parametrize("budget,expected", [(2000, TimeoutError), (5000, PackEntered)])
def test_opt_in_budget_reaches_pack_after_real_observed_two_second_boundary(monkeypatch, budget, expected):
    ticks = iter([10.0, 10.3])
    monkeypatch.setattr(units, "time", NS(monotonic=lambda: next(ticks)))
    monkeypatch.setattr(units, "select_evidence", lambda *a, **kw: (_ for _ in ()).throw(PackEntered()))
    retriever = NS(
        repository=NS(atoms=lambda ids: {}), model=object(), route_observations=[], binding_budget_ms=budget
    )
    with pytest.raises(expected):
        units.retrieve_units(retriever, "budget boundary", {}, 2.1)


def test_longer_local_binding_never_extends_outer_run_deadline(monkeypatch):
    import citeweave.trace as trace

    now = [10.0]
    monkeypatch.setattr(trace, "time", NS(monotonic=lambda: now[0]))
    token = stage_deadline.set(10.2)
    try:
        with pytest.raises(TimeoutError), bounded_stage(5):
            assert stage_deadline.get() == 10.2
            now[0] = 10.3
            network_timeout(2)
    finally:
        stage_deadline.reset(token)


@pytest.mark.parametrize("rerank_limit,outer,passes", [(10, 120, False), (45, 120, True), (45, 8, False)])
def test_unit_rerank_can_finish_after_ten_seconds_only_within_declared_deadlines(
    monkeypatch, rerank_limit, outer, passes
):
    import citeweave.trace as trace

    first, _, retriever, _, _, _ = fixture_retriever(monkeypatch)
    monkeypatch.setattr(units, "settings", lambda: NS(structural_rerank_timeout_seconds=rerank_limit))
    monkeypatch.setattr(navigation, "settings", lambda: NS(structural_retrieval_timeout_seconds=120))
    now = [100.0]
    monkeypatch.setattr(trace, "time", NS(monotonic=lambda: now[0]))
    original_rank = retriever.model.structural_rerank
    remaining = []

    def slow_rank(*args):
        now[0] += 11
        remaining.append(network_timeout(90))
        return original_rank(*args)

    retriever.model.structural_rerank = slow_rank
    expected = nullcontext() if passes else pytest.raises(TimeoutError, match="stage_deadline_exhausted")
    with expected, bounded_stage(outer):
        chunks, _ = retriever.retrieve("receiver message conditions", [str(first.version)])
        if passes:
            assert chunks and remaining == [34]
