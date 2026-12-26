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

    def slow(*args, with_markers=False):
        counter.append(1)
        started.set()
        if not release.wait(12):
            raise ValueError("guard_expired")
        return original(*args, with_markers=with_markers)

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

        def fail(*args, with_markers=False):
            raise ValueError("must never echo the body")

        with monkeypatch.context() as scope:
            scope.setattr(sources, "_assemble", fail)
            failed = c.post(url + "/coverage", json={"version_ids": [first]})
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
        assert read_count(ws) == 3
        with transaction() as db:
            row = db.get(ReadingGroupRow, UUID(root))
            assert row.payload == {"checks": []}
            assert not (db.get(VersionRow, UUID(ids[0])).source_metadata or {}).get("publisher")
        monkeypatch.setattr(settings(), "reading_proposals_enabled", False)
        assert c.get(path).status_code == 409
        assert c.put(path, json=latest).status_code == 409
        assert c.get(f"{url}/{root}").json() == data


def test_pinned_local_word_layout_keeps_publication_and_access_checks(workspace, monkeypatch):
    from uuid import UUID

    from citeweave.briefing import sources, word_layout

    ws, kb, url, first, second = workspace
    ids = (UUID(first), UUID(second))
    before = read_count(ws)
    req = dict(question="哪些已经明确，哪些还在讨论？", version_ids=[first, second])
    monkeypatch.setattr(settings(), "workspace_id", uuid4())
    with pytest.raises(HTTPException):
        word_layout.prepare(kb, ids)
    monkeypatch.setattr(settings(), "workspace_id", ws)
    pins = word_layout.prepare(kb, ids)
    assert len(pins) == 2 and read_count(ws) == before
    monkeypatch.setattr(settings(), "reading_docx_layouts", pins)
    with transaction() as db:
        bound = sources.bindings(db, ws, kb, ids)
        targets = [sources.project(db, b) for b in bound]
    real = sources._assemble
    missed = []

    def count(db, b, *args, **kw):
        missed.append(b.stamp)
        return real(db, b, *args, **kw)

    monkeypatch.setattr(sources, "_assemble", count)
    with transaction() as db:
        assert [sources.project(db, b, sources.ProjectionCache()) for b in bound] == targets
    with client(uuid4()) as foreign:
        assert submit(foreign, url, req).status_code in (403, 404)
    with client(ws) as c:
        resp = submit(c, url, req, "layout-once")
        assert resp.status_code == 200
        val = resp.json()
        assert submit(c, url, req, "layout-once").json() == val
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
