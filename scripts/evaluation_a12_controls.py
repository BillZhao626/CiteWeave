"""Actual owned source controls; archived anchors never enter product prompts."""

import argparse
import json
from uuid import UUID

from evaluation_a11 import TracedRetriever
from evaluation_a12_diagnostics import OLD, RUN
from evaluation_e4bc import load
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure

from citeweave.agent_research import ResearchTools
from citeweave.agent_tools import ReadOnlyTools
from citeweave.conversation_contract import Scope
from citeweave.db import migrate


def proposal(name, arguments, identity):
    return dict(id=identity, type="function", function=dict(name=name, arguments=json.dumps(arguments)))


def controls(dataset, bindings, store, owner, external):
    migrate()
    configure("group60")
    by = {b.source.id: b for b in bindings}
    workspace, kb = UUID(bindings[0].workspace_id), UUID(bindings[0].kb_id)
    records = []
    for task, sources, forward in (
        ("http-versions", ("rfc2616", "rfc9111"), 32),
        ("reverse-condition", ("rfc2119",), 8),
        ("exact-source", ("rfc3339",), 8),
    ):
        old = load(OLD / "attempt-01" / ("agent-" + task + ".json"))
        anchors = [
            e
            for e in old["view"]["trace"]
            if e["kind"] == "tool_result" and e["result"]["tool"] == "read_evidence_span"
        ]
        scope = Scope(kb_id=kb, version_ids=tuple(UUID(by[s].document_version_id) for s in sources))
        candidate = ResearchTools(workspace, scope, TracedRetriever(store, task))
        baseline = ReadOnlyTools(workspace, scope, candidate.retriever)
        for n, event in enumerate(anchors):
            arguments = json.loads(event["proposal"]["function"]["arguments"])
            arguments.pop("adjacent_children", None)
            original = baseline.execute(proposal("read_evidence_span", arguments, "base-" + str(n)))
            assert original.status == "OK"
            exact = candidate.remember(baseline.citations[arguments["evidence_id"]])
            candidate.inventory.observe(original.model_copy(update={"data": {"evidence": [exact]}}))
            result = candidate.execute(
                proposal(
                    "read_evidence_span", {**arguments, "forward_children": forward}, "forward-" + str(n)
                )
            )
            store.write(task + "-window-" + str(n), result)
            if result.status != "OK":
                raise ValueError("a12_actual_window_control_failed")
            records.append(
                dict(
                    task=task,
                    anchor=arguments,
                    forward_children=forward,
                    evidence_count=len(result.data["evidence"]),
                    quote_bytes=sum(len(e["quote"].encode()) for e in result.data["evidence"]),
                    quotes=[e["quote"] for e in result.data["evidence"]],
                )
            )
        if task == "http-versions":
            text = "\n".join(records[-1]["quotes"])
            assert all(
                s in text
                for s in ("PUT", "DELETE", "POST", "same as in the Request-URI", "SHOULD invalidate")
            )
    scope = Scope(
        kb_id=kb,
        version_ids=(UUID(by["nist800145"].document_version_id), UUID(by["usgs-c1301"].document_version_id)),
    )
    candidate = ResearchTools(workspace, scope, TracedRetriever(store, "alias-controls"))
    negatives = []
    for identity, args in (
        ("unobserved", dict(query="measurement", source_ref="S1")),
        ("guessed-uuid", dict(query="measurement", document_version_id=str(scope.version_ids[0]))),
    ):
        result = candidate.execute(proposal("search_evidence", args, identity))
        assert result.status in {"DENIED", "INVALID_ARGUMENT"}
        negatives.append(result.model_dump(mode="json"))
    observed = candidate.execute(
        proposal(
            "search_evidence",
            dict(query="measured service metering USGS sediment turbidity velocity"),
            "actual-all",
        )
    )
    assert observed.status == "OK"
    store.write("actual-multiple-sources", observed)
    assert set(candidate.inventory.sources) == set(map(str, scope.version_ids))
    actual = candidate.execute(
        proposal(
            "search_evidence",
            dict(
                query="measured service metering",
                source_ref=candidate.inventory.sources[str(scope.version_ids[0])]["source_ref"],
            ),
            "actual-located",
        )
    )
    assert actual.status == "OK" and all(
        e["document_version_id"] == str(scope.version_ids[0]) for e in actual.data["evidence"]
    )
    store.write("actual-located", actual)
    for identity, arguments in (
        (
            "wrong-version",
            dict(
                document_version_id=str(scope.version_ids[1]),
                evidence_id=actual.data["evidence"][0]["evidence_id"],
            ),
        ),
        (
            "unobserved-anchor",
            dict(
                document_version_id=str(scope.version_ids[0]),
                evidence_id="11111111-1111-4111-8111-111111111111",
            ),
        ),
        (
            "unauthorized-version",
            dict(
                document_version_id="11111111-1111-4111-8111-111111111111",
                evidence_id=actual.data["evidence"][0]["evidence_id"],
            ),
        ),
    ):
        r = candidate.execute(proposal("read_evidence_span", arguments, identity))
        assert r.status == "DENIED"
        negatives.append(r.model_dump(mode="json"))
    store.write(
        "source-controls",
        dict(
            provider_calls=0,
            records=records,
            negative_controls=negatives,
            observed_inventory=candidate.inventory.message(),
            passed=True,
            gold_in_product=False,
        ),
    )
    Store(RUN).write(
        "source-control-gate",
        dict(passed=True, provider_calls=0, path=store.root.relative_to(RUN).as_posix()),
    )
    print("A12_ACTUAL_SOURCE_CONTROLS_PASS", len(records), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="source-controls-01")
    args = parser.parse_args()
    try:
        restore(
            RUN / args.output,
            work=controls,
            store_factory=Store,
            environment=RUN / "environment-01",
            restore_timeout=30,
        )
    except Exception as exc:
        Store(RUN / args.output).write(
            "failure",
            dict(
                error_class=type(exc).__name__,
                safe_code=str(exc) if str(exc).startswith("a12_") else "local_source_controls_failed",
            ),
        )
        raise SystemExit(1) from None
