"""Unseen synthetic boundary and identity counterexamples for the linked profile."""

import json
from types import SimpleNamespace as Obj

import pytest

from citeweave import passage_links as links
from citeweave.generation_context import repeated_measurements


def fixture(rows, *, n=2, start=0, parent="p"):
    ids = list(range(start, start + len(rows)))
    atoms = {
        i: Obj(
            version_id="v",
            text=text,
            evidence=dict(
                block_id=f"page-{n}-line-{i}-part-0",
                locator_kind="pdf_bbox",
                boxes=[dict(page_index=n, top=0.1 + (i - start) * 0.02, bottom=0.11 + (i - start) * 0.02)],
            ),
        )
        for i, text in zip(ids, rows, strict=True)
    }
    return {parent: dict(ids=ids, owner=parent, selected=set(ids), rank=dict.fromkeys(ids, 5))}, atoms


@pytest.mark.parametrize("flaw", ["", "prior", "next", "missing", "upper", "jump", "version", "cut"])
def test_page_partitions_need_authoritative_edges(flaw):
    r, a = fixture(["If the queue is active", "(during scheduling),"], n=2)
    p, b = fixture(["the queue accepts messages.", "New messages are logged."], n=3, start=2, parent="q")
    for v in a.values():
        v.evidence["boxes"][0]["top"] += 0.6
        v.evidence["boxes"][0]["bottom"] += 0.6
    children = {"p": dict(physical_edges=(0, 1)), "q": dict(physical_edges=(2, 3))}
    if flaw == "prior":
        children["p"]["physical_edges"] = (0, 7)
    if flaw == "next":
        children["q"]["physical_edges"] = (7, 3)
    if flaw == "missing":
        children["p"].clear()
    if flaw == "upper":
        b[2].text = "New queue starts."
    if flaw == "jump":
        b[2].evidence["block_id"] = "page-3-line-1-part-0"
    if flaw == "version":
        b[2].version_id = "old"
    if flaw == "cut":
        p["q"]["selected"].remove(3)
    entries = list(links.interrupted(r | p, children, a | b, {0, 3}, "What if the queue is active?"))
    assert len(entries) == int(not flaw)
    if entries:
        assert entries[0]["ids"] == [0, 1, 2] and entries[0]["continuation"]["ids"] == [2]


def test_column_needs_matching_option_or_no_extension():
    r, a = fixture(
        [
            "Server variables",
            "JOB_HOST   Selected host for the server (--host)",
            "JOB_FILE   Host file (--certificate-file)",
        ]
    )
    r["p"]["selected"] = {0}
    report = {}

    def read(keys):
        return {i: a[i] for i in keys}

    def select(question):
        return [
            v["ids"] for v in links.column_alias(Obj(atoms=read), r, {0: a[0]}, {0}, question, "v", report)
        ]

    assert select("Which server variable gives the host file?") == [[1]]
    assert report["column_read"] == 2
    assert not select("Which host file?")
    a[2].version_id = "other"
    with pytest.raises(ValueError, match="table_geometry"):
        select("Which server variable gives the host file?")


def test_match_literal_to_position():
    r, a = fixture(["Syntax", "A leading `~` selects the origin."])

    def select(q):
        return list(links.described_symbol(r, a, {0}, q))

    assert select("How is a leading tilde used to select an origin?")
    assert not select("How is a trailing tilde used to select an origin?")
    assert not select("How is a leading plus used to select an origin?")
    assert not select("Tell me about a leading tilde and dot in an origin.")


def test_comment_and_default_belong_with_queried_pipeline():
    r, a = fixture(
        [
            ".. code-block:: shell",
            "   # Example only",
            "   $ cat input.csv | parser",
            "This accepts input.csv.",
            "The default output is",
            "a table.",
        ]
    )
    q = "Show the pipeline for input.csv and default output."
    assert next(links.annotated_example(r, a, set(), q))["ids"] == list(range(6))
    assert not list(links.annotated_example(r, a, set(), q.replace("input", "other")))
    r["p"]["selected"].remove(1)
    assert not list(links.annotated_example(r, a, set(), q))


def test_numeric_label_reuse_and_explicit_commands():
    r, a = fixture(
        [
            "  processed 123 records",
            "  batch abcde345 finished",
            ".. code-block:: console",
            "  $ tool get file.txt | write",
            "End.",
            "Related batch abcde345",
        ]
    )
    q = "Which batch? Show the command piping file.txt to write."
    assert [z["unit"] for z in links.records(r, a, {0, 5}, q)] == ["output_record", "argument_example"]
    assert not list(links.records(r, a, {0}, q.replace("command", "mode")))
    assert not list(links.records(r, a, {0}, q.replace("file.txt", "z.txt")))


@pytest.mark.parametrize("case", ["", "name", "same", "request", "shape"])
def test_numeric_report_distinguishes_repeated_measurements_from_repeated_strings(case):
    rows = ["Entries: 3 new, 4 old", "Entries: 2 new, 5 old", "Errors: 5 new, 1 old", "Errors: 2 new, 3 old"]
    if case == "name":
        rows[1] = "Warnings: 4 new, 3 old"
    if case == "same":
        rows[1] = rows[0]
    encoded = json.dumps(dict(evidence=[dict(text=s) for s in rows]))
    body = "{}\n" + encoded
    if case == "request":
        body = encoded + "\n{}"
    if case == "shape":
        body = encoded
    assert repeated_measurements([{}, dict(role="user", content=body)]) == (not case)


@pytest.mark.parametrize(
    "effort,switch,mode", [("low", False, "enabled"), ("high", True, "enabled"), ("low", True, "disabled")]
)
def test_record_profile_measures_actual_request(monkeypatch, effort, switch, mode):
    from citeweave.conversation_contract import CoreConflict
    from citeweave.conversation_runtime import RuntimeCalls
    from citeweave.provider_accounting import validate_thinking_request
    from citeweave.settings import settings

    monkeypatch.setattr(settings(), "generation_record_output", switch)
    monkeypatch.setattr(settings(), "deepseek_model", "deepseek-flash")
    plan = Obj(purpose="generation", output_tokens=4096, input_tokens=200, request_hash=None)
    worker = Obj(
        policy=Obj(phases=[plan], generation_reasoning_effort=effort, context_max_bytes=64000),
        accounting=Obj(measure=lambda body: dict(input_tokens=150)),
        local_backend=None,
    )
    text = "{}\n" + json.dumps(
        dict(evidence=[dict(text=f"{key}: {n} of 9") for key in ("green", "red") for n in (2, 7)])
    )
    messages = [dict(role="system", content="Answer."), dict(role="user", content=text)]
    body, _ = RuntimeCalls.request(worker, "generation", messages)
    validate_thinking_request(body)
    assert body["messages"] == messages and body["thinking"] == {"type": mode} and body["max_tokens"] == 4096
    plan.input_tokens = 149
    with pytest.raises(CoreConflict, match="provider_input_authorization_exceeded"):
        RuntimeCalls.request(worker, "generation", messages)


@pytest.mark.parametrize(
    "flaw", ["", "not asked", "file", "page", "version", "wrong type", "not in ranked text", "missing"]
)
def test_diagnostic_needs_a_real_preceding_source_line(flaw):
    r, a = fixture(
        ["    E    IndexError: index out of range", "    app.py:8: IndexError"], n=2, start=1, parent="r"
    )
    _, left = fixture(["    >   items[9]"], n=1)
    left[0].evidence["boxes"][0].update(top=0.85, bottom=0.9)
    c = {
        "r": dict(
            parent=Obj(kind="page", content_ids=[1, 2], confidence="FALLBACK_PAGE"),
            span_ids=[1, 2],
            row=Obj(retrieval_text="errors"),
        ),
        "l": dict(
            parent=Obj(id="l", kind="page", content_ids=[0], confidence="FALLBACK_PAGE"),
            span_ids=[0],
            row=Obj(retrieval_text="> items[9]"),
        ),
    }
    if flaw == "page":
        left[0].evidence["boxes"][0]["page_index"] = 0
    if flaw == "version":
        left[0].version_id = "earlier"
    if flaw == "file":
        a[2].text = "    Next."
    if flaw == "wrong type":
        a[2].text = "    app.py:8: TypeError"
    if flaw == "not in ranked text":
        c["l"]["row"].retrieval_text = "unrelated code"
    if flaw == "missing":
        r["r"]["selected"].remove(2)
    q = (
        "What does this assertion test?"
        if flaw == "not asked"
        else "Where is the failure? Show the location."
    )
    rows = list(links.diagnostics(Obj(atoms=lambda ids: left), r, c, list(c), a, set(), q, "v", {}))
    assert [x["ids"] for x in rows] == ([] if flaw else [[0, 1, 2]])


@pytest.mark.parametrize("fault", ["", "gap", "one", "different", "prior", "missing"])
def test_log_headers_are_only_added_under_shared_record_ambiguity(fault):
    rows = [
        ".. code-block:: console",
        "    $ measure --full",
        "    warmup",
        "    Rows: 3 new, 1 old",
        "    Cols: 2 new, 4 old",
    ]
    r, a = fixture(rows)
    rows[1] = "    $ measure --incremental"
    if fault == "different":
        rows[4] = "    Errors: 0 new, 2 old"
    sec, b = fixture(rows, n=3, start=5, parent="q")
    if fault != "one":
        r.update(sec)
        a.update(b)
    if fault == "gap":
        a[2].evidence["block_id"] = "page-2-line-6-part-0"
    if fault == "missing":
        r["p"]["selected"].remove(2)
    old = {3, 4, 8, 9}
    if fault == "prior":
        old.add(1)
    hits = [p["ids"] for p in links.transcript_starts(r, a, old)]
    assert hits == ([] if fault else [[1, 2, 3], [6, 7, 8]])
