"""Counterexamples on authored sources for the optional relation profile."""

from copy import deepcopy
from types import SimpleNamespace as Obj

import pytest
from test_passage_links import fixture

from citeweave import passage_related as rel
from citeweave.retained_passages import RELATED, REVISION


def child(rows, kind="page"):
    return {
        "p": dict(
            parent=Obj(id="p", kind=kind, confidence="FALLBACK_PAGE", content_ids=list(range(len(rows)))),
            span_ids=list(range(len(rows))),
            row=Obj(retrieval_text=" ".join(rows)),
        )
    }


@pytest.mark.parametrize("bad", ["", "name", "prior", "unrelated", "same", "cut"])
def test_parallel_needs_both_outcomes(bad):
    rows = [
        "Secure exports require a local grant.",
        "If either of these checks is missing, only names are exported.",
        "Secure imports require a local grant.",
        "If either of these checks is missing, only names are imported.",
    ]
    r, a = fixture(rows)
    prior = {0, 1, 2}
    q = "Compare the secure exports and imports, what can be exported or imported?"
    if bad == "name":
        q = "Compare the secure exports and transfers. What can be exported?"
    if bad == "prior":
        prior.add(3)
    if bad == "unrelated":
        a[3].text = a[3].text.replace("these", "those")
    if bad == "same":
        a[3].text = a[1].text
    if bad == "cut":
        r["p"]["selected"].remove(3)
    assert bool(list(rel.parallel(r, a, prior, q))) == (not bad)


@pytest.mark.parametrize("bad", ["", "repeat", "unknown", "time", "operation", "dest", "version", "limit"])
def test_records_require_same_kind_and_operation(bad):
    rows = [
        "   $ recorder import file",
        "     writing <batch 2022-02-01 12:00:00> to",
        "       /cache/",
        "   $ recorder import next",
        "     writing <batch 2022-02-01 12:00:30> to /stage/",
    ]
    if bad == "repeat":
        rows[4] = rows[4].replace("batch", "delta")
    if bad == "operation":
        rows[3] = rows[3].replace("import", "export")
    if bad == "dest":
        rows[2] = "In other news"
    q = "Which batch timestamps for import?"
    if bad == "unknown":
        q = q.replace("batch", "packet")
    if bad == "time":
        q = q.replace("timestamps", "settings")
    _, a = fixture(rows)
    selected = child(rows)
    if bad == "version":
        a[2].version_id = "stale"
    if bad == "limit":
        a = {-k: None for k in range(1, rel.SUPPLEMENT_READ_LIMIT + 1)}
    audit = {}
    it = rel.receipts(Obj(), selected, ["p"], a, set(), q, "v", audit)
    if bad == "version":
        with pytest.raises(ValueError, match="unbound_ranked_region"):
            list(it)
        return
    out = list(it)
    assert len(out) == int(not bad)
    if out:
        assert out[0]["records"] == [[1, 2], [4]]
    if bad == "limit":
        assert audit["read_limit_skips"] == ["p"]


@pytest.mark.parametrize("bad", ["", "rank", "duplicate", "exec", "flag", "missing", "prior", "cut"])
def test_unique_switch(bad):
    rows = [".. code-block:: shell", "    runner --trim", "This reduces storage."]
    if bad == "duplicate":
        rows *= 2
    if bad == "cut":
        rows[-1] = rows[-1][:-1]
    c = child(rows)
    _, a = fixture(rows)
    if bad == "rank":
        c["p"]["span_ids"] = [0, 2]
    q = "Does runner --trim reduce storage?"
    if bad == "exec":
        q = q.replace("runner", "reader")
    if bad == "flag":
        q = q.replace("--trim", "--trim-extra")
    if bad == "missing":
        c["p"]["row"].retrieval_text = ""
    out = list(rel.switches(None, c, ["p"], a, {1} if bad == "prior" else set(), q, "v", None))
    assert len(out) == int(not bad)


def test_summary_switch_requires_output_request():
    rows = [
        "When the package is missing, it is **fail**.",
        "The package report shows skipped items with -r and filters.",
        ".. code-block:: shell",
        "    runner -rxS # includes failed packages",
    ]
    r, a = fixture(rows)
    q = "Which summary switch shows a missing package?"
    assert len(list(rel.short_examples(r, a, set(), q))) == 1
    assert not list(rel.short_examples(r, a, set(), q.replace("summary", "other")))
    assert not list(rel.short_examples(r, a, set(), q + " Is it --run?"))


@pytest.mark.parametrize("bad", ["", "header", "rank", "tail", "symbol", "query", "count"])
def test_transcript_has_closed_fields_and_known_codes(bad):
    rows = [
        ".. code-block:: shell",
        " $ repo list",
        "   R /old",
        "   C /new",
        "   Removed: 1",
        "   Changed: 1",
        "Codes in use",
        "+---+---+",
        "| R | removed |",
        "+---+---+",
        "| C | changed |",
        "+---+---+",
    ]
    r, a = fixture(rows)
    if bad == "header":
        a[0].text = "example"
    if bad == "rank":
        r["p"]["rank"] = {}
    if bad == "tail":
        r["p"]["selected"].remove(6)
    if bad == "symbol":
        a[10].text = "| D | deleted |"
    if bad == "count":
        a[5].text = "    ..."
    q = "Which list codes are in use?" if bad != "query" else "Which list option exists?"
    out = list(rel.labelled(r, a, {8}, q))
    assert len(out) == int(not bad)
    if out:
        assert out[0]["rows"] == [10]


def pages(left, right):
    a, x = fixture(left)
    b, y = fixture(right, parent="q", n=3, start=len(x))
    for row in x.values():
        for k in ("top", "bottom"):
            row.evidence["boxes"][0][k] += 0.7
    c = {
        "p": dict(parent=Obj(kind="partition"), physical_edges=(0, len(x) - 1)),
        "q": dict(parent=Obj(kind="page")),
    }
    return a | b, x | y, c


@pytest.mark.parametrize(
    "bad", ["", "name", "stale", "partial", "gap", "duplicate", "edge", "arg", "invalid", "same", "seen"]
)
def test_cross_page_function(bad):
    r, a, c = pages(
        ["    async def receive(msg):", "        print('read')"],
        ["        await emit(msg)", "        print('ok')", "    def result():"],
    )
    q = "Which expression is inside receive?"
    if bad == "name":
        q = q.replace("receive", "receiver")
    if bad == "stale":
        a[2].version_id = "other"
    if bad == "partial":
        r["q"]["selected"].remove(4)
    if bad == "gap":
        a[1].evidence["block_id"] = "page-2-line-3-part-0"
    if bad == "duplicate":
        a[4].text = a[0].text
    if bad == "edge":
        c["p"]["physical_edges"] = (0, 2)
    if bad == "arg":
        a[2].text = "        await emit(text)"
    if bad == "invalid":
        a[2].text = "        await emit(msg"
    if bad == "same":
        a[2].evidence["boxes"][0]["page_index"] = 2
    out = list(rel.named_functions(r, c, a, set(a) if bad == "seen" else set(), q))
    assert len(out) == int(not bad)
    if out:
        assert out[0]["continuation"] == dict(parent="q", anchor="q", ids=[2, 3])


@pytest.mark.parametrize("bad", ["", "case", "missing", "stale", "gap", "phase"])
def test_seam_with_named_token(bad):
    r, a, c = pages(["A clause.", "The name ``get_rows`` applies"], ["when the file exists."])
    c["p"]["parent"].kind = "page"
    if bad == "missing":
        r["q"]["selected"].clear()
    if bad == "stale":
        a[2].version_id = "stale"
    if bad == "gap":
        a[2].evidence["boxes"][0]["page_index"] = 4
    if bad == "phase":
        a[2].text = "Heading"
    q = "What is get_rows called?" if bad != "case" else "What is get_row called?"
    assert len(list(rel.seams(None, c, r, a, {0}, q, "v", None))) == int(not bad)


@pytest.mark.parametrize("bad", ["", "role", "history", "other", "gap", "version", "direction"])
def test_same_condition_reference(bad):
    r, a = fixture(
        [
            "For :exc:`BigError`, always stop.",
            "The same rule applies for :exc:`BigError`",
            "in the previous computation.",
        ]
    )
    r["p"]["ids"] = [0, 1]
    r["p"]["selected"] = {0, 1}
    r["q"] = dict(owner="q", ids=[2], selected={2}, rank={2: 3})
    c = {k: dict(parent=Obj(kind="partition")) for k in r}
    if bad == "role":
        a[0].text = "For :exc:`SmallError`, never stop."
    if bad == "history":
        a[2].text = "in the newest computation."
    if bad == "gap":
        a[2].evidence["block_id"] = "page-2-line-4-part-0"
    if bad == "version":
        a[2].version_id = "v2"
    if bad == "direction":
        c["q"]["parent"].kind = "page"
    q = "Does BigError always stop?" if bad != "other" else "What is an error?"
    out = list(rel.partition_refs(r, a, {0}, q, c))
    assert len(out) == int(not bad)
    if out:
        assert out[0]["continuation"]["ids"] == [2]


@pytest.mark.parametrize(
    "bad", ["", "profile", "prior", "missing", "extra", "range", "kind", "reorder", "shape"]
)
def test_clock_admission_is_narrow(bad):
    entry = dict(anchor=6, unit="clocked_records", records=[[21, 22], [24]], ids=[21, 22, 24])
    proof = dict(reason=REVISION, profile=RELATED, original_seeds=list(range(6)), selected=[entry])
    p = Obj(
        seed_child_ids=list(range(7)),
        spans=[Obj(seed_child_id=6, evidence_id=i) for i in entry["ids"]],
        decisions=[proof],
    )
    cfg = Obj(structural_passage_selection=RELATED)
    if bad == "profile":
        cfg.structural_passage_selection = "off"
    if bad == "prior":
        proof["original_seeds"].reverse()
    if bad == "missing":
        p.decisions.clear()
    if bad == "extra":
        p.decisions.append(deepcopy(proof))
    if bad == "range":
        p.spans.pop()
    if bad == "kind":
        entry["unit"] = "switch_effect"
    if bad == "reorder":
        entry["records"].reverse()
    if bad == "shape":
        proof["selected"] = [None]
    assert rel.admit_clock_anchor(p, cfg) == (not bad)
