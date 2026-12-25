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

    def slow(*args):
        counter.append(1)
        started.set()
        if not release.wait(12):
            raise ValueError("guard_expired")
        return original(*args)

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

        def fail(*args):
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

    def record(db, b, cache=None):
        seen.append(str(b.source.version_id))
        return actual(db, b, cache)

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

    def record(db, b, cache=None):
        seen.append(str(b.source.version_id))
        return actual(db, b, cache)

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
