"""Opt-in application tests with real PG, Qdrant and original synthetic documents.

Generation receipts for note-installation tests are simulated. No LLM sends.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from test_office_parsing import archive, docx_parts, xlsx_parts

from citeweave import catalog, schemas
from citeweave.api import create_app
from citeweave.briefing import api
from citeweave.briefing.contract import ReadResult
from citeweave.briefing.gloss import request, targets
from citeweave.briefing.notes import Receipt, install
from citeweave.db import migrate, transaction
from citeweave.domain import ReadingNoteRow, ReadingTurnRow, VersionRow
from citeweave.ingestion import run_ingestion
from citeweave.settings import settings

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.getenv("CW_RUN_INTEGRATION"), reason="requires isolated PG/Qdrant and local model gateway"
    ),
]
TOKEN = "synthetic-unit-integration-token-only"


def client(ws):
    return TestClient(create_app(TOKEN, ws), headers={"Authorization": "Bearer " + TOKEN})


def submit(c, url, body, key=None):
    return c.post(url, json=body, headers={"Idempotency-Key": key or str(uuid4())})


@pytest.fixture(scope="module")
def workspace():
    migrate()
    ws = uuid4()
    kb, _ = catalog.create_kb(ws, schemas.KnowledgeBaseCreate(name="Synthetic city policy"), "new")

    def seed(n):
        rows = [
            "Meeting report #41",
            "Agreement:",
            "The following conditions apply to the city passes:",
            f"Standard passes are valid for {n} days.",
            "Note: The night service is optional.",
            "Open issue: late applications are not agreed.",
        ]
        body = archive(docx_parts("".join(f"<w:p><w:r><w:t>{row}</w:t></w:r></w:p>" for row in rows)))
        entry = catalog.upload(
            ws, kb.id, body, "policy.docx", "original", "k" + str(n), None, "docx-structure-v2"
        )

        run_ingestion(str(entry.job.id))
        with transaction() as db:
            assert db.get(VersionRow, entry.version.id).status == "READY"
        return str(entry.version.id)

    first, second = seed(7), seed(8)
    return ws, kb.id, f"/v1/knowledge-bases/{kb.id}/readings", first, second


def read_count(ws):
    with transaction() as db:
        return db.scalar(
            select(func.count()).select_from(ReadingTurnRow).where(ReadingTurnRow.workspace_id == ws)
        )


def test_http_isolation_reopen_and_conflicting_request(workspace):
    ws, kb, url, first, second = workspace
    request1 = dict(question="哪些已经明确，哪些还在讨论？", version_ids=[first, second])
    with client(ws) as c:
        one = submit(c, url, request1, "sample")
        assert one.status_code == 200
        data = one.json()
        b = data["reading"]
        assert submit(c, url, request1, "sample").json() == data
        assert submit(c, url, {**request1, "question": "changed"}, "sample").status_code == 409
        assert len(b["documents"]) == 2
        ranges = {r["label"]: r for r in b["references"]}
        quotes = {r["label"]: r["text"] for r in data["excerpts"]}
        for version, source, count in zip((first, second), b["documents"], (7, 8), strict=True):
            group = next(p for p in source["points"] if p["category"] == "decision")
            assert {ranges[label]["version_id"] for label in group["labels"]} == {version}
            assert str(count) + " days" in quotes[group["continuation"][0]]
        item = url + "/" + b["id"]
        ref = item + "/references/" + group["continuation"][0]
        assert c.get(item).json() == data
        assert [x["text"] for x in c.get(ref).json()["blocks"] if x["selected"]] == [
            quotes[group["continuation"][0]]
        ]
        assert c.get(ref + "?center=9999").status_code == 422
        assert c.get(item + "/references/E987").status_code == 404
        thread_path = url + "?thread_id=" + b["thread_id"]
        assert c.get(thread_path).json()[0]["version_ids"] == [first, second]
        assert all(x.get("version_ids") is None for x in c.get(url).json())
        with client(uuid4()) as foreign:
            for path in (url, item, ref, thread_path):
                assert foreign.get(path).status_code in (403, 404)
            assert submit(foreign, url, request1).status_code in (403, 404)
    with client(ws) as reopened:
        assert reopened.get(item).json() == data


def test_resume_returns_only_an_authorized_head_not_newest_library_or_full_history(workspace):
    ws, kb, path, first, _ = workspace
    resume = "/v1/reading-resume"
    with client(ws) as c:
        base = submit(c, path, dict(question="哪些还没有决定？", version_ids=[first])).json()["reading"]
        child = submit(
            c,
            path,
            dict(
                question="原文在哪里？", version_ids=[first], thread_id=base["id"], expected_head=base["id"]
            ),
        ).json()["reading"]
        newer, _ = catalog.create_kb(
            ws, schemas.KnowledgeBaseCreate(name="A deliberately newer empty library"), "resume-empty"
        )
        assert newer.id != kb
        before = read_count(ws)
        response = c.get(resume)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert response.json() == {
            "kb_id": str(kb),
            "id": child["id"],
            "library": "Synthetic city policy",
            "created_at": child["created_at"],
        }
        # Looking at another answer cannot change the latest committed head.
        assert c.get(path + "/" + base["id"]).status_code == 200
        assert c.get(resume).json() == response.json()
        assert read_count(ws) == before
    with client(uuid4()) as outside:
        assert outside.get(resume).json() is None
        assert outside.get(path + "/" + child["id"]).status_code == 404
    with TestClient(create_app(TOKEN, ws)) as guest:
        assert guest.get(resume).status_code == 401


def test_only_one_head_and_one_effective_commit(workspace):
    ws, kb, url, first, _ = workspace
    body = dict(question="总结一下", version_ids=[first])
    prior = read_count(ws)
    with client(ws) as c, ThreadPoolExecutor(3) as pool:
        responses = list(pool.map(lambda _: submit(c, url, body, "same-intent"), range(3)))
        assert {x.status_code for x in responses} == {200}
        assert len({x.json()["reading"]["id"] for x in responses}) == 1
        head = responses[0].json()["reading"]
        next_body = {**body, "thread_id": head["thread_id"], "expected_head": head["id"]}
        replies = list(
            pool.map(lambda n: submit(c, url, {**next_body, "question": "梳理结论 " + str(n)}), range(3))
        )
        assert sorted(r.status_code for r in replies) == [200, 409, 409]
        assert len(c.get(url, params={"thread_id": head["thread_id"]}).json()) == 2
    assert read_count(ws) == prior + 2


def test_failed_final_validation_commits_nothing(workspace, monkeypatch):
    ws, kb, url, first, _ = workspace
    pending = dict(question="只看费用", version_ids=[first])
    prior = read_count(ws)

    def deny(*args):
        raise HTTPException(409, "reading_version_changed")

    with client(ws) as c:
        with monkeypatch.context() as m:
            m.setattr(api, "annotated", deny)
            assert submit(c, url, pending, "retry").status_code == 409
        assert read_count(ws) == prior
        ok = submit(c, url, pending, "retry")
        assert ok.status_code == 200 and read_count(ws) == prior + 1


def fake(b, change=False):
    control = ReadResult.model_validate(b)
    model = "fixture-editor"
    q = request(control, model)
    if change:
        q["messages"][-1]["content"] += " "
    wire = json.dumps(q, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    values = {}
    for i, p in enumerate(targets(control), 1):
        values[f"r{i:02d}"] = (
            "标准票可用 7 天，夜间服务可选。" if p.category == "decision" else "仍未确定是否允许逾期申请。"
        )
    response = json.dumps(
        {
            "model": model,
            "choices": [
                {"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(values)}}
            ],
        }
    ).encode()
    return Receipt(wire, response, sha256(b"synthetic").hexdigest())


def test_local_receipt_never_retroactively_changes_an_answer_or_crosses_versions(workspace, monkeypatch):
    ws, kb, url, first, second = workspace
    monkeypatch.setattr(settings(), "reading_notes_enabled", True)
    with client(ws) as c:
        body = dict(question="哪些已经明确？", version_ids=[first])
        old = submit(c, url, body).json()
        original = ReadResult.model_validate(old).reading
        assert not original.documents[0].points[0].note
        with pytest.raises(HTTPException):
            install(ws, kb, original.id, fake(old, True))
        assert install(ws, kb, original.id, fake(old)) == dict(stored=1, unchanged=0, skipped=0)
        assert install(ws, kb, original.id, fake(old))["unchanged"] == 1
        rebased = submit(c, url, body).json()
        assert "7 天" in rebased["reading"]["documents"][0]["points"][0]["note"]["text"]
        unrelated = submit(c, url, {**body, "version_ids": [second]}).json()
        assert unrelated["reading"]["documents"][0]["points"][0]["note"] is None
        monkeypatch.setattr(settings(), "reading_notes_enabled", False)
        assert submit(c, url, body).json()["reading"]["documents"][0]["points"][0]["note"] is None
        assert c.get(url + "/" + str(original.id)).json() == old
        assert c.get(url + "/" + rebased["reading"]["id"]).json() == rebased
    with transaction() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(ReadingNoteRow).where(ReadingNoteRow.workspace_id == ws)
            )
            == 1
        )


def test_source_return_is_explicit_and_a_clear_fences_earlier_focus(workspace):
    ws, kb, url, first, second = workspace
    with client(ws) as c:

        def ask(question, ids, prior=None):
            b = dict(version_ids=ids, question=question)
            if prior:
                b.update(thread_id=prior["thread_id"], expected_head=prior["id"])
            response = submit(c, url, b)
            assert response.status_code == 200
            return response.json()["reading"]

        start = ask("查找“passes”", [first])
        off = ask("换个话题，查找“service”", [second], start)
        back = ask("回到那份报告，待定事项有哪些？", [first], off)
        assert back["focus"]["origin"] == "returned"
        assert back["focus"]["topic"] == "passes"
        assert back["focus"]["turn_id"] == start["id"]
        clear = ask("取消主题限定，概括整份报告", [first], back)
        other = ask("查找“service”", [second], clear)
        again = ask("回到那份报告，待定事项有哪些？", [first], other)
        assert again["focus"]["purpose"] == "clarify" and not again["focus"]["terms"]
        assert not again["claims"]
        assert c.get(url + "/" + start["id"]).json()["reading"] == start


def test_literal_lead_and_subset_import_bind_the_verified_group(workspace, monkeypatch):
    monkeypatch.setattr(settings(), "reading_notes_enabled", False)
    ws, kb, url, first, _ = workspace
    with client(ws) as c:
        result = submit(c, url, dict(question="哪些已经明确？", version_ids=[first])).json()
        b = ReadResult.model_validate(result)
        point = b.reading.documents[0].points[0]
        claim = b.reading.claims[0]
        assert claim.quotes and point.target in claim.quotes
        modified = json.loads(json.dumps(result))
        modified["excerpts"][0]["text"] += "!"
        with pytest.raises(ValueError):
            ReadResult.model_validate(modified)
        other = point.target + "0"
        with pytest.raises(HTTPException):
            install(ws, kb, b.reading.id, fake(result), labels=(other,))
        assert c.get(url + "/" + str(b.reading.id)).json() == result


def test_preview_only_returns_counts_for_a_verified_version_and_writes_no_turn(workspace):
    ws, _, url, first, other = workspace
    endpoint = url + "/coverage"
    body = {"version_ids": [other, first]}
    before = read_count(ws)
    with client(ws) as c, client(uuid4()) as foreign:
        assert foreign.post(endpoint, json=body).status_code in (403, 404)
        assert c.post(endpoint, json={"version_ids": [first, first]}).status_code == 422
        assert c.post(endpoint, json={"version_ids": [first, str(uuid4())]}).status_code == 404
        assert (
            c.post(endpoint, json={**body, "question": "preview cannot carry questions"}).status_code == 422
        )
        r = c.post(endpoint, json=body)
        assert r.status_code == 200
        rows = r.json()
        assert [i["version_id"] for i in rows] == [other, first]
        assert all(
            set(x) == {"version_id", "paragraphs", "headings", "table_blocks", "readable_tables", "gaps"}
            and x["paragraphs"] > 0
            and x["readable_tables"] == 0
            for x in rows
        )
        assert foreign.post(endpoint, json=body).status_code in (403, 404)
        assert read_count(ws) == before


@pytest.mark.parametrize("prepared", [False, True])
def test_value_location_is_one_pinnable_paragraph_across_physical_pieces(workspace, monkeypatch, prepared):
    from citeweave.briefing import word_layout

    ws, kb, url, _, _ = workspace
    f = settings()
    monkeypatch.setattr(f, "reading_research_enabled", True)
    monkeypatch.setattr(f, "reading_topic_evolution_enabled", True)
    monkeypatch.setattr(f, "reading_condition_passages_enabled", False)
    monkeypatch.setattr(f, "reading_quantity_review_enabled", True)
    background = ("Receiver settings. " * 60)[:958] + " "
    article = background + "1.25 V was the input rail only."
    rows = ["Trial A", article, "The ADC input is limited to 11.25 V in another range."]
    content = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in rows)))
    upload = catalog.upload(ws, kb, content, "input-test.docx", "original", "rail", None, "docx-structure-v2")
    run_ingestion(str(upload.job.id))
    if prepared:
        monkeypatch.setattr(f, "workspace_id", ws)
        pins = word_layout.prepare(kb, (upload.version.id,), research=True)
        monkeypatch.setattr(f, "reading_docx_layouts", pins)
    req = {"question": "ADC 的 1.25 V 属于哪些条件？", "version_ids": [str(upload.version.id)]}
    with client(ws) as c:
        before = read_count(ws)
        r = submit(c, url, req, f"rail-new-{prepared}")
        assert r.status_code == 200
        got = r.json()
        assert submit(c, url, req, f"rail-new-{prepared}").json() == got
        assert read_count(ws) == before + 1
        turn = got["reading"]["id"]
        path = url + "/" + turn
        proof = got["reading"]["condition_passages"]
        assert proof["matched_paragraphs"] == len(proof["groups"]) == 1
        assert proof["groups"][0]["match_span"] == [959, 965]
        assert len(proof["groups"][0]["references"]) == 2
        assert "".join(item["text"] for item in got["condition_lines"]) == article
        opened = c.get(path + "/references/Q1").json()
        assert opened["paragraphs"][0]["text_sha256"] == sha256(article.encode()).hexdigest()
        choices = c.get(path + "/research").json()
        group = choices["groups"][0]
        assert group["key"] == "condition-Q1" and group["labels"] == ["Q1", "Q2"]
        op = str(uuid4())
        target = "/v1/research-topics/" + op
        change = {
            "kb_id": str(kb),
            "reading_id": turn,
            "title": "Input range",
            "kind": "pin",
            "slots": ["condition-Q2"],
            "evidence_digest": choices["evidence_digest"],
        }
        mutation = {"operation_id": op, "change": change}
        assert c.put(target, json=mutation).status_code == 409
        change["slots"] = ["condition-Q1"]
        change["evidence_digest"] = "e" * 64
        assert c.put(target, json=mutation).status_code == 409
        change["evidence_digest"] = choices["evidence_digest"]
        pinned = c.put(target, json=mutation)
        assert pinned.status_code == 200
        assert c.put(target, json=mutation).json() == pinned.json()
    monkeypatch.setattr(f, "reading_quantity_review_enabled", False)
    monkeypatch.setattr(f, "reading_docx_layouts", {})
    with client(ws) as c:
        assert c.get(path).json() == got
        assert c.get(target).json() == pinned.json()
        assert len(c.get(target).json()["entries"][0]["material"]["originals"]) == 2
        source = target + f"/sources/{op}/Q2?revision_id={op}"
        assert c.get(source).json()["paragraphs"] == opened["paragraphs"]
        assert not submit(c, url, req, "rail-legacy").json()["reading"].get("condition_passages")
    with client(uuid4()) as other:
        assert other.get(source).status_code in {403, 404}
        assert other.get(path + "/research").status_code in {403, 404}


@pytest.mark.parametrize("layout_mode", ["none", "other", "legacy", "research", "missing"])
def test_measurement_opening_keeps_a_qualified_source_after_switch_off(workspace, monkeypatch, layout_mode):
    from uuid import UUID

    from citeweave.briefing import word_layout

    ws, kb, url, first, _ = workspace
    rows = [
        "Power budget",
        "Agreement:",
        "The DSP draws 5 mW in sleep mode.",
        "Note: This excludes the external oscillator.",
        "The DSP draws 15 mW during capture.",
    ]
    content = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in rows)))
    upload = catalog.upload(ws, kb, content, "measure.docx", "original", "meter", None, "docx-structure-v2")
    run_ingestion(str(upload.job.id))
    request = {"question": "DSP 的 5 mW 是在什么条件下？", "version_ids": [str(upload.version.id)]}
    if layout_mode != "none":
        monkeypatch.setattr(settings(), "workspace_id", ws)
        version = UUID(first) if layout_mode == "other" else upload.version.id
        pins = word_layout.prepare(kb, (version,), research=layout_mode != "legacy")
        if layout_mode == "missing":
            pins = dict.fromkeys(pins, "2" * 64)
        monkeypatch.setattr(settings(), "reading_docx_layouts", pins)
    flag = "reading_condition_passages_enabled"
    monkeypatch.setattr(settings(), flag, False)
    with client(ws) as c:
        ordinary = submit(c, url, request, f"meter-off-{layout_mode}").json()
        assert not ordinary["reading"].get("condition_passages")
        monkeypatch.setattr(settings(), flag, True)
        before = read_count(ws)
        choice = submit(c, url, request, f"meter-on-{layout_mode}")
        assert choice.status_code == 200
        data = choice.json()
        assert [r["text"] for r in data["condition_lines"]] == rows[1:4]
        assert data["excerpts"] == ordinary["excerpts"]
        assert data["reading"]["references"] == ordinary["reading"]["references"]
        assert submit(c, url, request, f"meter-on-{layout_mode}").json() == data
        assert read_count(ws) == before + 1
    monkeypatch.setattr(settings(), flag, False)
    monkeypatch.setattr(settings(), "reading_docx_layouts", {})
    receipt = url + "/" + data["reading"]["id"]
    note = receipt + "/references/" + data["condition_lines"][-1]["label"]
    with client(ws) as c:
        assert c.get(receipt).json() == data
        assert c.get(url + "/" + ordinary["reading"]["id"]).json() == ordinary
        opened = c.get(note).json()
        assert opened["reference"]["version_id"] == str(upload.version.id)
        assert [b["text"] for b in opened["blocks"] if b["selected"]] == rows[3:4]
        assert c.get(receipt + "/references/Q9").status_code == 404
    with client(uuid4()) as other:
        assert other.get(note).status_code in (403, 404)


def test_preview_and_send_join_the_same_cold_load_without_losing_a_turn(workspace, monkeypatch):
    from threading import Event

    from citeweave.briefing import sources

    ws, _, url, first, _ = workspace
    started = Event()
    release = Event()
    waiting = Event()
    counter = []
    original = sources._assemble
    building = sources.ProjectionCache.building

    def slow(*args, with_markers=False, with_notation=False, with_tables=False, with_discussion=False):
        counter.append(1)
        started.set()
        if not release.wait(12):
            raise ValueError("guard_expired")
        return original(
            *args,
            with_markers=with_markers,
            with_notation=with_notation,
            with_tables=with_tables,
            with_discussion=with_discussion,
        )

    def join(self, key):
        if started.is_set():
            waiting.set()
        return building(self, key)

    monkeypatch.setattr(sources, "_assemble", slow)
    monkeypatch.setattr(sources.ProjectionCache, "building", join)
    before = read_count(ws)
    with client(ws) as c, ThreadPoolExecutor(max_workers=2) as pool:
        body = {"version_ids": [first]}
        preview = pool.submit(c.post, url + "/coverage", json=body)
        try:
            assert started.wait(5)
            assert c.post(url + "/coverage", json=body).status_code == 409
            sending = pool.submit(submit, c, url, {**body, "question": "总结这份材料。"})
            assert waiting.wait(5)
        finally:
            release.set()
        assert preview.result(10).status_code == 200
        result = sending.result(10)
        assert result.status_code == 200
        assert len(counter) == 1
        assert read_count(ws) == before + 1
        assert c.get(url + "/" + result.json()["reading"]["id"]).json() == result.json()


def test_preview_failure_releases_the_slot_and_never_commits(workspace, monkeypatch):
    from citeweave.briefing import sources

    ws, _, url, first, _ = workspace
    before = read_count(ws)
    with client(ws) as c:
        calls: list[tuple[bool, bool, bool]] = []

        def fail(*args, with_markers=False, with_notation=False, with_tables=False, with_discussion=False):
            assert not with_discussion
            calls.append((with_markers, with_notation, with_tables))
            raise ValueError("must never echo the body")

        with monkeypatch.context() as scope:
            scope.setattr(sources, "_assemble", fail)
            failed = c.post(url + "/coverage", json={"version_ids": [first]})
            assert calls == [(False, False, False)]
            assert failed.status_code == 409 and "echo" not in failed.text
        assert c.post(url + "/coverage", json={"version_ids": [first]}).status_code == 200
        assert read_count(ws) == before


@pytest.mark.parametrize(
    ("profile", "name"), [("xlsx-structure-v1", "rooms.xlsx"), ("docx-structure-v2", "rooms.docx")]
)
def test_real_table_quotes_return_and_clear(workspace, profile, name):
    ws, kb, url, other, _ = workspace
    data = [["房间", "固定席位", "预约时长（小时）"], ["展厅", "0", "3"], ["东展厅", "32", "2"]]
    if name.endswith(".xlsx"):
        x = xlsx_parts()
        x["xl/workbook.xml"] = x["xl/workbook.xml"].replace('state="hidden"', 'state="visible"')
        x["[Content_Types].xml"] = x["[Content_Types].xml"].replace(
            'Override PartName="/xl/workbook.xml"', 'Default Extension="xml"'
        )
        rows = "".join(
            f'<row r="{i}">'
            + "".join(f'<c r="{col}{i}" t="str"><v>{s}</v></c>' for col, s in zip("ABC", row, strict=True))
            + "</row>"
            for i, row in enumerate(data, 1)
        )
        file = "xl/worksheets/sheet1.xml"
        x[file] = (
            x[file].split("<sheetData>")[0]
            + "<sheetData>"
            + rows
            + '<row r="4" hidden="1"><c r="A4" t="str"><v>HIDDEN-CONTROL</v></c></row></sheetData></worksheet>'
        )
    else:
        rows = "".join(
            "<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{s}</w:t></w:r></w:p></w:tc>" for s in row) + "</w:tr>"
            for row in data
        )
        x = docx_parts("<w:tbl>" + rows + "</w:tbl>")
    entry = catalog.upload(ws, kb, archive(x), name, "original", "table-" + name, None, profile)
    run_ingestion(str(entry.job.id))
    vid = str(entry.version.id)
    before = read_count(ws)
    with client(ws) as c, client(uuid4()) as stranger:
        preview = c.post(url + "/coverage", json={"version_ids": [vid]})
        assert preview.status_code == 200 and preview.json()[0]["readable_tables"] == 1
        parent = {}

        def send(q, v=vid):
            body = {"version_ids": [v], "question": q, **parent}
            key = str(uuid4())
            posted = submit(c, url, body, key)
            assert posted.status_code == 200
            payload = posted.json()
            reading = payload["reading"]
            item = url + "/" + reading["id"]
            assert submit(c, url, body, key).json() == payload
            assert c.get(item).json() == payload
            assert stranger.get(item).status_code in (403, 404)
            parent.update(thread_id=reading["thread_id"], expected_head=reading["id"])
            return payload

        first = send("展厅的固定席位有多少？")
        assert [v["text"] for v in first["excerpts"]] == ["房间", "固定席位", "展厅", "0"]
        ref = first["reading"]["references"][-1]
        ref_url = url + "/" + first["reading"]["id"] + "/references/" + ref["label"]
        blocks = c.get(ref_url).json()["blocks"]
        assert not any("HIDDEN-CONTROL" in b["text"] for b in blocks)
        assert [b["text"] for b in blocks if b["selected"]] == ["0"]
        assert stranger.get(ref_url).status_code in (403, 404)
        look = url + "/" + first["reading"]["id"] + "/find"
        bad = c.post(look, json={"query": "HIDDEN-CONTROL"}).json()
        assert not bad["hits"]
        same = c.post(look, json={"query": "0"}).json()
        assert same["matched"] == same["excerpted"] == 1
        assert same["hits"][0]["label"] == ref["label"]
        assert not c.post(look, json={"query": "0", "not_excerpted": True}).json()["hits"]
        (loc,) = c.post(look, json={"query": "32", "not_excerpted": True}).json()["hits"]
        assert loc["label"] is None and loc["source"]["cell"]
        data = c.post(look + "/open", json={"location": loc["location"], "query": "32"}).json()
        assert [b["text"] for b in data["blocks"] if b["selected"]] == ["32"]
        assert [b["text"] for b in data["blocks"] if b["heading"]] == ["房间", "固定席位", "预约时长（小时）"]
        assert not any("HIDDEN-CONTROL" in b["text"] for b in data["blocks"])
        assert [p["text"] for p in send("不是展厅，改看东展厅的预约时长。")["excerpts"]][-2:] == [
            "东展厅",
            "2",
        ]
        send("总结这份资料", other)
        back = send("回到刚才那张表，它的固定席位有多少？")
        assert back["reading"]["focus"]["origin"] == "returned" and back["excerpts"][-1]["text"] == "32"
        drop = send("取消筛选，查看整张表")
        assert not drop["reading"]["documents"][0]["grid"]["selected"]
        send("现在还是阅读之前的会议资料。", other)
        assert not send("回到刚才那张表，它的固定席位有多少？")["excerpts"]
        assert read_count(ws) == before + 7


def test_explicit_source_then_continuation_correction_and_clear(workspace, monkeypatch):
    ws, _, url, first, second = workspace
    seen = []
    actual = api.project

    def record(db, b, cache=None, *, with_markers=False):
        seen.append(str(b.source.version_id))
        return actual(db, b, cache, with_markers=with_markers)

    monkeypatch.setattr(api, "project", record)
    with client(ws) as c:
        previous = None

        def send(q, expected, mode, ids=None):
            nonlocal previous
            req = dict(version_ids=ids or [first, second], question=q)
            if previous:
                req.update(thread_id=previous["thread_id"], expected_head=previous["id"])
            key = str(uuid4())
            seen.clear()
            response = submit(c, url, req, key)
            assert response.status_code == 200
            data = response.json()
            row = data["reading"]
            assert seen == expected
            assert row["request"]["version_ids"] == req["version_ids"] and row["request"]["question"] == q
            assert [v["source"]["version_id"] for v in row["documents"]] == expected
            assert all(v["version_id"] in expected for v in row["references"])
            assert (row.get("choice") or {}).get("state") == mode
            assert c.get(url + "/" + row["id"]).json() == data
            assert submit(c, url, req, key).json() == data
            assert seen == expected
            previous = row
            return data

        named = send("只看 B，概括要点", [second], "named")
        carried = send("那哪些已经确定？", [second], "continued")
        assert carried["reading"]["choice"]["turn_id"] == named["reading"]["id"]
        send("改看 A，概括一下。", [first], "named")
        send("两份都看，有什么区别？", [first, second], "all")
        send("它们说了什么？", [first, second], None)
        uncertain = send("只看 C，概括要点。", [], "unclear")
        assert not uncertain["excerpts"] and uncertain["reading"]["focus"]["purpose"] == "clarify"
        send("那还有呢？", [], "unclear")
        send("只看 B，概括一下。", [second], "named")
        send("概括要点", [second, first], None, [second, first])
        send("只看 B，概括要点", [first], "named", [second, first])
        send("概括要点", [second], None, [second])


def test_an_excluded_original_is_separately_bound_and_not_in_the_answer(workspace, monkeypatch):
    ws, kb, url, _, other = workspace
    sentence = "租用录音笔每天需支付租金 10 元。"
    body = archive(docx_parts(f"<w:p><w:r><w:t>{sentence}</w:t></w:r></w:p>"))
    doc = catalog.upload(ws, kb, body, "rental.docx", "original", "rental-only", None, "docx-structure-v2")
    run_ingestion(str(doc.job.id))
    with client(ws) as c:
        request = dict(version_ids=[str(doc.version.id), other], question="只看 A，租用录音笔要交多少押金？")
        response = submit(c, url, request)
        assert response.status_code == 200
        data = response.json()
        r = data["reading"]
        assert not r["references"] and not r["claims"] and not data["excerpts"]
        assert "10 元" not in response.text and "押金" in r["guidance"]
        (unused,) = r["excluded"]
        assert unused["label"] == "X1" and unused["version_id"] == str(doc.version.id)
        path = url + "/" + r["id"]
        assert c.get(path).json() == data
        assert c.get(path + "/references/E1").status_code == 404
        raw = c.get(path + "/references/X1").json()
        assert [v["text"] for v in raw["blocks"] if v["selected"]] == [sentence]
        assert raw["reference"] == unused
        monkeypatch.setattr(api, "matching_ranges", lambda *_: (True,))
        assert c.get(path + "/references/X1").status_code == 409
        with client(uuid4()) as alien:
            assert alien.get(path + "/references/X1").status_code == 404
        unused["version_id"] = other
        with pytest.raises(ValueError, match="reading_excluded_scope"):
            ReadResult.model_validate(data)


def test_record_numbers_switch_documents_and_reissue_only_the_users_question(workspace, monkeypatch):
    from pydantic import ValidationError

    ws, kb, url, *_ = workspace
    ids = []
    for number, hour in ((11, 15), (10, 13)):
        body = archive(
            docx_parts(
                "".join(
                    f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>"
                    for line in (
                        f"南岸展览第{number}次会议纪要",
                        f"主展厅周三从上午 9 时至 {hour} 时开放。",
                        "其他事项留待下一次会议决定。",
                    )
                )
            )
        )
        entry = catalog.upload(
            ws, kb, body, "说明.docx", "original", "south" + str(number), None, "docx-structure-v2"
        )
        run_ingestion(str(entry.job.id))
        ids.append(str(entry.version.id))
    seen = []
    actual = api.project

    def record(db, b, cache=None, *, with_markers=False):
        seen.append(str(b.source.version_id))
        return actual(db, b, cache, with_markers=with_markers)

    monkeypatch.setattr(api, "project", record)
    with client(ws) as c:
        parent = None

        def turn(question, index=None, reverse=False):
            nonlocal parent
            seen.clear()
            req = dict(question=question, version_ids=ids[::-1] if reverse else ids)
            if parent:
                req.update(thread_id=parent["thread_id"], expected_head=parent["id"])
            key = str(uuid4())
            res = submit(c, url, req, key)
            assert res.status_code == 200
            data = res.json()
            b = data["reading"]
            expected = [ids[index]] if index is not None else []
            assert seen == expected
            assert all(r["version_id"] in expected for r in b["references"])
            assert b["request"]["question"] == question
            assert c.get(url + "/" + b["id"]).json() == data == submit(c, url, req, key).json()
            parent = b
            return data

        before = turn("只看第十次会议，周三几点关门？", 1)
        assert any("13 时" in x["text"] for x in before["excerpts"])
        after = turn("说错了，改看第十一次。", 0)
        b = after["reading"]
        assert b["choice"]["repeated"] and b["choice"]["task"] == "周三几点关门"
        assert any("15 时" in x["text"] for x in after["excerpts"])
        assert not any("13 时" in x["text"] for x in after["excerpts"])
        title = b["documents"][0]["source"]["identity"]
        assert next(x["text"] for x in after["excerpts"] if x["label"] == title) == "南岸展览第11次会议纪要"
        for mode in ("number", "ordinal", "title"):
            bad = json.loads(json.dumps(after))
            record = bad["reading"]
            if mode == "number":
                record["choice"]["record_number"] = 10
            elif mode == "ordinal":
                next(r for r in record["references"] if r["label"] == title)["ordinal"] = 2
            else:
                record["documents"][0]["source"]["label"] = "南岸展览第10次会议纪要"
            with pytest.raises(ValidationError):
                ReadResult.model_validate(bad)
        carried = turn("那主展厅呢？", 0)["reading"]["choice"]
        assert carried["state"] == "continued" and not carried.get("task") and not carried.get("repeated")
        for q in ("第三次会议说了什么？", "那周三呢？"):
            unsure = turn(q)
            assert not unsure["excerpts"] and unsure["reading"]["choice"]["state"] == "unclear"
        recovered = turn("只看 B，周三几点关门？", 1)["reading"]
        assert recovered["choice"]["state"] == "named" and not recovered["choice"].get("repeated")
        changed = turn("改看 B", 0, True)
        assert not changed["reading"]["choice"].get("repeated")


def test_reader_only_mode_blocks_admission_and_keeps_existing_snapshot(workspace, monkeypatch):
    ws, kb, url, first, _ = workspace
    monkeypatch.setattr(settings(), "reader_only", True)
    with client(ws) as c:
        request = dict(question="哪些已经明确？", version_ids=[first])
        reading = submit(c, url, request, "persist-reader").json()
        conversation = submit(c, "/v1/conversations", {}, "reader-conversation").json()
        base = "/v1/conversations/" + conversation["id"]
        assert not conversation["active_run_id"] and not conversation["head_id"]
        turn = dict(
            question="What changed?", scope=dict(kb_id=str(kb), version_ids=[first]), expected_head=None
        )
        failed = submit(c, base + "/turns", turn, "blocked-reader")
        assert failed.status_code == 503
        assert failed.json()["error"]["code"] == "conversation_runtime_unavailable"
        assert failed.json()["error"]["retryable"] is False
        assert c.get(base).json() == conversation
        from uuid import UUID

        from citeweave.conversation_models import (
            ConversationAcceptanceRow,
            ConversationRow,
            ConversationRunRow,
            ConversationTurnRow,
        )

        # The public API exposes previously committed runs by ID. Verify
        # directly that a rejected admission allocated no run or key.
        with transaction() as db:
            cid = UUID(conversation["id"])
            saved = db.get(ConversationRow, cid)
            assert saved.workspace_id == ws and saved.head_id is None and saved.fence == 0
            for model in (ConversationTurnRow, ConversationRunRow, ConversationAcceptanceRow):
                assert not db.scalar(select(model.id).where(model.conversation_id == cid))
        assert c.get(url + "/" + reading["reading"]["id"]).json() == reading


def test_distinct_service_deadlines_reopen_scope_and_reject_substitution(workspace, monkeypatch):
    from copy import deepcopy

    from pydantic import ValidationError

    from citeweave.briefing.examples import _doc

    ws, kb, url, *_ = workspace
    ids = []
    for i, stop in enumerate((10, 25)):
        raw = _doc(
            f"展馆须知第{i + 1}次会议纪要",
            "本周议题为参观安排。",
            [
                (
                    "开放时间",
                    [
                        "展览中心每周五 10:30 至 17:50 开放。",
                        "闭馆前 40 分钟停止售票。",
                        f"闭馆前 {stop} 分钟停止入馆。",
                    ],
                ),
                ("服务设施", ["雨伞寄存处位于东侧走廊。"]),
            ],
        )
        entry = catalog.upload(
            ws, kb, raw, f"午间说明{i}.docx", "original", str(uuid4()), None, "docx-structure-v2"
        )
        run_ingestion(str(entry.job.id))
        ids.append(str(entry.version.id))
    with client(ws) as c:

        def turn(q, head=None, versions=None):
            req = dict(version_ids=versions or ids, question=q)
            if head:
                req.update(thread_id=head["thread_id"], expected_head=head["id"])
            key = str(uuid4())
            res = submit(c, url, req, key)
            assert res.status_code == 200
            data = res.json()
            assert c.get(url + "/" + data["reading"]["id"]).json() == data == submit(c, url, req, key).json()
            return data

        before = turn("只看第一次会议，周五几点停止入场？")["reading"]
        assert before["schedule"]["lines"][0]["event"] == 1060
        new = turn("改看第二次。", before)["reading"]
        assert new["choice"]["repeated"] and new["schedule"]["lines"][0]["event"] == 1045
        assert {r["version_id"] for r in new["references"]} == {ids[1]}
        scenario = turn("那 17:20 还能买票吗？", new)
        active = scenario["reading"]
        line = active["schedule"]["lines"][0]
        assert line["event"] == 1030 and "晚 10 分钟" in line["result"]
        assert active["schedule"]["query"]["inherited_from"] == new["id"]
        assert "售票" in next(e["text"] for e in scenario["excerpts"] if e["label"] == line["rule"])
        for field, value in (("event", 1045), ("rule", line["source"]), ("result", "可以办理。")):
            bad = deepcopy(scenario)
            bad["reading"]["schedule"]["lines"][0][field] = value
            with pytest.raises(ValidationError):
                ReadResult.model_validate(bad)
        bad = deepcopy(scenario)
        bad["reading"]["request"]["question"] = "那 17:40 还能买票吗？"
        with pytest.raises(ValidationError):
            ReadResult.model_validate(bad)
        switched = turn("那 17:10 呢？", active, [ids[0]])["reading"]
        assert not switched.get("schedule")
        monkeypatch.setattr(settings(), "reading_schedules_enabled", False)
        assert c.get(url + "/" + active["id"]).json() == scenario
        assert not turn("周五几点停止售票？")["reading"].get("schedule")
        with client(uuid4()) as other:
            assert other.get(url + "/" + active["id"]).status_code == 404


def test_find_is_scoped_to_the_accepted_answer_and_cannot_become_a_citation(workspace):
    ws, _, url, first, second = workspace
    req = dict(question="只看 A，概括要点", version_ids=[first, second])
    key = str(uuid4())
    with client(ws) as c, client(uuid4()) as other:
        payload = submit(c, url, req, key).json()
        val = payload["reading"]
        assert [d["source"]["version_id"] for d in val["documents"]] == [first]
        assert val["choice"]["version_id"] == first
        turn = url + "/" + val["id"]
        path = turn + "/find"
        n = read_count(ws)
        query = dict(query="VALIDFOR7", ignore_spaces=True)
        result = c.post(path, json=query)
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        page = result.json()
        assert page["matched"] == page["total"] == 1
        (hit,) = page["hits"]
        assert hit["match"] == "valid for 7"
        p = hit["location"]
        assert p["version_id"] == first and p["end"] - p["start"] == len(hit["match"])
        assert hit["source"]["label"].startswith("F1-")
        assert c.get(turn + "/references/" + hit["source"]["label"]).status_code == 404
        detail = {**query, "location": p}
        op = path + "/open"
        resp = c.post(op, json=detail)
        assert resp.status_code == 200 and resp.headers["cache-control"] == "no-store"
        (raw,) = (x["text"] for x in resp.json()["blocks"] if x["selected"])
        assert raw == "Standard passes are valid for 7 days." and raw[p["start"] : p["end"]] == hit["match"]
        assert resp.json()["reference"] == hit["source"]
        assert c.post(path, json=dict(query="8 days")).json()["matched"] == 0
        assert c.post(path, json={**query, "match_case": True}).json()["total"] == 0
        assert c.post(path, json={**query, "not_excerpted": True}).json()["total"] == 1 - int(
            hit["excerpted"]
        )
        assert c.post(op, json={**detail, "query": "unknown"}).status_code == 404
        assert c.post(op, json={**detail, "center": 99_999}).status_code == 422
        for update, code in (
            (dict(version_id=second), 404),
            (dict(start=p["start"] + 1), 409),
            (dict(end=p["end"] + 1), 409),
            (dict(ordinal=99_999), 404),
            (dict(text_sha256="a" * 64), 409),
        ):
            tampered = {**detail, "location": {**p, **update}}
            assert c.post(op, json=tampered).status_code == code
        assert c.post(path, json={**query, "version_id": second}).status_code == 404
        assert c.post(path, json={**query, "question": "do not persist"}).status_code == 422
        for endpoint, body in ((path, query), (op, detail)):
            refused = other.post(endpoint, json=body)
            assert refused.status_code in (403, 404) and "valid" not in refused.text
        assert c.get(turn).json() == submit(c, url, req, key).json() == payload
        assert read_count(ws) == n


def test_find_revisits_both_authorized_versions_but_never_an_unresolved_scope(workspace):
    ws, _, url, first, second = workspace
    with client(ws) as c:

        def ask(q):
            payload = submit(c, url, dict(question=q, version_ids=[first, second])).json()
            return url + "/" + payload["reading"]["id"] + "/find"

        url_both = ask("比较两份，找出差别。")
        url_none = ask("只看 C，概括要点。")
        q = dict(query="days")
        n = read_count(ws)
        assert c.post(url_none, json=q).status_code == 404
        page = c.post(url_both, json=q).json()
        assert [x["location"]["version_id"] for x in page["hits"]] == [first, second]
        one = c.post(url_both, json={**q, "version_id": second}).json()
        assert one["hits"] == page["hits"][1:]
        assert c.post(url_both, json={**q, "offset": 1}).json()["hits"] == one["hits"]
        assert c.post(url_both, json={**q, "offset": 12}).json()["hits"] == []
        assert read_count(ws) == n


def test_bindings_recheck_actual_published_rows_without_refreshing_orm_objects(workspace):
    from uuid import UUID

    from sqlalchemy import event, update
    from sqlalchemy.exc import DBAPIError

    from citeweave.domain import IndexRow, StructureArtifactRow

    ws, kb, _, first, second = workspace
    ids = UUID(second), UUID(first)
    with transaction() as db:
        connection = db.connection()
        queries = []

        def count(_conn, _cursor, statement, *_):
            queries.append(statement)

        event.listen(connection, "before_cursor_execute", count)
        try:
            valid = api.bindings(db, ws, kb, ids)
        finally:
            event.remove(connection, "before_cursor_execute", count)
        assert tuple(b.source.version_id for b in valid) == ids
        assert len(queries) == 1 and "bm25" not in queries[0].lower()

        def denied(code, owner=ws, versions=ids):
            with pytest.raises(HTTPException) as problem:
                api.bindings(db, owner, kb, versions)
            assert problem.value.status_code == code

        denied(404, uuid4())
        denied(404, versions=(ids[0], uuid4()))
        v = db.get(VersionRow, ids[0])
        i = db.get(IndexRow, v.index_collection)
        a = db.get(StructureArtifactRow, i.artifact_id)
        assert v.status == "READY" and i.state == a.state == "PUBLISHED"
        # SQL outside ORM synchronization models stale in-memory entities.
        # No modified test row may escape its savepoint.
        for cls, where, changes in [
            (VersionRow, VersionRow.id == v.id, dict(status="PENDING")),
            (VersionRow, VersionRow.id == v.id, dict(index_collection=None)),
            (IndexRow, IndexRow.name == i.name, dict(state="BUILDING")),
        ]:
            nested = db.begin_nested()
            try:
                db.execute(
                    update(cls).where(where).values(**changes).execution_options(synchronize_session=False)
                )
                assert v.status == "READY" and i.state == a.state == "PUBLISHED" and i.workspace_id == ws
                denied(409)
            finally:
                nested.rollback()
            assert valid == api.bindings(db, ws, kb, ids)

        # Immutable bindings are rejected before any read can observe them.
        for statement, reason in (
            (
                update(IndexRow).where(IndexRow.name == i.name).values(workspace_id=uuid4()),
                "published_index_binding_immutable",
            ),
            (
                update(StructureArtifactRow)
                .where(StructureArtifactRow.id == a.id)
                .values(profile_hash="a" * 64),
                "published_structure_immutable",
            ),
        ):
            with pytest.raises(DBAPIError, match=reason), db.begin_nested():
                db.execute(statement.execution_options(synchronize_session=False))
            assert valid == api.bindings(db, ws, kb, ids)


@pytest.fixture
def agenda_workspace(workspace):
    # Keep each independent set of uploaded minutes inside the actual document cap.
    ws = uuid4()
    kb, _ = catalog.create_kb(ws, schemas.KnowledgeBaseCreate(name="Meeting notes"), "reading-sample")
    return ws, kb.id, f"/v1/knowledge-bases/{kb.id}/readings"


def test_meeting_assignment_is_scoped_to_one_record_and_the_original_clause(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace
    ids = []
    for n, work in (
        (7, "运营部将在 9 月 3 日前提交验收报告。"),
        (8, "运营部将整理发票。是否报销交通费，留到 10 月 6 日讨论。"),
    ):
        lines = [
            f"溪谷展览第{n}次会议纪要",
            "筹备组与运营部共同参会。",
            work,
            "资料组将在本周五发布活动照片。",
        ]
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        new = catalog.upload(
            ws, kb, raw, "活动记录.docx", "original", "exhibition" + str(n), None, "docx-structure-v2"
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    with client(ws) as c:
        parent = None
        saved = []

        def send(q, scope):
            nonlocal parent
            req = dict(question=q, version_ids=ids)
            if parent:
                req.update(thread_id=parent["thread_id"], expected_head=parent["id"])
            key = str(uuid4())
            response = submit(c, url, req, key)
            assert response.status_code == 200
            data = response.json()
            assert submit(c, url, req, key).json() == data
            b = data["reading"]
            assert [d["source"]["version_id"] for d in b["documents"]] == [ids[i] for i in scope]
            assert {r["version_id"] for r in b["references"]} <= {ids[i] for i in scope}
            saved.append(data)
            parent = b
            return data

        one = send("只看第七次会议，运营部负责什么？", [0])
        actor = one["reading"]["claims"][0]["assignments"][0]
        assert actor["relation"] == "by"
        nxt = send("更正一下，看第八次。", [1])["reading"]
        assert nxt["choice"]["repeated"] and nxt["focus"]["topic"] == "运营部"
        assert nxt["claims"][0]["assignments"][0]["timing"] is None
        date = send("什么时候完成？", [1])["reading"]
        assert date["focus"]["turn_id"] == nxt["id"] and "没有标出" in date["guidance"]
        pair = send("两份都看，运营部后续工作有什么不同？", [0, 1])["reading"]
        assert [x["assignments"][0]["relation"] for x in pair["claims"]] == ["by", None]
        for field in ("actor", "timing", "relation", "label"):
            changed = json.loads(json.dumps(one))
            mark = changed["reading"]["claims"][0]["assignments"][0]
            if field == "relation":
                mark[field] = "planned"
            elif field == "label":
                mark["actor"]["label"] = "E1"
            else:
                mark[field]["end"] += 1
            with pytest.raises(ValueError, match="meeting"):
                ReadResult.model_validate(changed)
        monkeypatch.setattr(settings(), "reading_meetings_enabled", False)
        for item in saved:
            assert c.get(url + "/" + item["reading"]["id"]).json() == item
        normal = submit(c, url, dict(question="谁来跟进？", version_ids=ids)).json()["reading"]
        assert not normal.get("meeting_revision")
    with client(uuid4()) as outsider:
        for item in saved:
            assert outsider.get(url + "/" + item["reading"]["id"]).status_code == 404


def test_agenda_ordinal_is_a_heading_not_a_presenter_and_correction_rechecks_the_documents(
    agenda_workspace, monkeypatch
):
    ws, kb, url = agenda_workspace
    ids = []
    for n, two in ((1, ["备选线路讨论"]), (2, ["同意暂用短途车。", "长途车仍需评估。"])):
        lines = [
            f"会议日期：2026-08-0{n}",
            "参会人员：旅行社",
            "会议议题",
            "1、交通方案 -- 讲解组",
            *two,
            "2、纪念品 -- 票务组",
        ]
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        new = catalog.upload(ws, kb, raw, "日程.docx", "original", f"agenda-{n}", None, "docx-structure-v2")
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    with client(ws) as c:
        history = []

        def send(question, idx):
            req = dict(version_ids=ids, question=question)
            if history:
                req.update(thread_id=history[0]["reading"]["id"], expected_head=history[-1]["reading"]["id"])
            key = str(uuid4())
            res = submit(c, url, req, key)
            assert res.status_code == 200
            data = res.json()
            assert submit(c, url, req, key).json() == data
            history.append(data)
            b = data["reading"]
            assert b["focus"]["target"] == "agenda" and b["meeting_revision"] == "agenda-v1"
            assert set(v["version_id"] for v in b["references"]) == {ids[idx]}
            assert all(not a["assignments"] for a in b["claims"])
            return b

        absent = send("只看 A，提到了哪些短途车？", 0)
        assert not absent["claims"] and "无法据此" in absent["guidance"]
        update = send("更正一下，看 B。", 1)
        assert update["choice"]["repeated"] and update["choice"]["task"] == "提到了哪些短途车"
        assert [c["text"] for c in update["claims"]] == ["会议结论"]
        assert history[-1]["excerpts"][-1]["text"] == "同意暂用短途车。"
        pending = send("第一个议题还有哪些没定？", 1)
        assert [c["text"] for c in pending["claims"]] == ["尚待明确"]
        assert [e["text"] for e in history[-1]["excerpts"]] == [
            "会议日期：2026-08-02",
            "1、交通方案 -- 讲解组",
            "长途车仍需评估。",
        ]
        for change in ("name", "revision", "missing_header"):
            bad = json.loads(json.dumps(history[-1]))
            b = bad["reading"]
            if change == "name":
                b["claims"][0]["text"] = "会议结论"
            elif change == "revision":
                b["meeting_revision"] = "assigned-work-v1"
            else:
                b["claims"][0]["labels"].pop(1)
            with pytest.raises(ValueError):
                ReadResult.model_validate(bad)
        masked = send("第2个议题有哪些记录？", 1)
        assert masked["claims"][0]["text"] == "仅列议题"
        monkeypatch.setattr(settings(), "reading_meetings_enabled", False)
        for data in history:
            assert c.get(url + "/" + data["reading"]["id"]).json() == data
    with client(uuid4()) as outsider:
        assert outsider.get(url + "/" + masked["id"]).status_code == 404


@pytest.mark.parametrize(
    "kind,mime,filename,fmt",
    [
        ("text-lines-v1", "text/plain", "手册.txt", "TEXT"),
        ("markdown-lines-v1", "text/markdown", "编辑记录.md", "MARKDOWN"),
    ],
)
def test_literal_lines_rebind_the_uploaded_bytes_and_survive_a_rebuild(
    agenda_workspace, monkeypatch, kind, mime, filename, fmt
):
    from uuid import UUID

    from citeweave import text_lines
    from citeweave.conversation_contract import CoreConflict
    from citeweave.lifecycle import rebuild
    from citeweave.source_policy import require_external_model_versions

    ws, kb, url = agenda_workspace
    addr = f"/v1/knowledge-bases/{kb}/documents"
    opts = dict(ingestion_profile=kind, license="local-review-only", filename=filename)
    raw = "\ufeff会议日期：2026-08-10\r\n参会人员：资料组\r\n\r\n会议议题\n1、英文索引 -- 编目部\n同意保留 Hermes 标记。 \r\n2、城区地图 -- 服务组\r\n".encode()
    with client(ws) as c:

        def post(key, data=raw, typ=mime):
            return c.post(
                addr, params=opts, headers={"idempotency-key": key, "Content-Type": typ}, content=data
            )

        for invalid in (b"\xffmissing", b"\x00binary", b"", b"  \n "):
            assert post(str(uuid4()), invalid).status_code == 422
        assert post(str(uuid4()), typ="application/pdf").status_code == 415
        key = str(uuid4())
        first = post(key)
        assert first.status_code == 202
        body = first.json()
        version = body["version"]["id"]
        assert post(key).json()["version"]["id"] == version
        assert post(key, raw + b"x").status_code == 409
        assert body["version"]["source_format"] == fmt
        assert not body["version"]["physical_pages_applicable"]
        path = f"/v1/document-versions/{version}"
        original = c.get(path + "/content")
        assert original.content == raw and original.headers["content-type"].startswith(mime)
        assert original.headers["content-disposition"].startswith("attachment")
        assert original.headers["x-content-type-options"] == "nosniff"
        question = {"version_ids": [version], "question": "Hermes 还要用吗？"}
        assert submit(c, url, question).status_code == 409
        run_ingestion(body["job"]["id"])
        result = submit(c, url, question)
        assert result.status_code == 200
        data = result.json()
        b = data["reading"]
        assert b["focus"]["target"] == "agenda"
        assert data["excerpts"][-1]["text"] == "同意保留 Hermes 标记。 "
        ref = b["references"][-1]
        assert ref["location"] == "第 6 行"
        evidence = path + "/native-evidence/" + ref["evidence_ids"][0]
        native = c.get(evidence).json()
        assert native["quote"] == data["excerpts"][-1]["text"]
        loc = native["native_locator"]["details"]
        assert loc["line_number"] == 6
        assert raw[loc["line_byte_start"] : loc["line_byte_end"]].decode() == native["quote"]
        with transaction() as db:
            row = db.get(VersionRow, UUID(version))
            collection = row.index_collection
            assert row.status == "READY" and row.page_count == 0
            with pytest.raises(CoreConflict, match="source_external_model_not_authorized"):
                require_external_model_versions(db, ws, [version])
        op = rebuild(ws, UUID(version), "lines-rebuild-" + fmt)

        def reject_reparse(*args, **kwargs):
            raise AssertionError("unexpected reparse")

        monkeypatch.setattr(text_lines, "parse_text", reject_reparse)
        run_ingestion(op.detail["job_id"])
        with transaction() as db:
            row = db.get(VersionRow, UUID(version))
            assert row.status == "READY" and row.index_collection != collection
        assert c.get(url + "/" + b["id"]).json() == data
        assert c.get(evidence).json() == native
    with client(uuid4()) as other:
        for endpoint in (evidence, path + "/content", url + "/" + b["id"]):
            assert other.get(endpoint).status_code == 404


def test_receipt_observes_only_the_exact_committed_request(workspace, monkeypatch):
    ws, kb, url, first, second = workspace
    check = url + "/receipt"
    issued = {"question": "What changed?", "version_ids": [first, second]}
    key = "checked-delivery"
    before = read_count(ws)
    with client(ws) as c:
        missing = submit(c, check, issued, key)
        assert missing.status_code == 200 and missing.json() == {"result": None}
        assert missing.headers.get("cache-control") == "no-store"
        assert c.post(check, json=issued).status_code == 422
        assert read_count(ws) == before
        data = submit(c, url, issued, key).json()
        extra = submit(
            c,
            url,
            {**issued, "thread_id": data["reading"]["thread_id"], "expected_head": data["reading"]["id"]},
        )
        assert extra.status_code == 200

        def no_write(*args, **kwargs):
            raise AssertionError("a missing or acknowledged receipt must not call create()")

        monkeypatch.setattr(api, "create", no_write)
        for _ in range(2):
            confirmed = submit(c, check, issued, key)
            assert confirmed.status_code == 200 and confirmed.json() == {"result": data}
        assert submit(c, check, issued, "other-uncommitted").json() == {"result": None}
        for mismatch in [
            {"question": "Other"},
            {"version_ids": [second, first]},
            {"thread_id": data["reading"]["thread_id"], "expected_head": data["reading"]["id"]},
        ]:
            assert submit(c, check, {**issued, **mismatch}, key).status_code == 409
        foreign_kb, _ = catalog.create_kb(
            ws, schemas.KnowledgeBaseCreate(name="Other receipt collection"), "receipt-only"
        )
        assert (
            submit(c, f"/v1/knowledge-bases/{foreign_kb.id}/readings/receipt", issued, key).status_code == 409
        )
        with client(uuid4()) as foreign:
            assert submit(foreign, check, issued, key).status_code in (403, 404)

        def reject(*args, **kw):
            raise HTTPException(409, "reading_identity_invalid")

        monkeypatch.setattr(api, "_hydrate", reject)
        assert submit(c, check, issued, key).status_code == 409
        assert read_count(ws) == before + 2


def test_receipt_does_not_imply_a_delayed_commit_failed(workspace, monkeypatch):
    from threading import Event

    ws, _, url, first, _ = workspace
    pending = {"question": "Which deadlines remain open?", "version_ids": [first]}
    key = "inflight-receipt"
    ready, release = Event(), Event()
    old = api.annotated

    def pause(*args, **kwargs):
        result = old(*args, **kwargs)
        ready.set()
        assert release.wait(10)
        return result

    before = read_count(ws)
    with client(ws) as c, ThreadPoolExecutor(1) as pool:
        with monkeypatch.context() as patch:
            patch.setattr(api, "annotated", pause)
            future = pool.submit(submit, c, url, pending, key)
            try:
                assert ready.wait(10)
                assert submit(c, url + "/receipt", pending, key).json() == {"result": None}
                assert read_count(ws) == before
            finally:
                release.set()
            committed = future.result(timeout=15)
            assert committed.status_code == 200
        assert submit(c, url + "/receipt", pending, key).json()["result"] == committed.json()
        assert submit(c, url, pending, key).json() == committed.json()
    assert read_count(ws) == before + 1


def test_shared_proposals_come_from_this_authorized_head_and_never_publish(agenda_workspace, monkeypatch):
    from citeweave.briefing import header_sources

    ws, kb, url = agenda_workspace
    ids = []
    for n, issuer in enumerate(("北部研究社", "林园小组", "教育基金会")):
        lines = [
            "标题：节能改造提案",
            "提交方：" + issuer,
            "建议：从试用预算中划拨灯具费用。" if n != 1 else "观察：改造预算还有余量。",
            "建议：夜间开放安排先试行两周。",
        ]
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        new = catalog.upload(
            ws, kb, raw, "lighting.docx", "original", "topic" + str(n), None, "docx-structure-v2"
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    ids.reverse()
    monkeypatch.setattr(settings(), "reading_proceedings_enabled", True)
    monkeypatch.setattr(settings(), "reading_proposals_enabled", True)
    with client(ws) as c, client(uuid4()) as other:
        headers = c.post(url + "/headings", json={"version_ids": ids}).json()
        checks = [{key: x[key] for key in ("version_id", "digest")} for x in headers]
        body = {"question": "这几方分别提了什么？", "version_ids": ids, "header_checks": checks}
        first = submit(c, url, body)
        assert first.status_code == 200
        origin = first.json()["reading"]
        link = f"{url}/{origin['id']}/topics"
        assert other.get(link).status_code in (403, 404)
        assert c.get(link.replace(str(kb), str(uuid4()))).status_code == 404
        assert read_count(ws) == 1
        with monkeypatch.context() as patch:
            patch.setattr(header_sources, "inspect_header", lambda doc: None)
            assert c.get(link).status_code == 409
        with monkeypatch.context() as patch:
            patch.setattr(settings(), "reading_proposals_enabled", False)
            assert c.get(link).status_code == 409
        response = c.get(link)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert c.get(link).json() == response.json() and read_count(ws) == 1
        result = response.json()
        assert result["version_ids"] == ids and result["turn_id"] == origin["id"]
        row = next(v for v in result["rows"] if v["terms"] == ["预算"])
        assert row["counts"] == [1, 0, 1]
        assert "试用预算" not in response.text
        following = submit(
            c,
            url,
            {
                **body,
                "question": row["question"],
                "thread_id": origin["thread_id"],
                "expected_head": origin["id"],
            },
        )
        assert following.status_code == 200
        reading = following.json()["reading"]
        assert [s["source"]["matched"] for s in reading["documents"]] == row["counts"]
        assert c.get(link).status_code == 409 and read_count(ws) == 2
        assert c.get(link.removesuffix("/topics")).json() == first.json()
        single = submit(c, url, dict(body, version_ids=ids[:1], header_checks=checks[:1])).json()["reading"]
        assert c.get(f"{url}/{single['id']}/topics").status_code == 409
        assert read_count(ws) == 3
        # This is a read-only view of a specific prior answer. Its history
        # survives a follow-up, unlike suggestions to send from a stale head.
        match_url = f"{url}/{reading['id']}/proposals/"
        listing = match_url + ids[0]
        assert c.get(link.removesuffix("topics") + "proposals/" + ids[0]).status_code == 404
        assert c.get(match_url + str(uuid4())).status_code == 404
        assert other.get(listing).status_code in (403, 404)
        assert c.get(match_url + ids[1]).json()["groups"] == []
        page = c.get(listing)
        assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
        data = page.json()
        assert data["turn_id"] == reading["id"] and data["total"] == 1
        line = data["groups"][0]["lines"][0]
        assert line["text"] == "建议：从试用预算中划拨灯具费用。"
        assert line["label"].startswith("E") and line["source"]["label"].startswith("F1-")
        original = listing + "/" + str(line["source"]["ordinal"])
        assert other.get(original).status_code in (403, 404)
        assert c.get(original).json()["reference"] == line["source"]
        assert c.get(listing + "/0").status_code == 404
        assert c.get(listing + "?offset=1").status_code == 404
        assert c.get(listing + "?offset=-1").status_code == 422
        assert c.get(f"{url}/{reading['id']}/references/" + line["source"]["label"]).status_code == 404
        with monkeypatch.context() as patch:
            patch.setattr(header_sources, "inspect_header", lambda doc: None)
            assert c.get(listing).status_code == 409
            assert c.get(original).status_code == 409
        later = submit(
            c,
            url,
            {
                **body,
                "question": "各方对 夜间 分别有什么建议？",
                "thread_id": reading["thread_id"],
                "expected_head": reading["id"],
            },
        )
        assert later.status_code == 200
        assert c.get(listing).json() == data and read_count(ws) == 4
        assert c.get(f"{url}/{reading['id']}").json() == following.json()


def test_checked_openings_are_local_to_selected_versions_and_reverified_at_commit(
    agenda_workspace, monkeypatch
):
    """No registration writes. A preview and a failed final check leave no turn."""
    from citeweave.briefing import header_sources

    ws, kb, url = agenda_workspace
    report = ["城南社区第9次会议报告草案", "会议决定：继续试行旧车间收货时段。", "待定：周末时段尚未确定。"]
    bid = ["标题：晨间收货安排提案", "提交方：西坪纸业", "提案：每天九点前收货。"]
    ids = []
    for n, lines in enumerate((report, bid)):
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        new = catalog.upload(
            ws, kb, raw, "work.docx", "original", "header" + str(n), None, "docx-structure-v2"
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))

    def metadata():
        with transaction() as db:
            return [
                (str(row.id), row.source_metadata)
                for row in db.scalars(
                    select(VersionRow).where(VersionRow.kb_id == kb).order_by(VersionRow.id)
                )
            ]

    prior = metadata()
    assert len(prior) == 2
    headings = url + "/headings"
    query = {"version_ids": ids[::-1]}
    monkeypatch.setattr(settings(), "reading_proceedings_enabled", True)
    monkeypatch.setattr(settings(), "reading_proposals_enabled", True)
    with client(ws) as c, client(uuid4()) as foreign:
        assert foreign.post(headings, json=query).status_code in (403, 404)
        resp = c.post(headings, json=query)
        assert resp.status_code == 200 and resp.headers["cache-control"] == "no-store"
        two, one = resp.json()
        assert [two["version_id"], one["version_id"]] == ids[::-1]
        assert one["title"] == report[0] and one["kind"] == "MEETING_RECORD"
        assert (two["title"], two["byline"], two["publisher"]) == (bid[0], bid[1], "西坪纸业")
        assert bid[2] not in resp.text and report[1] not in resp.text
        assert c.post(headings, json={"version_ids": [ids[0]]}).json() == [one]
        assert c.post(headings, json={"version_ids": [ids[0], str(uuid4())]}).status_code == 404
        assert read_count(ws) == 0 and metadata() == prior
        check = {"version_id": ids[1], "digest": two["digest"]}
        body = {"version_ids": [ids[1]], "question": "会上采纳了吗？", "header_checks": [check]}
        assert submit(foreign, url, body).status_code in (403, 404)
        for tamper, code in (
            ({"digest": one["digest"]}, 409),
            ({"kind": "MEETING_RECORD"}, 422),
            ({"version_id": ids[0]}, 422),
        ):
            assert submit(c, url, {**body, "header_checks": [{**check, **tamper}]}).status_code == code
        key = str(uuid4())
        with monkeypatch.context() as patch:
            original = header_sources.inspect_header
            observations = []

            def change(d):
                card = original(d)
                observations.append(card)
                return card if len(observations) == 1 else None

            patch.setattr(header_sources, "inspect_header", change)
            assert submit(c, url, body, key).status_code == 409
            assert len(observations) == 2 and observations[0] == observations[1]
        assert submit(c, url + "/receipt", body, key).json() == {"result": None}
        assert read_count(ws) == 0 and metadata() == prior
        posted = submit(c, url, body, key)
        assert posted.status_code == 200
        data = posted.json()
        read = data["reading"]
        assert read["focus"]["target"] == "adoption" and "无法确认" in read["guidance"]
        assert read["documents"][0]["source"]["publisher"] == "西坪纸业"
        assert read["request"]["header_checks"] == [check]
        assert read_count(ws) == 1 and metadata() == prior
        turn = url + "/" + read["id"]
        ref = turn + "/references/" + read["claims"][0]["labels"][0]
        assert foreign.get(ref).status_code in (403, 404)
        for endpoint in (url, url + "/receipt"):
            assert submit(c, endpoint, {**body, "header_checks": []}, key).status_code == 409
        monkeypatch.setattr(settings(), "reading_proposals_enabled", False)
        assert c.post(headings, json=query).status_code == 409
        assert submit(c, url, body).status_code == 409
        assert submit(c, url, body, key).json() == data
        assert submit(c, url + "/receipt", body, key).json() == {"result": data}
        assert read_count(ws) == 1
    with client(ws) as other:
        assert other.get(turn).json() == data
        assert other.get(ref).status_code == 200
        assert other.post(turn + "/find", json={"query": "收货"}).status_code == 200
        assert other.post(turn + "/find", json={"query": "收货", "version_id": ids[0]}).status_code == 404
        assert read_count(ws) == 1 and metadata() == prior


def test_saved_group_is_separate_from_answers_and_forgetting_fences_late_saves(agenda_workspace, monkeypatch):
    from uuid import UUID

    from citeweave.briefing import header_sources
    from citeweave.domain import ReadingGroupRow

    ws, kb, url = agenda_workspace
    ids = []
    for n, title in enumerate(("湖边社区第1次会议报告草案", "湖边社区第2次会议报告草案")):
        lines = (title, f"会议决定：巡检间隔为 {10 + n} 天。", "待定：试点范围待讨论。")
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        up = catalog.upload(ws, kb, raw, "minutes.docx", "original", f"meeting{n}", None, "docx-structure-v2")
        run_ingestion(str(up.job.id))
        ids.append(str(up.version.id))
    monkeypatch.setattr(settings(), "reading_proceedings_enabled", True)
    monkeypatch.setattr(settings(), "reading_proposals_enabled", True)
    with client(ws) as c, client(uuid4()) as foreign:
        cards = c.post(url + "/headings", json={"version_ids": ids}).json()
        assert len(cards) == 2 and [row["version_id"] for row in cards] == ids
        checks = [{k: row[k] for k in ("version_id", "digest")} for row in cards]
        body = {"question": "这次会议定了什么？", "version_ids": ids[1:], "header_checks": checks[1:]}
        key = str(uuid4())
        data = submit(c, url, body, key).json()
        root = data["reading"]["id"]
        other = submit(c, url, body).json()["reading"]["id"]
        path = f"{url}/{root}/group"
        clean = {"thread_id": root, "revision": None, "checks": []}
        update = {"expected_head": root, "expected_revision": None, "checks": checks}
        assert foreign.get(path).status_code in (403, 404)
        assert foreign.put(path, json=update).status_code in (403, 404)
        assert c.get(path).json() == clean
        assert c.put(path, json={**update, "expected_head": other}).status_code == 409
        for wrong, code in [
            (checks * 2, 422),
            (checks * 3, 422),
            ([{**checks[0], "kind": "MEETING_RECORD"}], 422),
            ([{**checks[0], "digest": checks[1]["digest"]}], 409),
            ([{**checks[0], "version_id": str(uuid4())}], 404),
        ]:
            assert c.put(path, json={**update, "checks": wrong}).status_code == code
        with monkeypatch.context() as patch:
            original = header_sources.inspect_header
            calls = []

            def inspect(doc):
                calls.append(True)
                if len(calls) > 2:
                    return None
                return original(doc)

            patch.setattr(header_sources, "inspect_header", inspect)
            assert c.put(path, json=update).status_code == 409
        assert c.get(path).json() == clean
        first = c.put(path, json=update)
        assert first.status_code == 200 and first.headers["cache-control"] == "no-store"
        saved = first.json()
        assert saved["revision"] and saved["checks"] == checks
        assert c.put(path, json=update).json() == saved
        assert c.get(path).json() == saved
        assert c.get(path).headers["cache-control"] == "no-store"
        assert c.get(f"{url}/{other}/group").json() == {**clean, "thread_id": other}
        assert read_count(ws) == 2 and c.get(f"{url}/{root}").json() == data
        assert submit(c, url, body, key).json() == data
        assert c.post(f"{url}/{root}/find", json={"version_id": ids[0], "query": "巡检"}).status_code == 404
        next_turn = submit(c, url, {**body, "thread_id": root, "expected_head": root}).json()["reading"]
        assert next_turn["request"]["version_ids"] == ids[1:]
        retry = {**update, "expected_revision": saved["revision"], "checks": []}
        assert c.put(path, json=retry).status_code == 409
        assert c.get(f"{url}/{next_turn['id']}/group").status_code == 409
        latest = {**retry, "expected_head": next_turn["id"]}
        # A missing member must not turn a saved pair into a different single.
        with transaction() as db:
            missing = db.get(VersionRow, UUID(ids[0]))
            missing.status = "FAILED_FINAL"
        unavailable = c.get(path).json()
        assert unavailable == {**saved, "checks": None}
        assert c.get(f"{url}/{root}").json() == data
        gone = c.put(path, json=latest).json()
        assert gone["revision"] != saved["revision"] and gone["checks"] == []
        assert c.put(path, json=latest).json() == gone
        with transaction() as db:
            db.get(VersionRow, UUID(ids[0])).status = "READY"
        assert c.put(path, json={**update, "expected_head": next_turn["id"]}).status_code == 409
        assert c.get(path).json() == gone
        monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
        monkeypatch.setattr(settings(), "reading_explicit_replies_enabled", True)
        forgotten = {**body, "thread_id": root, "expected_head": next_turn["id"], "reply_to": root}
        assert submit(c, url, forgotten).status_code == 409
        assert read_count(ws) == 3
        with transaction() as db:
            row = db.get(ReadingGroupRow, UUID(root))
            assert row.payload == {"checks": []}
            assert not (db.get(VersionRow, UUID(ids[0])).source_metadata or {}).get("publisher")
        monkeypatch.setattr(settings(), "reading_proposals_enabled", False)
        assert c.get(path).status_code == 409
        assert c.put(path, json=latest).status_code == 409
        assert c.get(f"{url}/{root}").json() == data


@pytest.mark.parametrize("research", [False, True])
def test_pinned_local_word_layout_keeps_publication_and_access_checks(workspace, monkeypatch, research):
    from uuid import UUID

    from citeweave.briefing import sources, word_layout

    ws, kb, url, first, second = workspace
    ids = (UUID(first), UUID(second))
    before = read_count(ws)
    req = dict(question="哪些已经明确，哪些还在讨论？", version_ids=[first, second])
    monkeypatch.setattr(settings(), "workspace_id", uuid4())
    with pytest.raises(HTTPException):
        word_layout.prepare(kb, ids, research=research)
    monkeypatch.setattr(settings(), "workspace_id", ws)
    pins = word_layout.prepare(kb, ids, research=research)
    assert len(pins) == 2 and read_count(ws) == before
    monkeypatch.setattr(settings(), "reading_docx_layouts", pins)
    with transaction() as db:
        bound = sources.bindings(db, ws, kb, ids)
        targets = [sources.project(db, b) for b in bound]
        if research:
            formulas = [sources.project(db, b, with_notation=True) for b in bound]
    real = sources._assemble
    missed = []

    def count(db, b, *args, **kw):
        missed.append(b.stamp)
        return real(db, b, *args, **kw)

    monkeypatch.setattr(sources, "_assemble", count)
    with transaction() as db:
        assert [sources.project(db, b, sources.ProjectionCache()) for b in bound] == targets
        if research:
            assert [
                sources.project(db, b, sources.ProjectionCache(), with_notation=True) for b in bound
            ] == formulas
    with client(uuid4()) as foreign:
        assert submit(foreign, url, req).status_code in (403, 404)
    with client(ws) as c:
        resp = submit(c, url, req, f"layout-once-{research}")
        assert resp.status_code == 200
        val = resp.json()
        assert submit(c, url, req, f"layout-once-{research}").json() == val
        reading = val["reading"]
        assert [item["source"]["version_id"] for item in reading["documents"]] == [first, second]
        assert reading["references"] and all(x["text"] for x in val["excerpts"])
    with client(ws) as reopened:
        path = url + "/" + reading["id"]
        assert reopened.get(path).json() == val
        ref = reading["references"][0]
        view = reopened.get(path + "/references/" + ref["label"])
        assert view.status_code == 200 and view.json()["reference"] == ref
    assert not missed and read_count(ws) == before + 1
    # A plausible-looking layout from the adjacent version never supplies units.
    monkeypatch.setattr(settings(), "reading_docx_layouts", {bound[0].stamp: pins[bound[1].stamp]})
    with transaction() as db:
        assert sources.project(db, bound[0], sources.ProjectionCache()) == targets[0]
    assert missed == [bound[0].stamp]
    monkeypatch.setattr(settings(), "reading_docx_layouts", pins)
    monkeypatch.setattr(word_layout, "_signature", lambda *_: "new-node-signature")
    with transaction() as db:
        assert sources.project(db, bound[1], sources.ProjectionCache()) == targets[1]
    assert missed == [b.stamp for b in bound]


def test_source_question_reopens_only_the_chosen_published_body_and_checked_chain(workspace, monkeypatch):
    ws, _, url, first, second = workspace
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)

    def next_input(b, question, versions=(first, second)):
        return dict(
            question=question, version_ids=list(versions), thread_id=b["thread_id"], expected_head=b["id"]
        )

    with client(ws) as c:
        initial = dict(question="哪些已经明确，哪些还在讨论？", version_ids=[first, second])
        a = submit(c, url, initial).json()
        head = a["reading"]
        point = next(p for p in head["documents"][1]["points"] if p["category"] == "decision")
        label = point["continuation"][0]
        data = next_input(head, label + " 的原文呢？")
        key = str(uuid4())
        response = submit(c, url, data, key)
        assert response.status_code == 200
        saved = response.json()
        quoted = saved["reading"]
        assert quoted["focus"]["target"] == "originals"
        assert quoted["focus"]["turn_id"] == head["id"]
        assert quoted["choice"]["version_id"] == second
        assert [d["source"]["version_id"] for d in quoted["documents"]] == [second]
        assert all(ref in head["references"] and ref["version_id"] == second for ref in quoted["references"])
        assert all(excerpt in a["excerpts"] for excerpt in saved["excerpts"])
        assert quoted["claims"][0]["quotes"] == point["labels"][-len(point["continuation"]) - 1 :]
        assert any("8 days" in x["text"] for x in saved["excerpts"])
        assert "7 days" not in str(saved["excerpts"])
        turn = url + "/" + quoted["id"]
        assert c.get(turn).json() == saved
        assert submit(c, url, data, key).json() == saved
        assert submit(c, url, next_input(head, "原文怎么说的？")).status_code == 409
        with client(uuid4()) as other:
            assert other.get(turn).status_code in (403, 404)
            assert other.get(turn + "/references/" + label).status_code in (403, 404)
        swapped = submit(c, url, next_input(quoted, "原文怎么说的？", (second, first))).json()["reading"]
        assert swapped["choice"]["state"] == "unclear"
        assert not swapped["documents"] and not swapped["references"]
        again = submit(c, url, next_input(swapped, "原文怎么说的？", (second, first))).json()["reading"]
        assert not again["claims"] and not again["references"]
        ambiguous = submit(
            c, url, next_input(submit(c, url, initial).json()["reading"], "原文怎么说的？")
        ).json()["reading"]
        assert ambiguous["focus"]["purpose"] == "clarify"
        assert not ambiguous["documents"] and not ambiguous["references"]
        missing = submit(c, url, next_input(ambiguous, "E601 的原文呢？")).json()["reading"]
        assert missing["focus"]["purpose"] == "clarify" and not missing["references"]
        assert "E601" in missing["guidance"]
        monkeypatch.setattr(settings(), "reading_linked_followups_enabled", False)
        assert c.get(turn).json() == saved
        assert submit(c, url, data, key).json() == saved


def test_failed_link_must_not_turn_one_selected_version_into_an_ambiguous_file(workspace, monkeypatch):
    ws, _, url, first, second = workspace
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
    with client(ws) as c:

        def ask(q, ids, previous=None):
            body = dict(question=q, version_ids=ids)
            if previous:
                body.update(expected_head=previous["id"], thread_id=previous["thread_id"])
            reply = submit(c, url, body)
            assert reply.status_code == 200
            return reply.json()["reading"]

        first_answer = ask("哪些已经明确？", [first])
        unlinked = ask("上面那句话的出处呢？", [second], first_answer)
        assert unlinked["choice"]["state"] == "missing_reference"
        assert not unlinked["documents"] and not unlinked["references"] and not unlinked["claims"]
        assert "改变" in unlinked["guidance"]
        renewed = ask("查找“passes”", [second], unlinked)
        assert not renewed["choice"] and renewed["claims"]
        assert all(ref["version_id"] == second for ref in renewed["references"])
        assert c.get(url + "/" + unlinked["id"]).json()["reading"] == unlinked
        wrong_file = ask("只看 B，查找“passes”", [first])
        assert wrong_file["choice"]["state"] == "unclear"
        uncertain = ask("原文呢？", [first], wrong_file)
        assert uncertain["choice"]["state"] == "unclear"
        assert not ask("查找“passes”", [first], uncertain)["references"]
        many = ask("可以看一下原文吗？", [first, second], renewed)
        assert many["choice"]["state"] == "unclear"
        assert not ask("查找“passes”", [first, second], many)["references"]
        monkeypatch.setattr(settings(), "reading_linked_followups_enabled", False)
        assert c.get(url + "/" + unlinked["id"]).json()["reading"] == unlinked


def test_find_earlier_questions_and_keep_the_current_head(workspace, monkeypatch):
    from citeweave.briefing import history

    ws, kb, url, first, second = workspace
    monkeypatch.setattr(history, "PAGE", 2)
    route = url + "/search"
    query = dict(text="zone_%7d")

    def ask(c, question, versions, prior=None):
        body = dict(question=question, version_ids=versions)
        if prior:
            body.update(thread_id=prior["thread_id"], expected_head=prior["id"])
        result = submit(c, url, body)
        assert result.status_code == 200
        return result.json()["reading"]

    with client(ws) as c:
        a = ask(c, "Zone_% 7 D 的期限有变化吗？", [first, second])
        b = ask(c, "Zone_%7d 原文怎么写？", [second], a)
        latest = ask(c, "请概括这一份文件。", [second], b)
        d = ask(c, "Zone_%7D 有没有例外？", [first])
        ask(c, "ZoneXX7d", [first])
        n = read_count(ws)
        resp = c.post(route, json=query)
        assert resp.status_code == 200 and resp.headers["cache-control"] == "no-store"
        page = resp.json()
        assert page["kb_id"] == str(kb) and page["more"]
        assert [x["id"] for x in page["items"]] == [d["id"], b["id"]]
        found = page["items"][1]
        assert found["question"] == b["request"]["question"]
        assert found["previous"] == a["request"]["question"]
        assert len(found["sources"]) == 1 and not {"references", "claims", "version_ids"} & found.keys()
        assert c.get(url + "/" + found["id"]).json()["reading"] == b
        assert read_count(ws) == n
        # A new question between pages must not repeat the old cursor or skip its predecessor.
        ask(c, "再问 Zone_%7d 的例外", [second])
        older = c.post(route, json={**query, "before": b["id"]}).json()
        assert not older["more"] and [x["id"] for x in older["items"]] == [a["id"]]
        assert older["items"][0]["previous"] is None
        assert c.get(url, params={"thread_id": b["thread_id"]}).json()[0]["id"] == latest["id"]
        assert (
            submit(
                c,
                url,
                dict(question="继续", version_ids=[second], thread_id=b["thread_id"], expected_head=b["id"]),
            ).status_code
            == 409
        )
        for fragment in ("　 ", "", "a\x00b", "a" * 1201):
            assert c.post(route, json={"text": fragment}).status_code == 422
        assert c.post(route, json={**query, "before": str(uuid4())}).status_code == 404
        other, _ = catalog.create_kb(
            ws, schemas.KnowledgeBaseCreate(name="Unrelated city district"), "other-district"
        )
        other_route = route.replace(str(kb), str(other.id))
        assert not c.post(other_route, json=query).json()["items"]
        assert c.post(other_route, json={**query, "before": b["id"]}).status_code == 404
        with client(uuid4()) as foreign:
            assert foreign.post(route, json=query).status_code in (403, 404)
        assert read_count(ws) == n + 1


def test_source_history_pages_the_content_version_and_distinguishes_reply_from_head(workspace, monkeypatch):
    from uuid import UUID

    from citeweave.briefing import history

    ws, kb, url, first, second = workspace  # Two city files share the same name.
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
    monkeypatch.setattr(settings(), "reading_explicit_replies_enabled", True)
    monkeypatch.setattr(history, "PAGE", 1)
    route = url + "/search"
    by_file = {"text": "", "evidence_version": second}

    with client(ws) as c:
        body = {"question": "哪些已经明确，哪些还在讨论？", "version_ids": [first, second]}
        start = submit(c, url, body).json()["reading"]
        away = submit(
            c,
            url,
            dict(
                question="查找“passes”", version_ids=[first], thread_id=start["id"], expected_head=start["id"]
            ),
        ).json()["reading"]
        label = next(
            p["continuation"][0] for p in start["documents"][1]["points"] if p["category"] == "decision"
        )
        question = label + " 的原文呢？"
        saved = submit(
            c,
            url,
            {
                **body,
                "thread_id": start["id"],
                "expected_head": away["id"],
                "reply_to": start["id"],
                "question": question,
            },
        ).json()
        hit = saved["reading"]["id"]
        n = read_count(ws)
        raw = c.post(route, json=by_file)
        assert raw.status_code == 200 and raw.headers["cache-control"] == "no-store"
        page = raw.json()
        assert page["evidence_version"] == second and page["more"]
        (item,) = page["items"]
        assert item["id"] == hit and item["question"] == question
        assert item["previous"] == away["request"]["question"]
        assert item["reply_to_question"] == body["question"] and item["evidence_kind"] == "passage"
        assert not {"claims", "references", "excerpts", "version_ids"} & item.keys()
        assert c.get(url + "/" + hit).json() == saved
        # Do not cross-match first's presence in the request with second's evidence.
        assert (
            c.post(route, json={"text": "", "evidence_version": first}).json()["items"][0]["id"] == away["id"]
        )
        assert c.post(route, json={**by_file, "text": label.lower()}).json()["items"] == [item]
        assert not c.post(route, json={**by_file, "text": "zzz%_"}).json()["items"]
        assert c.post(route, json={**by_file, "before": away["id"]}).status_code == 409
        assert c.post(route, json={**by_file, "before": hit, "text": "unrelated"}).status_code == 409
        assert c.post(route, json={**by_file, "evidence_version": str(uuid4())}).status_code == 404
        other, _ = catalog.create_kb(
            ws, schemas.KnowledgeBaseCreate(name="Different library"), "other-reading"
        )
        assert c.post(route.replace(str(kb), str(other.id)), json=by_file).status_code == 404
        with client(uuid4()) as outsider:
            assert outsider.post(route, json=by_file).status_code in (403, 404)
        for bad in [
            {"text": ""},
            {"text": " "},
            {**by_file, "text": "\x00"},
            {**by_file, "text": "x" * 1201},
            {**by_file, "evidence_version": "$payload"},
        ]:
            assert c.post(route, json=bad).status_code == 422
        plain = c.post(route, json={"text": question}).json()
        assert "evidence_version" not in plain and plain["items"][0]["id"] == hit
        assert not {"reply_to_question", "evidence_kind"} & plain["items"][0].keys()
        assert read_count(ws) == n
        # A later write and an unrelated intervening turn cannot shift the next page.
        assert submit(c, url, body).status_code == 200
        older = c.post(route, json={**by_file, "before": hit}).json()
        assert older["items"][0]["id"] == start["id"] and read_count(ws) == n + 1

    with transaction() as db:
        for entity, uid, attr, value, status in [
            (VersionRow, second, "status", "FAILED", 404),
            (ReadingTurnRow, start["id"], "digest", "0" * 64, 409),
        ]:
            change = db.begin_nested()
            setattr(db.get(entity, UUID(uid)), attr, value)
            db.flush()
            with pytest.raises(HTTPException) as exc:
                history.search_questions(
                    db, ws, kb, history.PastQuery(text=question, evidence_version=UUID(second))
                )
            assert exc.value.status_code == status
            change.rollback()


def test_past_question_checks_the_predecessor_and_hides_unavailable_metadata(workspace):
    from uuid import UUID

    from citeweave.briefing.history import PastQuery, search_questions

    ws, kb, url, first, _ = workspace
    with client(ws) as c:
        body = dict(question="请列出城市通行证的约定。", version_ids=[first])
        prior = submit(c, url, body).json()["reading"]
        term = "greenhouse-ticket"
        result = submit(
            c, url, dict(question=term, version_ids=[first], thread_id=prior["id"], expected_head=prior["id"])
        ).json()["reading"]
    with transaction() as db:
        local = db.begin_nested()
        version = db.get(VersionRow, UUID(first))
        version.status = "FAILED"
        db.flush()
        found = search_questions(db, ws, kb, PastQuery(text=term))
        assert len(found.items) == 1 and str(found.items[0].id) == result["id"]
        assert found.items[0].sources is None
        local.rollback()
        local = db.begin_nested()
        row = db.get(ReadingTurnRow, UUID(prior["id"]))
        row.digest = "0" * 64
        db.flush()
        with pytest.raises(HTTPException) as exc:
            search_questions(db, ws, kb, PastQuery(text=term))
        assert exc.value.status_code == 409
        local.rollback()


def test_same_question_requires_equal_answer_sources_and_context_to_fold(workspace):
    from citeweave.briefing.history import same_display

    ws, _, url, first, second = workspace
    q = "通行证 Night-pass 的有效期有多久？"
    with client(ws) as c:
        items = [
            submit(c, url, dict(question=q, version_ids=[x])).json()["reading"]
            for x in [first, first, second]
        ]
        found = c.post(url + "/search", json=dict(text="Night-pass")).json()
        assert [x["id"] for x in found["items"]] == [x["id"] for x in reversed(items)]
        assert [x["repeated_display"] for x in found["items"]] == [False, False, True]
        a, b = (api.Reading.model_validate(v) for v in items[:2])
        assert same_display(a, b)
        assert not same_display(a, b.model_copy(update={"guidance": "different"}))
        # The wording above can return a clarification with no references.
        # Use a published, nonempty set for the missing-citation counterexample.
        response = submit(c, url, dict(question="哪些已经明确？", version_ids=[first]))
        cited = api.Reading.model_validate(response.json()["reading"])
        assert cited.references
        assert not same_display(cited, cited.model_copy(update={"references": cited.references[:-1]}))


def test_proposal_section_is_bound_independently_of_the_writer_setting(agenda_workspace, monkeypatch):
    from test_reading_word_scope import STYLE, styled_docx

    from citeweave.briefing import submissions

    ws, kb, url = agenda_workspace
    ids = []
    for i, rows in enumerate(
        [
            [
                ("标题：北台预约提案", ""),
                ("提交方：北台书屋", ""),
                ("隐私保护", STYLE),
                ("观察：曾有借阅证遗失。", ""),
                ("建议：只登记当日编号，离场时删除。", ""),
                ("费用", STYLE),
                ("建议：不额外收取费用。", ""),
            ],
            [
                ("标题：山谷试点提案", ""),
                ("提交方：山谷读书会", ""),
                ("建议：为保护隐私，借还记录只保留三天。", ""),
            ],
        ]
    ):
        task = catalog.upload(
            ws, kb, styled_docx(rows), "round.docx", "original", "scope" + str(i), None, "docx-structure-v2"
        )
        run_ingestion(str(task.job.id))
        ids.append(str(task.version.id))
    for flag in (
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_linked_followups_enabled",
    ):
        monkeypatch.setattr(settings(), flag, True)
    key = str(uuid4())
    with client(ws) as c, client(uuid4()) as stranger:
        headers = c.post(url + "/headings", json={"version_ids": ids}).json()
        checks = [{k: v[k] for k in ("version_id", "digest")} for v in headers]
        assert len(checks) == 2
        body = {"question": "各方对隐私分别有什么建议？", "version_ids": ids, "header_checks": checks}
        monkeypatch.setattr(settings(), "reading_proposal_headings_enabled", False)
        old = submit(c, url, body)
        assert old.status_code == 200
        a = old.json()["reading"]
        assert not a["documents"][0]["points"] and a["documents"][1]["points"]
        monkeypatch.setattr(settings(), "reading_proposal_headings_enabled", True)
        new = submit(c, url, body, key)
        assert new.status_code == 200
        b = new.json()["reading"]
        assert b["documents"][1] == a["documents"][1]
        assert all(x in b["references"] for x in a["references"])
        d = b["documents"][0]
        assert d["source"]["matched"] == 0
        (point,) = d["points"]
        title, lead = point["labels"]
        assert point["proposal_heading"]["label"] == title and point["proposal_heading"]["level"] == 3
        assert b["claims"][0]["quotes"] == [lead]
        evidence = {e["label"]: e["text"] for e in new.json()["excerpts"]}
        assert evidence[title] == "隐私保护" and evidence[lead] == "建议：只登记当日编号，离场时删除。"
        assert c.get(url + "/" + a["id"]).json() == old.json()
        link = url + "/" + b["id"]
        assert stranger.get(link).status_code in (403, 404)
        assert c.get(link + "/proposals/" + ids[0]).json()["total"] == 0
        assert c.get(link + "/proposals/" + ids[1]).json()["total"] == 1
        # A new app has neither a prepared layout nor the previous document
        # projection. The same verified main part supplies the list and outline.
        from citeweave.briefing import word_scope

        with client(ws) as cold, monkeypatch.context() as patch:

            def duplicate(*args):
                raise AssertionError("second package parse")

            patch.setattr(word_scope, "Package", duplicate)
            assert cold.get(link).json() == new.json()
            assert cold.get(link + "/proposals/" + ids[0]).json()["total"] == 0
            assert cold.get(url + "/" + a["id"]).json() == old.json()
        assert c.post(link + "/find", json={"query": "隐私", "version_id": ids[0]}).json()["hits"][0][
            "excerpted"
        ]
        monkeypatch.setattr(settings(), "reading_proposal_headings_enabled", False)
        assert c.get(link).json() == new.json() and submit(c, url, body, key).json() == new.json()
        follow = {**body, "question": "原文是哪一句？", "thread_id": b["thread_id"], "expected_head": b["id"]}
        proof = submit(c, url, follow)
        assert proof.status_code == 200
        assert (
            proof.json()["reading"]["documents"][0]["points"][0]["proposal_heading"]
            == point["proposal_heading"]
        )
        assert c.get(url + "/" + proof.json()["reading"]["id"]).json() == proof.json()
        with monkeypatch.context() as patch:
            patch.setattr(submissions, "section_owners", lambda *args: {})
            assert c.get(link).status_code == 409
            assert c.get(link + "/proposals/" + ids[0]).status_code == 409
            assert c.get(url + "/" + a["id"]).json() == old.json()
        assert read_count(ws) == 3


def test_section_opening_is_context_and_old_results_keep_their_proof(agenda_workspace, monkeypatch):
    from test_reading_word_scope import STYLE, styled_docx

    from citeweave.briefing import api, submissions

    ws, kb, url = agenda_workspace
    ids = []
    for i, rows in enumerate(
        (
            [
                ("标题：排练室开放提案", ""),
                ("提交方：晨星剧社", ""),
                ("预约登记", STYLE),
                ("建议：先发编号牌，离开前交还。", ""),
                ("建议：饮用水自备。", ""),
                ("门禁管理", STYLE),
                ("建议：刷卡入内，严禁尾随。", ""),
                ("建议：门禁管理由当班人员负责。", ""),
            ],
            [
                ("标题：排练室使用提案", ""),
                ("提交方：青石乐团", ""),
                ("建议：预约登记仅使用会员编号。", ""),
                ("建议：门禁管理用临时访客证。", ""),
            ],
        )
    ):
        doc = catalog.upload(
            ws,
            kb,
            styled_docx(rows),
            "activity.docx",
            "original",
            "opener" + str(i),
            None,
            "docx-structure-v2",
        )
        run_ingestion(str(doc.job.id))
        ids.append(str(doc.version.id))
    for flag in (
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_proposal_scope_enabled",
        "reading_linked_followups_enabled",
    ):
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c, client(uuid4()) as stranger:
        heads = c.post(url + "/headings", json={"version_ids": ids}).json()
        assert len(heads) == 2
        checked = [{k: x[k] for k in ("version_id", "digest")} for x in heads]
        body = dict(question="两家对预约登记有什么建议？", version_ids=ids, header_checks=checked)
        monkeypatch.setattr(settings(), "reading_proposal_headings_enabled", False)
        earlier = submit(c, url, body).json()
        assert not earlier["reading"]["documents"][0]["points"]
        monkeypatch.setattr(settings(), "reading_proposal_headings_enabled", True)
        for j, q in enumerate(("预约登记", "门禁管理")):
            key = str(uuid4())
            params = {**body, "question": "两家对" + q + "有什么建议？"}
            # New answers keep literal recommendations. The adjacent paragraph
            # can be read independently, even when another row matched.
            plain = submit(c, url, params).json()
            normal = plain["reading"]
            assert len(normal["documents"][0]["points"]) == j
            assert all("word-opening-v1" not in str(d) for d in normal["documents"])
            link = url + "/" + normal["id"]
            search = link + "/find"
            body_search = {"section_opening": True}
            got = c.post(search, json=body_search)
            assert got.status_code == 200 and got.headers["Cache-Control"] == "no-store"
            [hit] = got.json()["hits"]
            assert hit["match"] == q and not hit["excerpted"] and hit["label"] is None
            location = hit["location"]
            assert location["version_id"] == ids[0]
            assert c.post(search, json={**body_search, "version_id": ids[1]}).json()["hits"] == []
            assert c.post(search, json={**body_search, "query": "elsewhere"}).status_code == 422
            assert c.post(search, json={**body_search, "version_id": str(uuid4())}).status_code == 404
            op = search + "/open"
            nav = {**body_search, "location": location}
            opened = c.post(op, json=nav).json()
            assert opened["reference"] == hit["source"]
            lines = {x["ordinal"]: x for x in opened["blocks"]}
            n = location["ordinal"]
            assert lines[n]["selected"] and lines[n]["text"] == q
            assert lines[n + 1]["text"] == (
                "建议：刷卡入内，严禁尾随。" if j else "建议：先发编号牌，离开前交还。"
            )
            for bad in [{"ordinal": n + 1}, {"version_id": ids[1]}, {"text_sha256": "f" * 64}, {"start": 1}]:
                assert c.post(op, json={**nav, "location": {**location, **bad}}).status_code in (404, 409)
            assert stranger.post(op, json=nav).status_code in (403, 404)
            with monkeypatch.context() as patch:
                patch.setattr(submissions, "opening_owner", lambda *a: None)
                assert c.post(op, json=nav).status_code == 409
                assert c.get(link).json() == plain
            assert c.get(link).json() == plain
            # Only a previous experimental producer could write word-opening-v1.
            writer = api.proposal_plan

            def legacy(docs, *args, **kwargs):
                focus, _ = writer(docs, *args, **kwargs)
                return focus, submissions.build_submissions(docs, focus, headings=True, openings=True)

            with monkeypatch.context() as patch:
                patch.setattr(api, "proposal_plan", legacy)
                res = submit(c, url, params, key)
            assert res.status_code == 200
            saved = res.json()
            b = saved["reading"]
            first, second = b["documents"]
            assert first["source"]["matched"] == j and len(first["points"]) == j + 1
            assert second["source"]["matched"] == 1 and len(b["claims"]) == j + 2
            lead = first["points"][-1]
            h, quote = lead["labels"]
            assert lead["proposal_heading"]["revision"] == "word-opening-v1"
            assert b["claims"][j]["quotes"] == [quote]
            assert h in b["claims"][j]["labels"]
            seen = {k["label"]: k["text"] for k in saved["excerpts"]}
            assert seen[h] == q and "饮用水" not in "".join(seen.values())
            link = url + "/" + b["id"]
            assert stranger.get(link).status_code in (403, 404)
            assert c.get(link + "/proposals/" + ids[0]).json()["total"] == j
            assert submit(c, url, params, key).json() == saved
            follow = {
                **params,
                "thread_id": b["thread_id"],
                "expected_head": b["id"],
                "question": "原文是哪一句？" if not j else quote + "的原文",
            }
            actual = submit(c, url, follow)
            assert actual.status_code == 200
            rv = actual.json()["reading"]
            assert rv["focus"]["target"] == "originals" and len(rv["documents"]) == 2 - j
            assert rv["documents"][0]["points"][0]["proposal_heading"] == lead["proposal_heading"]
            review_link = url + "/" + rv["id"]
            with monkeypatch.context() as patch:
                patch.setattr(settings(), "reading_proposal_headings_enabled", False)
                patch.setattr(settings(), "reading_proposal_scope_enabled", False)
                assert c.get(link).json() == saved and c.get(review_link).json() == actual.json()
                assert c.get(url + "/" + earlier["reading"]["id"]).json() == earlier
            with monkeypatch.context() as patch:
                patch.setattr(submissions, "opening_owner", lambda *a: None)
                assert c.get(link).status_code == 409
                assert c.get(review_link).status_code == 409
                assert c.get(url + "/" + earlier["reading"]["id"]).json() == earlier
        assert read_count(ws) == 7


def test_same_paragraph_in_signed_scope_has_no_implicit_claim(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace
    ids = []
    for n, issuer in enumerate(("南苑服务社", "西山同好会", "第三小组")):
        lines = [
            "标题：活动执行提案",
            "提交方：" + issuer,
            "建议：PK7 由组长负责登记。",
            "观察：PK7 的费用仍需核实。" if not n else "观察：开办费用尚在核对。",
            "建议：其他项目的费用由经理审批。",
        ]
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        new = catalog.upload(
            ws, kb, raw, "sample.docx", "original", "same-block" + str(n), None, "docx-structure-v2"
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    for flag in [
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_proposal_scope_enabled",
        "reading_linked_followups_enabled",
    ]:
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c, client(uuid4()) as other:
        headers = c.post(url + "/headings", json={"version_ids": ids}).json()
        checks = [{key: x[key] for key in ("version_id", "digest")} for x in headers]
        assert len(checks) == len(ids) == 3 and {h["publisher"] for h in headers} == {
            "南苑服务社",
            "西山同好会",
            "第三小组",
        }
        body = {
            "version_ids": ids,
            "question": "南苑服务社和西山同好会对 PK7 的费用有何提议？",
            "header_checks": checks,
        }
        response = submit(c, url, body)
        assert response.status_code == 200
        first = response.json()
        answer = first["reading"]
        assert [d["source"]["version_id"] for d in answer["documents"]] == ids[:2]
        assert [v["name"] for v in answer["focus"]["facets"]] == ["PK7", "费用"]
        assert len(answer["references"]) == 2 and all(not d["points"] for d in answer["documents"])
        item = f"{url}/{answer['id']}"
        path = item + "/find"
        payload = {"version_id": ids[0], "all_facets": True}
        page = c.post(path, json=payload)
        assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
        assert page.json()["total"] == 1
        (selected,) = page.json()["hits"]
        assert not selected["label"] and not selected["excerpted"]
        assert c.get(item + "/references/" + selected["source"]["label"]).status_code == 404
        assert other.post(path, json=payload).status_code in (403, 404)
        assert c.post(path, json=dict(payload, version_id=ids[2])).status_code == 404
        assert c.post(path, json=dict(payload, version_id=ids[1])).json()["total"] == 0
        assert c.post(path, json=dict(payload, query="PK7")).status_code == 422
        assert c.post(path, json=dict(payload, thread_id=answer["thread_id"])).status_code == 422
        link = path + "/open"
        focus = {k: selected[k] for k in ("location", "spans")}
        opened = c.post(link, json=focus)
        assert opened.status_code == 200 and opened.headers["cache-control"] == "no-store"
        assert opened.json()["reference"] == selected["source"]
        assert other.post(link, json=focus).status_code in (403, 404)
        assert c.post(link, json=dict(focus, spans=focus["spans"][::-1])).status_code == 409
        assert (
            c.post(link, json=dict(focus, location=dict(focus["location"], version_id=ids[2]))).status_code
            == 404
        )
        assert (
            c.post(link, json=dict(focus, location=dict(focus["location"], text_sha256="0" * 64))).status_code
            == 409
        )
        assert c.get(item).json() == first and read_count(ws) == 1
        retry = submit(
            c,
            url,
            dict(body, question="原文是哪一句？", thread_id=answer["thread_id"], expected_head=answer["id"]),
        )
        assert retry.status_code == 200
        assert not retry.json()["reading"]["references"] and "没有可直接引用的建议" in retry.text
        monkeypatch.setattr(settings(), "reading_proposal_scope_enabled", False)
        assert c.get(item).json() == first and read_count(ws) == 2
        assert c.post(path, json=payload).json() == page.json()


def test_explicit_term_without_old_entity_retains_checked_pair_and_quote(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace
    ids = []
    for n, (issuer, action) in enumerate(
        (
            ("绿山话剧社", "演出后由领队带走。"),
            ("秋枫合唱团", "统一锁在休息室内。"),
            ("西湖民乐社", "随排练清单一起上交。"),
        )
    ):
        rows = (
            "标题：演出器材保管提案",
            "提交方：" + issuer,
            "建议：WB5 交前台保管。",
            "建议：寄存钥匙" + action,
            "建议：WB6 保险期限根据实际演出天数计算。",
        )
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in rows)))
        new = catalog.upload(
            ws, kb, raw, "equipment.docx", "original", "pair-key" + str(n), None, "docx-structure-v2"
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    for flag in (
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_proposal_scope_enabled",
        "reading_linked_followups_enabled",
    ):
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c:
        heads = c.post(url + "/headings", json={"version_ids": ids}).json()
        assert len(heads) == 3
        initial = dict(
            version_ids=ids, header_checks=[{k: x[k] for k in ("version_id", "digest")} for x in heads]
        )
        q = "绿山话剧社和秋枫合唱团对 WB5 有什么建议？"
        first = submit(c, url, dict(initial, question=q)).json()["reading"]
        assert first["choice"]["group"] == ids[:2]
        follow = dict(
            initial, thread_id=first["thread_id"], expected_head=first["id"], question="那寄存钥匙呢？"
        )
        key = str(uuid4())
        result = submit(c, url, follow, key)
        assert result.status_code == 200
        data = result.json()
        answer = data["reading"]
        assert answer["focus"]["topic"] == "寄存钥匙" and answer["focus"]["origin"] == "explicit"
        assert answer["choice"]["group"] == ids[:2] and answer["choice"]["state"] == "continued"
        assert all(r["version_id"] in ids[:2] for r in answer["references"])
        link = url + "/" + answer["id"]
        assert c.post(link + "/find", json=dict(query="钥匙", version_id=ids[-1])).status_code == 404
        assert submit(c, url, dict(follow, question="原文是哪一句？")).status_code == 409
        quote = submit(c, url, dict(follow, expected_head=answer["id"], question="原文是哪一句？")).json()
        assert quote["reading"]["focus"]["target"] == "originals"
        assert len(quote["reading"]["claims"]) == 2
        evidence = {e["label"]: e["text"] for e in quote["excerpts"]}
        assert [[evidence[label] for label in claim["quotes"]] for claim in quote["reading"]["claims"]] == [
            ["建议：寄存钥匙演出后由领队带走。"],
            ["建议：寄存钥匙统一锁在休息室内。"],
        ]
        assert all(r["version_id"] in ids[:2] for r in quote["reading"]["references"])
        assert all("随排练清单" not in text and "WB5" not in text for text in evidence.values())
        again = submit(c, url, dict(initial, question=q)).json()["reading"]
        absent = submit(
            c,
            url,
            dict(initial, thread_id=again["thread_id"], expected_head=again["id"], question="那保险期限呢？"),
        ).json()
        a = absent["reading"]
        assert [f["name"] for f in a["focus"]["facets"]] == ["WB5", "保险期限"]
        assert not any(x["quotes"] for x in a["claims"])
        monkeypatch.setattr(settings(), "reading_proposal_scope_enabled", False)
        assert c.get(link).json() == data == submit(c, url, follow, key).json()
        assert c.get(url + "/" + a["id"]).json() == absent
        assert c.get(url + "/" + quote["reading"]["id"]).json() == quote
        assert read_count(ws) == 5


def test_signed_multi_body_originals_and_independent_short_handoff(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace
    ids = []
    for index, (publisher, period, person) in enumerate(
        (("浅草乐团", "周五", "团长"), ("云间剧社", "周日", "领队"))
    ):
        rows = (
            "标题：音乐节器械管理提案",
            "提交方：" + publisher,
            f"建议：KL6 借用截止至{period}。",
            f"建议：KL6 交给{person}清点。",
            "建议：KL7 退还器材库。",
            "建议：参演资格提前审核。",
            f"建议：入场时间为{period}下午三点。",
            "观察：服装清单待确定。" if index else "建议：服装清单附在回执中。",
        )
        raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in rows)))
        new = catalog.upload(
            ws,
            kb,
            raw,
            "performance.docx",
            "original",
            "performance-" + str(index),
            None,
            "docx-structure-v2",
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    for flag in (
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_proposal_scope_enabled",
        "reading_linked_followups_enabled",
    ):
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c:
        heads = c.post(url + "/headings", json={"version_ids": ids}).json()
        assert len(heads) == 2
        base = dict(
            version_ids=ids, header_checks=[{k: x[k] for k in ("version_id", "digest")} for x in heads]
        )
        q = dict(base, question="这两家对 KL6 分别提了什么建议？")
        key = str(uuid4())
        val = submit(c, url, q, key).json()
        a = val["reading"]
        claims = a["claims"]
        assert a["revision"] == "signed-brief-2" and len(claims) == 4
        expected = [
            "建议：KL6 借用截止至周五。",
            "建议：KL6 交给团长清点。",
            "建议：KL6 借用截止至周日。",
            "建议：KL6 交给领队清点。",
        ]

        def lines(result):
            text = {x["label"]: x["text"] for x in result["excerpts"]}
            return [text[label] for item in result["reading"]["claims"] for label in item["quotes"]]

        assert lines(val) == expected
        for altered in [
            dict(claims=claims[:-1]),
            dict(claims=claims[::-1]),
            dict(revision="document-brief-1"),
        ]:
            with pytest.raises(ValueError):
                ReadResult.model_validate({**val, "reading": {**a, **altered}})

        def ask(prior, question):
            return submit(
                c, url, dict(base, thread_id=prior["thread_id"], expected_head=prior["id"], question=question)
            ).json()

        quote = ask(a, "可以看原文吗？")
        quoted = quote["reading"]
        assert quoted["focus"]["target"] == "originals" and lines(quote) == expected
        assert [len(d["points"]) for d in quoted["documents"]] == [2, 2]
        again = submit(c, url, q).json()["reading"]
        label = again["claims"][3]["quotes"][0]
        chosen = ask(again, label + " 的原文是什么？")
        assert lines(chosen) == expected[-1:] and len(chosen["reading"]["documents"]) == 1
        plain = dict(base, question="关于参演资格，两家怎么说？")
        initial = submit(c, url, plain).json()["reading"]
        assert initial["focus"]["target"] is None and initial["revision"] == "document-brief-1"
        follow = ask(initial, "还有入场时间呢？")
        assert follow["reading"]["focus"]["topic"] == "入场时间"
        assert lines(follow) == ["建议：入场时间为周五下午三点。", "建议：入场时间为周日下午三点。"]
        second = submit(c, url, plain).json()["reading"]
        missing = ask(second, "还有服装清单呢？")
        assert missing["reading"]["focus"]["purpose"] == "clarify" and not missing["reading"]["claims"]
        monkeypatch.setattr(settings(), "reading_proposal_scope_enabled", False)
        for read in (val, quote, chosen, follow):
            assert c.get(url + "/" + read["reading"]["id"]).json() == read
        assert submit(c, url, q, key).json() == val


def test_reason_is_valid_before_publication_and_replays_with_features_disabled(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace
    ids = []
    for index, (owner, point) in enumerate((("海湾书店", "阅览室"), ("星河书园", "服务台"))):
        lines = (
            "标题：图书节借阅办法提案",
            "提交方：" + owner,
            f"建议：RX4 书架设在{point}，以便归还绘本。",
            "建议：RX4 在周末开放。",
            "建议：RX5 配置电子检索牌。",
            "观察：一楼入口较窄。",
        )
        body = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in lines)))
        new = catalog.upload(
            ws, kb, body, "loans.docx", "original", "loans-" + str(index), None, "docx-structure-v2"
        )
        run_ingestion(str(new.job.id))
        ids.append(str(new.version.id))
    for flag in (
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_proposal_scope_enabled",
        "reading_linked_followups_enabled",
        "reading_proposal_reasons_enabled",
    ):
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c:
        heads = c.post(url + "/headings", json={"version_ids": ids}).json()
        base = dict(
            version_ids=ids, header_checks=[{k: x[k] for k in ("version_id", "digest")} for x in heads]
        )
        proposals = submit(c, url, dict(base, question="这两家对 RX4 分别提了什么建议？")).json()["reading"]
        assert len(proposals["claims"]) == 4
        body = dict(
            base,
            thread_id=proposals["thread_id"],
            expected_head=proposals["id"],
            question="各家提出这些建议的理由是什么？",
        )
        key = str(uuid4())
        with monkeypatch.context() as fault:
            original_claims = api.rationale.claims

            def missing_first(docs):
                # Simulate an incomplete projection, keep the real validator.
                fault.setattr(api.rationale, "claims", original_claims)
                return ()

            fault.setattr(api.rationale, "claims", missing_first)
            rejected = submit(c, url, body, key)
            assert rejected.status_code == 409
        with transaction() as db:
            assert (
                db.scalar(select(func.count()).select_from(ReadingTurnRow).where(ReadingTurnRow.key == key))
                == 0
            )
        ok = submit(c, url, body, key)
        assert ok.status_code == 200
        receipt = ok.json()
        r = receipt["reading"]
        assert r["focus"]["target"] == "rationale" and len(r["claims"]) == 4
        assert [[p["rationale"] for p in d["points"]] for d in r["documents"]] == [
            ["purpose", "unlinked"],
            ["purpose", "unlinked"],
        ]
        assert submit(c, url, body).status_code == 409
        originals = submit(c, url, {**body, "expected_head": r["id"], "question": "原文是哪几句？"}).json()
        assert originals["reading"]["focus"]["target"] == "originals"
        assert [p["quotes"] for p in originals["reading"]["claims"]] == [p["quotes"] for p in r["claims"]]
        monkeypatch.setattr(settings(), "reading_proposal_reasons_enabled", False)
        assert submit(c, url, body, key).json() == receipt
        for stored in (receipt, originals):
            assert c.get(url + "/" + stored["reading"]["id"]).json() == stored


def test_causal_and_temporal_clauses_reopen_under_their_own_revision(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace
    facts = (
        "We suggest two RX4 desks, since one desk cannot cover the lobby.",
        "We recommend retaining RX4 receipts issued since this month began.",
    )
    ids = []
    for n, statement in enumerate(facts):
        rows = (
            "标题：图书节借阅办法提案",
            "提交方：" + ("海湾书店", "星河书园")[n],
            "Proposal 1: " + statement,
            "观察：一楼入口较窄。",
        )
        doc = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in rows)))
        uploaded = catalog.upload(
            ws, kb, doc, "loans.docx", "original", f"book-{n}", None, "docx-structure-v2"
        )
        run_ingestion(str(uploaded.job.id))
        ids.append(str(uploaded.version.id))
    for flag in (
        "reading_proceedings_enabled",
        "reading_proposals_enabled",
        "reading_proposal_scope_enabled",
        "reading_linked_followups_enabled",
        "reading_proposal_reasons_enabled",
    ):
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c:
        headers = c.post(url + "/headings", json={"version_ids": ids}).json()
        base = dict(
            version_ids=ids, header_checks=[{k: x[k] for k in ("version_id", "digest")} for x in headers]
        )
        saved = []
        for enabled in (False, True):
            monkeypatch.setattr(settings(), "reading_reason_clauses_enabled", enabled)
            initial = submit(c, url, dict(base, question="这两家对 RX4 分别提了什么建议？")).json()["reading"]
            request = dict(
                base,
                thread_id=initial["thread_id"],
                expected_head=initial["id"],
                question="各家提出这些建议的理由是什么？",
            )
            key = str(uuid4())
            val = submit(c, url, request, key).json()
            b = val["reading"]
            assert b["focus"]["target"] == "rationale"
            kinds = [p["rationale"] for d in b["documents"] for p in d["points"]]
            if enabled:
                assert kinds == ["cause", "unlinked"]
                (span,) = b["rationale_review"]["causes"]
                sel = next(t["text"] for t in val["excerpts"] if t["label"] == span["label"])
                assert sel[span["start"] : span["end"]] == "since one desk cannot cover the lobby."
            else:
                assert "rationale_review" not in b
                assert kinds == ["unlinked", "cause"]
            saved.append((val, request, key))
        for enabled in (False, True):
            monkeypatch.setattr(settings(), "reading_reason_clauses_enabled", enabled)
            for val, request, key in saved:
                assert c.get(url + "/" + val["reading"]["id"]).json() == val
                assert submit(c, url, request, key).json() == val


def test_quoted_reply_follows_selected_evidence_but_commits_only_at_tip(workspace, monkeypatch):
    from uuid import UUID

    ws, _, url, first, second = workspace
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
    monkeypatch.setattr(settings(), "reading_explicit_replies_enabled", False)
    before = read_count(ws)
    base = {"version_ids": [first, second], "question": "哪些已经明确，哪些还在讨论？"}
    with client(ws) as c:
        old_result = submit(c, url, base).json()
        old = old_result["reading"]
        different_thread = submit(c, url, base).json()["reading"]

        def target(doc):
            return next(p["continuation"][0] for p in doc["points"] if p["category"] == "decision")

        tip = old
        for _ in range(9):
            # An intervening question need not use the same files as an older reply.
            away = {
                "version_ids": [first],
                "thread_id": old["id"],
                "expected_head": tip["id"],
                "question": "查找“passes”",
            }
            tip = submit(c, url, away).json()["reading"]
        req = {
            **base,
            "thread_id": old["id"],
            "expected_head": tip["id"],
            "reply_to": old["id"],
            "question": target(old["documents"][1]) + " 的原文呢？",
        }
        assert submit(c, url, req).status_code == 409
        monkeypatch.setattr(settings(), "reading_explicit_replies_enabled", True)
        for change, code in [
            ({"thread_id": None, "expected_head": None}, 422),
            ({"reply_to": tip["id"]}, 422),
            ({"reply_to": str(uuid4())}, 409),
            ({"reply_to": different_thread["id"]}, 409),
            ({"version_ids": [second, first]}, 409),
            ({"version_ids": [first]}, 409),
        ]:
            assert submit(c, url, {**req, **change}).status_code == code
        with client(uuid4()) as other:
            assert submit(other, url, req).status_code in (403, 404)
        assert read_count(ws) == before + 11
        key = str(uuid4())
        with ThreadPoolExecutor(2) as pool:
            saved, again = list(pool.map(lambda _: submit(c, url, req, key), range(2)))
        assert saved.status_code == again.status_code == 200
        result = saved.json()
        assert result == again.json()
        b = result["reading"]
        assert b["focus"]["target"] == "originals"
        assert b["focus"]["turn_id"] == b["request"]["reply_to"] == old["id"]
        assert b["request"]["expected_head"] == tip["id"]
        with transaction() as db:
            assert db.get(ReadingTurnRow, UUID(b["id"])).parent_id == UUID(tip["id"])
        assert "8 days" in str(result["excerpts"]) and "7 days" not in str(result["excerpts"])
        assert all(ref in old["references"] and ref["version_id"] == second for ref in b["references"])
        assert submit(c, url, req).status_code == 409
        assert submit(c, url, {**req, "reply_to": None}, key).status_code == 409
        assert read_count(ws) == before + 12
        following = {**base, "thread_id": old["id"], "expected_head": b["id"]}
        assert submit(c, url, following).status_code == 200
        monkeypatch.setattr(settings(), "reading_explicit_replies_enabled", False)
        monkeypatch.setattr(settings(), "reading_linked_followups_enabled", False)
        assert c.get(url + "/" + b["id"]).json() == submit(c, url, req, key).json() == result
        assert c.get(url + "/" + old["id"]).json() == old_result
        assert read_count(ws) == before + 13


def test_selected_history_cannot_undo_clear_or_reuse_non_answers(workspace, monkeypatch):
    ws, _, url, first, second = workspace
    monkeypatch.setattr(settings(), "reading_explicit_replies_enabled", True)
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
    before = read_count(ws)
    with client(ws) as c:
        root = submit(c, url, {"version_ids": [first], "question": "查找“passes”"}).json()["reading"]

        def ask(tip, question, ids=(first,), reply=None):
            req = dict(
                version_ids=list(ids), thread_id=root["id"], expected_head=tip["id"], question=question
            )
            if reply:
                req["reply_to"] = reply["id"]
            return submit(c, url, req)

        unknown = ask(root, "E999 的原文呢？").json()["reading"]
        assert not unknown["references"]
        tip = ask(unknown, "查找“service”").json()["reading"]
        assert ask(tip, "原文是哪一句？", reply=unknown).status_code == 409
        clear = ask(tip, "取消主题限定，概括整份报告").json()["reading"]
        assert clear["focus"]["origin"] == "cleared"
        switched = ask(clear, "查找“service”", [second]).json()["reading"]
        res = ask(switched, "原文是哪一句？", reply=root)
        assert res.status_code == 409 and res.json()["error"]["code"] == "reading_reply_cleared"
        assert read_count(ws) == before + 5
        # The older text remains readable. A fresh explicit question still works.
        assert c.get(url + "/" + root["id"]).json()["reading"] == root
        assert ask(switched, "查找“passes”").status_code == 200


def test_numeric_exception_commits_source_offsets_and_reopens_with_switch_off(workspace, monkeypatch):
    """Original two-clause policy. No annotations or generated fixtures."""
    import copy

    from pydantic import ValidationError

    ws, kb, url, _, _ = workspace
    for key, value in (
        ("reading_linked_followups_enabled", True),
        ("reading_condition_checks_enabled", True),
        ("reading_notes_enabled", False),
    ):
        monkeypatch.setattr(settings(), key, value)
    rows = [
        "决定：关于访问的规则如下：",
        "签收为强制要求，除访问不超过5天的来宾外，也就是说访问不超过5天的来宾可选签收。",
        "注：其他例外待定。",
    ]
    raw = archive(docx_parts("".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in rows)))
    item = catalog.upload(ws, kb, raw, "visit.docx", "original", uuid4().hex, None, "docx-structure-v2")
    run_ingestion(str(item.job.id))
    base = {"version_ids": [str(item.version.id)]}
    with client(ws) as c:
        original = submit(c, url, dict(base, question="关于“访问”有什么决定？")).json()["reading"]
        key = str(uuid4())
        request = dict(base, question="那访问3天呢？", thread_id=original["id"], expected_head=original["id"])
        result = submit(c, url, request, key)
        assert result.status_code == 200
        wire = result.json()
        body = wire["reading"]
        proof = body.get("condition_check")
        assert proof and proof["outcome"] == "inside"
        assert proof["asked"] == "3天" and proof["limit"] == "不超过5天"
        grp = proof["scope"]
        texts = {e["label"]: e["text"] for e in wire["excerpts"]}
        assert texts[grp["label"]][grp["start"] : grp["end"]] == "访问不超过5天的来宾"
        assert grp["label"] in body["claims"][0]["quotes"]
        assert any(rows[2] in s for s in texts.values())
        for prop, v in (
            ("limit", "不超过6天"),
            ("asked", "30天"),
            ("outcome", "outside"),
            ("explanation", "都可以"),
            ("scope", {**grp, "start": 0}),
            ("action", grp),
        ):
            altered = copy.deepcopy(wire)
            altered["reading"]["condition_check"][prop] = v
            with pytest.raises(ValidationError):
                ReadResult.model_validate(altered)
        monkeypatch.setattr(settings(), "reading_condition_checks_enabled", False)
        monkeypatch.setattr(settings(), "reading_linked_followups_enabled", False)
        assert c.get(url + "/" + body["id"]).json() == submit(c, url, request, key).json() == wire
        assert "condition_check" not in original


def test_guide_reopens_segmented_result_with_switch_off_and_no_cross_file_scope(
    agenda_workspace, monkeypatch
):
    ws, kb, url = agenda_workspace
    abstract = "We examine how the choices affect response time. " * 24
    result = "For the short run, Lake was faster than Cove. " + "More detail about observations. " * 37
    raw = archive(
        docx_parts(
            "<w:p><w:r><w:t>Storage performance</w:t></w:r></w:p>"
            f"<w:p><w:r><w:t>{abstract}</w:t></w:r></w:p>"
            '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Results under load</w:t></w:r></w:p>'
            f"<w:p><w:r><w:t>{result}</w:t></w:r></w:p>"
        )
    )
    new = catalog.upload(ws, kb, raw, "bench.docx", "original", "guide-unit", None, "docx-structure-v2")
    run_ingestion(str(new.job.id))
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
    body = dict(question="Lake 和 Cove 表现有什么区别？", version_ids=[str(new.version.id)])
    before = read_count(ws)
    with client(ws) as c, client(uuid4()) as other:
        legacy = submit(c, url, body).json()
        assert legacy["reading"]["focus"]["target"] != "section-guide-v1"
        monkeypatch.setattr(settings(), "reading_section_guides_enabled", True)
        key = str(uuid4())
        wire = submit(c, url, body, key).json()
        answer = wire["reading"]
        assert answer["focus"]["target"] == "section-guide-v1"
        refs = answer["references"]
        assert len(refs) == 3 and refs[1]["location"] == refs[2]["location"]
        assert "".join(e["text"] for e in wire["excerpts"][1:]).strip() == result.strip()
        req = dict(
            body, question="这个结论有哪些条件？", thread_id=answer["thread_id"], expected_head=answer["id"]
        )
        reply = submit(c, url, req).json()
        assert reply["reading"]["focus"]["turn_id"] == answer["id"]
        assert reply["excerpts"] == wire["excerpts"]
        monkeypatch.setattr(settings(), "reading_section_guides_enabled", False)
        monkeypatch.setattr(settings(), "reading_linked_followups_enabled", False)
        for saved in (legacy, wire, reply):
            path = f"{url}/{saved['reading']['id']}"
            assert c.get(path).json() == saved
            assert other.get(path).status_code == 404
        assert submit(c, url, body, key).json() == wire
        for ref, excerpt in zip(refs, wire["excerpts"], strict=True):
            path = f"{url}/{answer['id']}/references/{ref['label']}"
            assert other.get(path).status_code == 404
            window = c.get(path).json()
            assert [x["text"] for x in window["blocks"] if x["selected"]] == [excerpt["text"]]
        assert read_count(ws) == before + 3


def test_guide_compares_displayed_proofs_only_within_one_authorized_document(agenda_workspace, monkeypatch):
    ws, kb, url = agenda_workspace

    def new(n, parent=None):
        rows = [
            "Source: Library",
            "Title: Trial plans",
            "Document for: Discussion",
            "Proposal 1: Keep the central desk.",
            f"Note: Edition {n}.",
        ]
        payload = archive(docx_parts("".join(f"<w:p><w:r><w:t>{x}</w:t></w:r></w:p>" for x in rows)))
        created = catalog.upload(
            ws, kb, payload, "plans.docx", "original", "trial-ed" + str(n), parent, "docx-structure-v2"
        )
        run_ingestion(str(created.job.id))
        return created.version

    a = new(1)
    b = new(2, a.document_id)
    other = new(3)
    unrelated = new(4, other.document_id)
    assert a.document_id != unrelated.document_id and b.sequence == unrelated.sequence
    for flag in ("reading_section_guides_enabled", "reading_linked_followups_enabled"):
        monkeypatch.setattr(settings(), flag, True)
    with client(ws) as c:

        def send(versions, q, parent=None):
            req = dict(version_ids=[str(v.id) for v in versions], question=q)
            if parent:
                req.update(expected_head=parent["id"], thread_id=parent["thread_id"])
            reply = submit(c, url, req)
            assert reply.status_code == 200
            return reply.json()["reading"]

        initial = send([a], "这份材料主要讲了什么？")
        matched = send([b], "换到新版，建议相同吗？", initial)
        assert "逐字相同" in matched["guidance"] and "全文" in matched["guidance"]
        assert {r["version_id"] for r in matched["references"]} == {str(b.id)}
        back = send([a], "看看上一版的原文。", matched)
        assert {r["version_id"] for r in back["references"]} == {str(a.id)}
        separate = send([unrelated], "换到新版，建议相同吗？", back)
        assert "逐字相同" not in separate["guidance"]
        monkeypatch.setattr(settings(), "reading_section_guides_enabled", False)
        assert c.get(f"{url}/{matched['id']}").json()["reading"] == matched


def test_reading_walkthrough_comparison_retains_the_measurement_limit(agenda_workspace, monkeypatch):
    from scripts.reader_walkthrough import field_test

    ws, kb, url = agenda_workspace
    name, raw = next(iter(field_test().items()))
    new = catalog.upload(ws, kb, raw, name, "original", "walk-study", None, "docx-structure-v2")
    run_ingestion(str(new.job.id))
    monkeypatch.setattr(settings(), "reading_linked_followups_enabled", True)
    monkeypatch.setattr(settings(), "reading_section_guides_enabled", True)
    body = dict(question="Pine 和 Reed 表现有什么区别？", version_ids=[str(new.version.id)])
    with client(ws) as c:
        wire = submit(c, url, body).json()
        answer = wire["reading"]
        assert answer["focus"]["target"] == "section-guide-v1"
        title, result = (x["text"] for x in wire["excerpts"])
        assert "白天" in title and "180 毫秒" in result
        req = dict(
            body,
            question="这一结论适用于什么条件？",
            thread_id=answer["thread_id"],
            expected_head=answer["id"],
        )
        again = submit(c, url, req).json()
        assert again["reading"]["focus"]["turn_id"] == answer["id"]
        assert "隧道和夜间没有测量" in again["excerpts"][-1]["text"]
        assert not again["reading"]["documents"][0]["points"][-1].get("display_range")
        assert c.get(f"{url}/{answer['id']}").json() == wire


def test_grouped_header_is_rebound_after_rollback(agenda_workspace, monkeypatch):
    from test_reading_grouped_tables import Q, matrix_markup

    ws, kb, url = agenda_workspace
    raw = archive(docx_parts(matrix_markup()))
    new = catalog.upload(ws, kb, raw, "columns.docx", "original", "guide-axis", None, "docx-structure-v2")
    run_ingestion(str(new.job.id))
    s = settings()
    monkeypatch.setattr(s, "reading_linked_followups_enabled", True)
    monkeypatch.setattr(s, "reading_section_guides_enabled", True)
    question = dict(question=Q, version_ids=[str(new.version.id)])
    key = str(uuid4())
    before = read_count(ws)
    with client(ws) as c, client(uuid4()) as other:
        legacy = submit(c, url, question).json()
        assert "questions-v3" != legacy["reading"].get("guide_revision")
        monkeypatch.setattr(s, "reading_question_guides_enabled", True)
        out = submit(c, url, question, key)
        assert out.is_success
        saved = out.json()
        b = saved["reading"]
        assert b["guide_revision"] == "questions-v3" and "15 km 高于 4 km" in b["title"]
        assert b["focus"]["terms"] == ["4 km", "15 km"]
        assert [x["text"] for x in saved["excerpts"]][-6:] == ["4", "8.5", "4.0", "8.50", "15", "11.4"]
        monkeypatch.setattr(s, "reading_question_guides_enabled", False)
        monkeypatch.setattr(s, "reading_section_guides_enabled", False)
        assert submit(c, url, question, key).json() == saved
        old = f"{url}/{legacy['reading']['id']}"
        assert c.get(old).json() == legacy
        p = f"{url}/{b['id']}"
        assert c.get(p).json() == saved
        assert other.get(p).status_code == 404
        for ref, original in zip(b["references"], saved["excerpts"], strict=True):
            loc = f"{p}/references/{ref['label']}"
            assert other.get(loc).status_code == 404
            data = c.get(loc).json()
            assert [x["text"] for x in data["blocks"] if x["selected"]] == [original["text"]]
        assert read_count(ws) == before + 2


def test_continued_reading_keeps_its_original_subject_across_switches(agenda_workspace, monkeypatch):
    from test_reading_scoped_guides import CUE, NEXT, OPTIONS, TARGET, Q, header

    ws, kb, url = agenda_workspace
    rows = "".join(f"<w:p><w:r><w:t>{v}</w:t></w:r></w:p>" for v in header("30b", "(June 1, 2030)"))
    rows += '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Budget</w:t></w:r></w:p>'
    rows += "".join(f"<w:p><w:r><w:t>{v}</w:t></w:r></w:p>" for v in (*OPTIONS, CUE, TARGET))
    raw = archive(docx_parts(rows))
    job = catalog.upload(ws, kb, raw, "review.docx", "original", "scope-v4", None, "docx-structure-v2")
    run_ingestion(str(job.job.id))
    s = settings()
    toggles = [
        "reading_linked_followups_enabled",
        "reading_section_guides_enabled",
        "reading_question_guides_enabled",
    ]
    for name in toggles:
        monkeypatch.setattr(s, name, True)
    before = read_count(ws)
    body = dict(question=Q, version_ids=[str(job.version.id)])
    key = str(uuid4())
    with client(ws) as c, client(uuid4()) as other:
        legacy = submit(c, url, body).json()
        assert legacy["reading"].get("guide_revision") not in ("scopes-v4", "scopes-v5")
        monkeypatch.setattr(s, "reading_scoped_guides_enabled", True)
        first = submit(c, url, body, key).json()
        a = first["reading"]
        assert a["guide_revision"] == "scopes-v5" and a["focus"]["terms"] == ["Budget"]
        assert [x["text"] for x in first["excerpts"]][: len(OPTIONS)] == list(OPTIONS)
        follow = dict(body, question=NEXT, thread_id=a["thread_id"], expected_head=a["id"])
        second = submit(c, url, follow).json()
        b = second["reading"]
        assert b["guide_revision"] == "scopes-v5" and b["focus"]["turn_id"] == a["id"]
        assert b["focus"]["terms"] == ["Budget", "EDV"]
        assert [x["text"] for x in second["excerpts"]][:2] == [TARGET, CUE]
        assert c.get(f"{url}/{legacy['reading']['id']}").json() == legacy
        for name in ["reading_scoped_guides_enabled", *reversed(toggles)]:
            monkeypatch.setattr(s, name, False)
        assert submit(c, url, body, key).json() == first
        for wire in (legacy, first, second):
            path = f"{url}/{wire['reading']['id']}"
            assert c.get(path).json() == wire
            assert other.get(path).status_code == 404
            for ref, excerpt in zip(wire["reading"]["references"], wire["excerpts"], strict=True):
                link = f"{path}/references/{ref['label']}"
                assert other.get(link).status_code == 404
                assert [x["text"] for x in c.get(link).json()["blocks"] if x["selected"]] == [excerpt["text"]]
        assert read_count(ws) == before + 3


def test_identity_interruption_preserves_actual_topic_but_not_the_old_write_head(
    agenda_workspace, monkeypatch
):
    from test_reading_scoped_guides import CUE, NEXT, OPTIONS, TARGET, Q, header

    ws, kb, url = agenda_workspace
    rows = "".join(f"<w:p><w:r><w:t>{v}</w:t></w:r></w:p>" for v in header("30b", "(June 1, 2030)"))
    rows += '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Budget</w:t></w:r></w:p>'
    rows += "".join(f"<w:p><w:r><w:t>{v}</w:t></w:r></w:p>" for v in (*OPTIONS, CUE, TARGET))
    upload = catalog.upload(
        ws,
        kb,
        archive(docx_parts(rows)),
        "budget-meeting.docx",
        "original",
        "budget-topic",
        None,
        "docx-structure-v2",
    )
    run_ingestion(str(upload.job.id))
    cfg = settings()
    flags = [
        "reading_linked_followups_enabled",
        "reading_section_guides_enabled",
        "reading_question_guides_enabled",
        "reading_scoped_guides_enabled",
        "reading_source_roles_enabled",
    ]
    for flag in flags:
        monkeypatch.setattr(cfg, flag, True)
    original = dict(version_ids=[str(upload.version.id)], question=Q)
    before = read_count(ws)
    with client(ws) as c, client(uuid4()) as other:
        first = submit(c, url, original).json()
        turn = first["reading"]
        assert turn["guide_revision"] == "scopes-v5"
        middle = dict(
            original,
            thread_id=turn["thread_id"],
            expected_head=turn["id"],
            question="这是正式规范还是报告草案？",
        )
        side = submit(c, url, middle).json()
        ident = side["reading"]
        assert ident["guide_revision"] == "sources-v6" and not ident["focus"]["terms"]
        assert all(p["category"] == "identity" for d in ident["documents"] for p in d["points"])
        assert submit(c, url, dict(middle, question=NEXT)).status_code == 409
        assert read_count(ws) == before + 2
        key = str(uuid4())
        last = dict(middle, expected_head=ident["id"], question=NEXT)
        final = submit(c, url, last, key).json()
        nxt = final["reading"]
        assert nxt["guide_revision"] == "topic-return-v1"
        assert nxt["focus"]["origin"] == "returned" and "上条" not in nxt["guidance"]
        assert nxt["request"]["expected_head"] == ident["id"] and nxt["focus"]["turn_id"] == turn["id"]
        assert [x["text"] for x in final["excerpts"]][:2] == [TARGET, CUE]
        for flag in flags:
            monkeypatch.setattr(cfg, flag, False)
        assert submit(c, url, last, key).json() == final
        for wire in (first, side, final):
            address = f"{url}/{wire['reading']['id']}"
            assert c.get(address).json() == wire
            assert other.get(address).status_code == 404
            for e in wire["excerpts"]:
                link = f"{address}/references/{e['label']}"
                assert other.get(link).status_code == 404
                assert [x["text"] for x in c.get(link).json()["blocks"] if x["selected"]] == [e["text"]]
        assert read_count(ws) == before + 3


def test_row_review_links_are_optional_positions_in_one_authorized_version(workspace, monkeypatch):
    ws, kb, url, _, _ = workspace
    cfg = settings()
    for feature in (
        "reading_research_enabled",
        "reading_topic_evolution_enabled",
        "reading_source_checks_enabled",
        "reading_table_discussion_enabled",
    ):
        monkeypatch.setattr(cfg, feature, True)
    monkeypatch.setattr(cfg, "reading_row_review_enabled", False)

    def para(s):
        return f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>"

    def sample(caption, header, reading):
        def row(left, right):
            return "<w:tr>" + "".join("<w:tc>" + para(v) + "</w:tc>" for v in (left, right)) + "</w:tr>"

        return (
            para(caption)
            + "<w:tbl><w:tblGrid><w:gridCol/><w:gridCol/></w:tblGrid>"
            + row("Run", header)
            + row("Bench", reading)
            + "</w:tbl>"
        )

    xml = sample("Table 1: Delay", "Delay (us)", "8.30") + sample("Table 2: Payload", "Size (B)", "512")
    upload = catalog.upload(
        ws, kb, archive(docx_parts(xml)), "timing.docx", "original", "run-index", None, "docx-structure-v2"
    )
    run_ingestion(str(upload.job.id))
    version = str(upload.version.id)
    req = {"question": "Delay 8.30 的时候，测的是多大的包？", "version_ids": [version]}
    with client(ws) as c:
        initial = submit(c, url, req, "examine-row").json()
        turn = initial["reading"]["id"]
        path = url + "/" + turn + "/research/tables"
        original = c.get(path).json()
        assert "row_hints" not in original and len(original["candidates"]) == 1
        monkeypatch.setattr(cfg, "reading_row_review_enabled", True)
        response = c.get(path)
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        enriched = response.json()
        (hint,) = enriched.pop("row_hints")
        assert enriched == original
        row = original["candidates"][0]["material"]["groups"][0]["source_table"]["rows"][1]
        assert hint == {"number": 2, "anchors": row[0]["labels"]}
        assert "512" not in json.dumps(hint)
        opened = c.get(path + "/2").json()
        assert opened["groups"][0]["source"]["version_id"] == version
        assert any(v["text"] == "512" for v in opened["originals"])
        assert submit(c, url, req, "examine-row").json() == initial
        assert c.get(path + "/3").status_code == 409
        monkeypatch.setattr(cfg, "reading_table_discussion_enabled", False)
        assert "row_hints" not in c.get(path).json()
        assert c.get(path + "/2").status_code == 409
        monkeypatch.setattr(cfg, "reading_table_discussion_enabled", True)
        monkeypatch.setattr(cfg, "reading_row_review_enabled", False)
        assert c.get(path).json() == original

    monkeypatch.setattr(cfg, "reading_row_review_enabled", True)
    with client(uuid4()) as outside:
        for endpoint in (path, path + "/2"):
            assert outside.get(endpoint).status_code in (403, 404)


def test_table_discussion_is_a_checked_choice_and_survives_switch_off(workspace, monkeypatch):
    ws, kb, url, _, _ = workspace
    f = settings()
    for name in (
        "reading_research_enabled",
        "reading_topic_evolution_enabled",
        "reading_source_checks_enabled",
    ):
        monkeypatch.setattr(f, name, True)
    monkeypatch.setattr(f, "reading_table_discussion_enabled", False)

    def para(s):
        return f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>"

    def row(*values):
        return "<w:tr>" + "".join("<w:tc>" + para(x) + "</w:tc>" for x in values) + "</w:tr>"

    first = ("Receiver settings. " * 60)[:958] + " "
    text = first + "Table 9 has post-layout estimates only."
    grid = (
        "<w:tbl><w:tblGrid><w:gridCol/><w:gridCol/></w:tblGrid>"
        + row("Mode", "Power (mW)")
        + row("sleep", "2.5")
        + "</w:tbl>"
    )
    xml = (
        para(text)
        + para("See Table 90 for another configuration.")
        + para("Table 9: Receiver power")
        + grid
        + para("This applies elsewhere.")
    )
    content = archive(docx_parts(xml))
    upload = catalog.upload(
        ws, kb, content, "modes.docx", "original", "comparison-grid", None, "docx-structure-v2"
    )
    run_ingestion(str(upload.job.id))
    version = str(upload.version.id)
    req = {"question": "Receiver power 是实测的吗？", "version_ids": [version]}
    with client(ws) as c:
        got = submit(c, url, req, "compare-reading").json()
        turn = got["reading"]["id"]
        root = url + "/" + turn + "/research/tables"
        path = root + "/1"
        plain = c.get(root).json()
        assert "directory" not in plain and len(plain["candidates"]) == 1
        assert c.get(path).status_code == 409
        strict = plain["candidates"][0]["material"]
        change = {
            "kb_id": str(kb),
            "reading_id": turn,
            "title": "Receiver",
            "kind": "source_table",
            "table": {"version_id": version, "number": 1, "layout": "context-v1"},
            "slots": [strict["groups"][0]["key"]],
            "evidence_digest": strict["evidence_digest"],
        }
        old = str(uuid4())
        old_target = "/v1/research-topics/" + old
        legacy = c.put(old_target, json={"operation_id": old, "change": change})
        assert legacy.status_code == 200
        monkeypatch.setattr(f, "reading_table_discussion_enabled", True)
        view = c.get(root).json()
        assert (
            view["candidates"] == plain["candidates"]
            and view["directory"]["entries"][0]["caption"] == "Table 9: Receiver power"
        )
        assert c.get(old_target).json() == legacy.json()
        for n in (0, 9):
            assert c.get(root + "/" + str(n)).status_code == 409
        answer = c.get(path)
        assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
        data = answer.json()
        g = data["groups"][0]
        details = g["source_table"]["discussion"]
        assert details["marker"] == "Table 9" and details["matches"] == 1
        assert not g["source_table"]["after"]
        (mention,) = details["paragraphs"]
        assert mention["start"] == len(first) and len(mention["labels"]) == 2
        assert "".join(o["text"] for o in data["originals"] if o["ref"]["label"] in mention["labels"]) == text
        op = str(uuid4())
        target = "/v1/research-topics/" + op
        mutation = {"operation_id": op, "change": change}
        change["slots"] = [g["key"]]
        change["table"]["layout"] = "discussion-v1"
        assert c.put(target, json=mutation).status_code == 409
        change["evidence_digest"] = data["evidence_digest"]
        change["table"]["layout"] = "context-v1"
        assert c.put(target, json=mutation).status_code == 409
        change["table"]["layout"] = "discussion-v1"
        pin = c.put(target, json=mutation)
        assert pin.status_code == 200 and pin.json()["entries"][0]["material"] == data
        assert c.put(target, json=mutation).json() == pin.json()
        mention_url = target + f"/sources/{op}/" + mention["labels"][1] + f"?revision_id={op}"
        excerpt = c.get(mention_url).json()
        assert excerpt["paragraphs"][0]["text_sha256"] == sha256(text.encode()).hexdigest()
        other = str(uuid4())
        assert (
            c.put(
                target, json={"operation_id": other, "change": change, "expected": str(uuid4())}
            ).status_code
            == 409
        )
        assert c.get(target).json() == pin.json()
        with client(uuid4()) as foreign:
            for url_ in (root, path, target, mention_url):
                assert foreign.get(url_).status_code in (403, 404)
    monkeypatch.setattr(f, "reading_table_discussion_enabled", False)
    with client(ws) as c:
        assert c.get(path).status_code == 409
        assert c.get(root).json() == plain
        assert c.get(target).json() == pin.json()
        assert c.put(target, json=mutation).json() == pin.json()
        assert c.get(old_target).json() == legacy.json()
        assert c.get(mention_url).json() == excerpt
        assert (
            c.put("/v1/research-topics/" + other, json={"operation_id": other, "change": change}).status_code
            == 409
        )
