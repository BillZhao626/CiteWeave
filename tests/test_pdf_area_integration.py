"""Original PDFs through real, isolated ingestion and HTTP research mutations."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from reportlab.pdfgen import canvas
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

from citeweave import catalog, schemas
from citeweave.blobs import LocalBlobStore
from citeweave.briefing import pdf_areas
from citeweave.briefing import research_api as api
from citeweave.db import transaction
from citeweave.document_profiles import PAGE_REVIEW
from citeweave.ingestion import run_ingestion
from citeweave.settings import settings


def _pages(ms):
    f = BytesIO()
    paper = canvas.Canvas(f)
    paper.drawString(100, 670, "Timing summary")
    paper.showPage()
    paper.drawString(100, 680, f"Response time: {ms} ms under load.")
    paper.showPage()
    paper.save()
    return f.getvalue()


def test_page_study_survives_a_real_revision_and_feature_rollback(workspace, monkeypatch):
    ws, kb, url, other, _ = workspace
    cfg = settings()
    flag = "reading_pdf_areas_enabled"
    monkeypatch.setattr(cfg, "reading_research_enabled", True)
    monkeypatch.setattr(cfg, flag, False)
    original = _pages(17)

    def upload(c, body, **changes):
        params = dict(license="local-review-only", filename="timing.pdf", ingestion_profile=PAGE_REVIEW)
        return c.post(
            f"/v1/knowledge-bases/{kb}/documents",
            params={**params, **changes},
            content=body,
            headers={"content-type": "application/pdf", "Idempotency-Key": str(uuid4())},
        )

    with client(ws) as c:
        assert upload(c, original).status_code == 409
        monkeypatch.setattr(cfg, flag, True)
        assert upload(c, original, license="original").status_code == 422
        upload1 = upload(c, original)
        assert upload1.status_code == 202
        v1 = upload1.json()["version"]
        one = v1["id"]
        link = f"/v1/document-versions/{one}/content"
        session = "reading_pdf_session_enabled"
        grant = "x-citeweave-open-page"
        monkeypatch.setattr(cfg, session, False)
        assert grant not in c.get(link).headers and grant not in c.head(link).headers
        monkeypatch.setattr(cfg, session, True)
        assert grant not in c.head(link).headers  # Still processing.
        run_ingestion(upload1.json()["job"]["id"])
        full = c.get(link)
        assert full.status_code == 200 and full.content == original and full.headers[grant] == one
        with monkeypatch.context() as record:
            fetch = LocalBlobStore.get
            keys = []

            def checked(store, key):
                keys.append(key)
                return fetch(store, key)

            record.setattr(LocalBlobStore, "get", checked)
            proof = c.head(link)
            assert keys == [sha256(original).hexdigest()]
            assert proof.status_code == 200 and proof.content == b""
            assert proof.headers["content-length"] == str(len(original))
            assert proof.headers[grant] == one
            assert proof.headers["x-source-sha256"] == keys[0]
            assert proof.headers["cache-control"] == "no-store"
            with client(uuid4()) as stranger:
                denied = stranger.head(link)
                assert denied.status_code in (403, 404) and grant not in denied.headers
                assert "x-source-sha256" not in denied.headers
                assert len(keys) == 1
        # No session on a native document or an unknown slot.
        assert grant not in c.head(f"/v1/document-versions/{other}/content").headers
        assert c.head(f"/v1/document-versions/{uuid4()}/content").status_code == 404
        reading = dict(question="负载下响应时间是多少？", version_ids=[one])
        assert submit(c, url, {**reading, "version_ids": [one, other]}).status_code == 409
        n = read_count(ws)
        first = submit(c, url, reading)
        assert first.status_code == 200
        b = first.json()["reading"]
        assert b["guidance"] and not b["references"] and not b["claims"]
        item = url + "/" + b["id"]
        preview = item + "/research/pdf-areas"
        hints = item + "/research/pdf-leads"
        monkeypatch.setattr(cfg, "reading_pdf_leads_enabled", False)
        assert c.get(hints).status_code == 409
        monkeypatch.setattr(cfg, "reading_pdf_leads_enabled", True)
        assert c.get("/v1/runtime-capabilities").json()["reading_pdf_leads"]
        hint = c.get(hints)
        assert hint.status_code == 200 and hint.headers["cache-control"] == "no-store"
        result = hint.json()
        assert result["reading_id"] == b["id"] and result["version_id"] == one
        assert result["source_sha256"] == sha256(original).hexdigest()
        assert result["locations"] == []
        assert c.get(item).json() == first.json()
        assert read_count(ws) == n + 1
        find = item + "/research/pdf-pages"
        page = c.post(find, json=dict(version_id=one, term="17ms"))
        assert page.headers["cache-control"] == "no-store" and page.json()["pages"] == [2]
        query = dict(version_id=one, term="17ms", include_positions=True)
        monkeypatch.setattr(cfg, "reading_pdf_check_enabled", False)
        assert "positions" not in page.json() and c.post(find, json=query).status_code == 409
        monkeypatch.setattr(cfg, "reading_pdf_check_enabled", True)
        assert c.get("/v1/runtime-capabilities").json()["reading_pdf_check"]
        assert c.post(find, json={**query, "include_positions": 1}).status_code == 422
        assert c.post(find, json={**query, "version_id": other}).status_code == 409
        checked_page = c.post(find, json=query)
        assert checked_page.status_code == 200 and checked_page.headers["cache-control"] == "no-store"
        assert checked_page.json()["pages"] == page.json()["pages"]
        here = checked_page.json()["positions"]
        assert here["reading_id"] == b["id"] and here["source_sha256"] == sha256(original).hexdigest()
        assert here["term_sha256"] == sha256(b"17ms").hexdigest()
        assert len(here["lines"]) == 1 and here["lines"][0]["page"] == 2
        assert 0 < here["lines"][0]["centers"][0] < 10000
        with client(uuid4()) as stranger:
            denied = stranger.post(find, json=query)
            assert denied.status_code in (403, 404) and "positions" not in denied.json()
        monkeypatch.setattr(cfg, flag, False)
        assert c.post(find, json=query).status_code == 409
        assert "reading_pdf_check" not in c.get("/v1/runtime-capabilities").json()
        assert c.post(find, json=dict(version_id=one, term="17ms")).json() == page.json()
        monkeypatch.setattr(cfg, flag, True)
        assert c.get(item).json() == first.json() and read_count(ws) == n + 1
        area = dict(
            page=2,
            version_id=one,
            source_sha256=sha256(original).hexdigest(),
            left=420,
            top=1500,
            right=8500,
            bottom=3200,
        )
        assert c.post(preview, json={**area, "left": 9000}).status_code == 422
        for change in ({"source_sha256": "0" * 64}, {"page": 3}, {"version_id": other}):
            assert c.post(preview, json={**area, **change}).status_code == 409
        material = c.post(preview, json=area).json()
        assert not material["originals"] and material["groups"][0]["area"] == area
        op = str(uuid4())
        topic = "/v1/research-topics/" + op
        save = dict(
            kind="pdf_area",
            title="Latency",
            kb_id=str(kb),
            reading_id=b["id"],
            slots=[material["groups"][0]["key"]],
            evidence_digest=material["evidence_digest"],
            area=area,
        )
        pin = dict(operation_id=op, change=save)
        tampered = {**save, "area": {**area, "right": 8700}}
        assert c.put(topic, json={**pin, "change": tampered}).status_code == 409
        assert c.get(topic).status_code == 404
        saved = c.put(topic, json=pin)
        assert saved.status_code == 200 and saved.json()["entries"][0]["updates"] == []
        assert saved.json()["pdf_areas"] and saved.json()["entries"][0]["material"] == material
        edit = dict(
            operation_id=str(uuid4()),
            expected=op,
            change=dict(kind="note", text="My observation only", checked=True),
        )
        current = c.put(topic, json=edit).json()
        assert current["note"]["text"] == edit["change"]["text"]
        assert c.put(topic, json={**edit, "operation_id": str(uuid4())}).status_code == 409
        assert c.put(topic, json=pin).json() == current
        with client(uuid4()) as foreign:
            assert foreign.get(topic).status_code in (403, 404)
            assert foreign.get(hints).status_code in (403, 404)
            assert foreign.post(preview, json=area).status_code in (403, 404)
            assert foreign.post(find, json=dict(version_id=one, term="17")).status_code in (403, 404)
        draft = upload(c, _pages(23), document_id=v1["document_id"])
        assert draft.status_code == 202
        assert c.get(topic).json() == current
        two = draft.json()["version"]["id"]
        run_ingestion(draft.json()["job"]["id"])
        assert c.get(hints).json() == result
        updated = c.get(topic).json()
        row = updated["entries"][0]
        assert row["updates"] == [dict(version_id=one, sequence=1, latest_sequence=2)]
        assert row["material"] == material and updated["note"] == current["note"]
        assert updated["revision_id"] == edit["operation_id"]
        assert c.post(find, json=dict(version_id=two, term="23")).status_code == 409
        assert c.post(find, json=dict(version_id=one, term="23")).json()["pages"] == []
        assert c.get(f"/v1/document-versions/{one}/content").content == original
    monkeypatch.setattr(cfg, flag, False)
    with client(ws) as c:
        assert grant not in c.head(link).headers
        assert submit(c, url, reading).status_code == 409
        assert c.get(hints).status_code == 409
        assert c.post(preview, json=area).status_code == 409
        assert c.get(topic).json() == updated and c.put(topic, json=pin).json() == updated
        assert c.get(item).json() == first.json()
        assert read_count(ws) == n + 1

        monkeypatch.setattr(cfg, flag, True)
        later = submit(c, url, {**reading, "version_ids": [two]}).json()["reading"]
        probe = submit(c, url, dict(question="响应时间是多少 ms？", version_ids=[two])).json()["reading"]
        path = url + "/" + probe["id"] + "/research/pdf-leads"
        count = read_count(ws)
        data = c.get(path).json()
        assert data["source_sha256"] == draft.json()["version"]["source_sha256"]
        assert data["version_id"] == two and data["reading_id"] == probe["id"]
        assert [(x["page"], x["terms"]) for x in data["locations"]] == [(2, ["ms"])]
        assert read_count(ws) == count
        assert c.get(hints).json() == result
        newer = {**area, "version_id": two, "source_sha256": draft.json()["version"]["source_sha256"]}
        source = c.post(url + "/" + later["id"] + "/research/pdf-areas", json=newer).json()
        add = dict(
            operation_id=str(uuid4()),
            expected=updated["revision_id"],
            change=dict(
                kind="pdf_area",
                kb_id=str(kb),
                reading_id=later["id"],
                area=newer,
                slots=[source["groups"][0]["key"]],
                evidence_digest=source["evidence_digest"],
            ),
        )
        included = c.put(topic, json=add).json()
        assert included["changed"] and included["note"] == current["note"]
        assert included["entries"][0]["updates"] == [{**row["updates"][0], "selected_version_id": two}]
        assert not included["entries"][1]["updates"]
        accepted = c.put(
            topic, json={**edit, "operation_id": str(uuid4()), "expected": included["revision_id"]}
        ).json()
        assert not accepted["changed"] and c.get(topic).json() == accepted
        # Keep the primary note independent from this explicit navigation choice.
        ids = [e["id"] for e in included["entries"]]
        remember = dict(
            expected=accepted["revision_id"],
            operation_id=str(uuid4()),
            change=dict(kind="page_comparison", pin_ids=ids),
        )

        def attempt(keys):
            return c.put(topic, json={**remember, "change": dict(kind="page_comparison", pin_ids=keys)})

        assert attempt(ids[:1]).status_code == 422
        assert attempt([ids[0], ids[0]]).status_code == 422
        assert attempt([ids[0], str(uuid4())]).status_code == 409
        assert c.get(topic).json() == accepted
        kept = c.put(topic, json=remember).json()
        assert c.put(topic, json=remember).json() == c.get(topic).json() == kept
        assert kept["page_navigation"]["comparison"] == ids
        assert not kept["changed"] and kept["note"] == accepted["note"]
        assert c.put(topic, json={**remember, "operation_id": str(uuid4())}).status_code == 409
        assert attempt([]).status_code == 409
        drop = dict(
            operation_id=str(uuid4()),
            expected=kept["revision_id"],
            change=dict(kind="remove", pin_id=accepted["entries"][1]["id"]),
        )
        removed = c.put(topic, json=drop).json()
        assert removed["changed"] and removed["entries"] == updated["entries"]
        assert c.get(topic).json() == removed
        assert c.put(topic, json=add).json() == removed
        assert c.put(topic, json=remember).json() == removed
        assert removed["page_navigation"]["interrupted"]
        assert not removed["page_navigation"]["comparison"]
        assert removed["note"] == accepted["note"]
        monkeypatch.setattr(cfg, flag, False)
        assert c.get(topic).json() == removed


def test_pdf_revision_is_a_fenced_choice_even_when_files_are_renamed(workspace, monkeypatch):
    ws, kb, _, other, _ = workspace
    cfg = settings()
    monkeypatch.setattr(cfg, "reading_research_enabled", True)
    monkeypatch.setattr(cfg, "reading_pdf_areas_enabled", True)
    files = f"/v1/knowledge-bases/{kb}/documents"

    def push(c, body, key=None, target=None, **changes):
        params = dict(license="local-review-only", filename="renamed.pdf", ingestion_profile=PAGE_REVIEW)
        return c.post(
            target or files,
            params={**params, **changes},
            content=body,
            headers={"content-type": "application/pdf", "Idempotency-Key": key or str(uuid4())},
        )

    def failed(r, reason):
        assert r.status_code == 409 and r.json()["error"]["code"] == reason

    with client(ws) as c:
        base = _pages(31)
        raw = push(c, base, filename="first.pdf")
        assert raw.status_code == 202
        row = raw.json()["version"]
        target = dict(document_id=row["document_id"], revision_of=row["id"])
        new = _pages(29)
        failed(push(c, new, **target), "pdf_revision_stale")
        run_ingestion(raw.json()["job"]["id"])
        assert c.get("/v1/runtime-capabilities").json()["reading_pdf_revisions"]
        assert push(c, new, revision_of=row["id"]).status_code == 422
        assert push(c, new, ingestion_profile="local-review-pdf-v1", **target).status_code == 422
        failed(push(c, base, **target), "pdf_revision_unchanged")
        docs = c.get(files).json()
        word = next(d for d in docs if d["active_version_id"] == other)
        failed(push(c, new, revision_of=other, document_id=word["id"]), "pdf_revision_ineligible")
        failed(push(c, new, revision_of=other, document_id=row["document_id"]), "pdf_revision_stale")
        second, _ = catalog.create_kb(ws, schemas.KnowledgeBaseCreate(name="Unrelated"), str(uuid4()))
        assert push(c, new, target=f"/v1/knowledge-bases/{second.id}/documents", **target).status_code == 404
        with client(uuid4()) as wrong:
            assert push(wrong, new, **target).status_code in (403, 404)

        # A terminal import failure leaves the previous edition readable.
        bad = push(c, b"%PDF-1.4\nmalformed fixture\n", **target)
        assert bad.status_code == 202
        run_ingestion(bad.json()["job"]["id"])
        old = next(d for d in c.get(files).json() if d["id"] == row["document_id"])
        assert old["active_version_id"] == row["id"]
        assert {x["version"]["status"] for x in old["versions"]} == {"READY", "FAILED_FINAL"}

        # Race two uploads on a running service, not two migration startups.
        barrier = Barrier(2)

        def race(key):
            barrier.wait(timeout=10)
            return key, push(c, new, key=key, **target)

        with ThreadPoolExecutor(max_workers=2) as pool:
            records = list(pool.map(race, [str(uuid4()), str(uuid4())]))
        granted, denied = sorted(records, key=lambda x: x[1].status_code)
        key, response = granted
        assert response.status_code == 202
        failed(denied[1], "pdf_revision_pending")
        receipt = response.json()
        assert push(c, new, key=key, **target).json() == receipt
        failed(push(c, new, key=key, document_id=row["document_id"]), "idempotency_conflict")
        run_ingestion(receipt["job"]["id"])
        latest = push(c, new, key=key, **target).json()
        assert latest["version"]["id"] == receipt["version"]["id"]
        assert latest["version"]["sequence"] == 3
        assert latest["version"]["status"] == "READY"
        failed(push(c, new, **target), "pdf_revision_stale")
        item = next(d for d in c.get(files).json() if d["id"] == row["document_id"])
        assert len(item["versions"]) == 3
        assert item["active_version_id"] == latest["version"]["id"]
        assert c.get(f"/v1/document-versions/{row['id']}/content").content == base
        monkeypatch.setattr(cfg, "reading_research_enabled", False)
        assert "reading_pdf_revisions" not in c.get("/v1/runtime-capabilities").json()
        failed(
            push(c, base, revision_of=item["active_version_id"], document_id=item["id"]), "pdf_area_disabled"
        )


def test_area_proof_is_scoped_to_a_reading_and_a_single_view(workspace, monkeypatch):
    ws, kb, url, _, _ = workspace
    cfg = settings()
    for flag in ("reading_research_enabled", "reading_pdf_areas_enabled", "reading_topic_evolution_enabled"):
        monkeypatch.setattr(cfg, flag, True)
    raw = _pages(29)
    file_hash = sha256(raw).hexdigest()
    with client(ws) as c:
        doc = c.post(
            f"/v1/knowledge-bases/{kb}/documents",
            params=dict(license="local-review-only", filename="report.pdf", ingestion_profile=PAGE_REVIEW),
            content=raw,
            headers={"content-type": "application/pdf", "Idempotency-Key": str(uuid4())},
        ).json()
        run_ingestion(doc["job"]["id"])
        vid = doc["version"]["id"]

        def ask(question):
            return submit(c, url, dict(question=question, version_ids=[vid])).json()["reading"]["id"]

        a, b = ask("What was measured?"), ask("Which unit was used?")
        topic_id = str(uuid4())
        topic = "/v1/research-topics/" + topic_id
        previous = None
        materials = []
        for turn, page in [(a, 2), (b, 2), (a, 1)]:
            area = dict(
                page=page, version_id=vid, source_sha256=file_hash, left=0, top=0, right=10000, bottom=10000
            )
            view = c.post(f"{url}/{turn}/research/pdf-areas", json=area).json()
            materials.append(view)
            change = dict(
                kind="pdf_area",
                kb_id=str(kb),
                reading_id=turn,
                area=area,
                slots=[view["groups"][0]["key"]],
                evidence_digest=view["evidence_digest"],
            )
            if not previous:
                change["title"] = "Compare conditions"
            op = topic_id if not previous else str(uuid4())
            save = dict(operation_id=op, expected=previous, change=change)
            saved = c.put(topic, json=save)
            assert saved.status_code == 200
            previous = op
        assert [x["material"] for x in saved.json()["entries"]] == materials
        fetch = pdf_areas._load_blob
        reads = []

        def counted(key):
            reads.append(key)
            return fetch(key)

        monkeypatch.setattr(pdf_areas, "_load_blob", counted)
        for i in range(1, 3):
            assert c.get(topic).json() == saved.json()
            assert reads == [file_hash] * (2 * i)
        with client(uuid4()) as stranger:
            assert stranger.get(topic).status_code in (403, 404)
            assert reads == [file_hash] * 4

        # A corrupted later selection must still fail even if the outer row
        # digest is valid. Use a detached copy, never rewrite stored history.
        with transaction() as db:
            row = db.get(api.Revision, UUID(previous))
            db.expunge(row)
            payload = row.payload
            for patch in (
                {"reading_hash": "0" * 64},
                {"evidence_hash": "0" * 64},
                {"slots": ["wrong"]},
                {"kb_id": str(uuid4())},
                {"reading_id": b},
                {"roles": [{"label": "unseen", "kind": "metric"}]},
            ):
                row.payload = deepcopy(payload)
                row.payload["pins"][-1].update(patch)
                row.digest = api.digest(row)
                with pytest.raises(HTTPException) as invalid:
                    api._view(db, ws, row, api.ProjectionCache())
                assert invalid.value.status_code in (404, 409)

        # The pre-edit check cannot authorize the subsequent commit.
        reads.clear()

        def disappear(key):
            if len(reads) == 2:
                raise HTTPException(409, "pdf_area_source_changed")
            return counted(key)

        edit = dict(
            operation_id=str(uuid4()),
            expected=previous,
            change=dict(kind="note", text="Timing", checked=True),
        )
        with monkeypatch.context() as ctx:
            ctx.setattr(pdf_areas, "_load_blob", disappear)
            failed = c.put(topic, json=edit)
            assert failed.status_code == 409
            assert failed.json()["error"]["code"] == "pdf_area_source_changed"
        assert c.get(topic).json() == saved.json()
        accepted = c.put(topic, json=edit)
        assert accepted.status_code == 200
        assert c.put(topic, json=edit).json() == accepted.json()


def test_one_deliberate_pair_is_all_or_nothing_and_reopens_after_rollback(workspace, monkeypatch):
    ws, kb, url, other, _ = workspace
    cfg = settings()
    monkeypatch.setattr(cfg, "reading_research_enabled", True)
    monkeypatch.setattr(cfg, "reading_pdf_areas_enabled", True)
    flag = "reading_pdf_pairs_enabled"
    monkeypatch.setattr(cfg, flag, False)
    question = "Can these two timing measurements be compared?"
    with client(ws) as c:

        def file(n):
            body = _pages(n)
            uploaded = c.post(
                f"/v1/knowledge-bases/{kb}/documents",
                params=dict(
                    license="local-review-only", filename=f"timing-{n}.pdf", ingestion_profile=PAGE_REVIEW
                ),
                content=body,
                headers={"content-type": "application/pdf", "Idempotency-Key": str(uuid4())},
            )
            assert uploaded.status_code == 202
            run_ingestion(uploaded.json()["job"]["id"])
            return dict(
                version_id=uploaded.json()["version"]["id"],
                page=2,
                source_sha256=sha256(body).hexdigest(),
                left=1100,
                right=5100,
                top=510,
                bottom=5600,
            )

        first, second = file(35), file(74)
        op = str(uuid4())
        path = "/v1/research-topics/" + op
        change = dict(
            kind="pdf_pair",
            kb_id=str(kb),
            question=question,
            areas=[first, second],
            title="Original times",
            note="Different loads. Check before comparing.",
        )
        data = dict(operation_id=op, change=change)
        n = read_count(ws)
        assert "reading_pdf_pairs" not in c.get("/v1/runtime-capabilities").json()
        assert c.put(path, json=data).status_code == 409
        monkeypatch.setattr(cfg, flag, True)
        assert c.get("/v1/runtime-capabilities").json()["reading_pdf_pairs"]
        with client(uuid4()) as stranger:
            assert stranger.put(path, json=data).status_code == 404
        # The ordinary reading still accepts only one original.
        assert (
            submit(
                c, url, dict(question=question, version_ids=[a["version_id"] for a in change["areas"]])
            ).status_code
            == 409
        )
        for bad in ([first], [first, first], [first, second, first], [first, dict(second, bottom=510)]):
            assert c.put(path, json=dict(data, change=dict(change, areas=bad))).status_code == 422
        for bad, status in [
            ({"version_id": str(uuid4())}, 404),
            ({"source_sha256": "a" * 64}, 409),
            ({"page": 3}, 409),
            ({"version_id": str(other)}, 409),
        ]:
            assert (
                c.put(
                    path, json=dict(data, change=dict(change, areas=[first, dict(second, **bad)]))
                ).status_code
                == status
            )
            assert read_count(ws) == n
        # Fail the second source at the final rebuild after both inserts have flushed.
        restore = pdf_areas.restore_many
        second_reads = []

        def unavailable(b, bound, areas):
            if areas[0].version_id == UUID(second["version_id"]):
                second_reads.append(1)
                if len(second_reads) == 2:
                    raise HTTPException(409, "pdf_area_source_changed")
            return restore(b, bound, areas)

        with monkeypatch.context() as m:
            m.setattr(pdf_areas, "restore_many", unavailable)
            assert c.put(path, json=data).status_code == 409
            assert len(second_reads) == 2
        assert read_count(ws) == n and c.get(path).status_code == 404

        gate = Barrier(2)

        # Concurrent requests against one service that has completed startup.
        def execute(_):
            gate.wait(timeout=20)
            response = c.put(path, json=data)
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            return response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            created, replay = pool.map(execute, range(2))
        assert created == replay == c.get(path).json()
        assert created["revision_id"] == created["topic_id"] == op and created["pins"] == 2
        assert created["note"]["text"] == change["note"] and not created["note"]["checked"]
        ids = [entry["id"] for entry in created["entries"]]
        assert ids == created["page_navigation"]["comparison"] == created["note"]["basis"]
        assert [x["number"] for x in created["page_navigation"]["labels"]] == [1, 2]
        assert len({entry["material"]["reading_id"] for entry in created["entries"]}) == 2
        for area, entry in zip(change["areas"], created["entries"], strict=True):
            item = entry["material"]
            assert item["question"] == question and item["groups"][0]["area"] == area
            origin = c.get(url + "/" + item["reading_id"]).json()["reading"]
            assert (
                len(origin["documents"]) == 1
                and origin["documents"][0]["source"]["version_id"] == area["version_id"]
            )
            assert not origin["references"] and origin["request"]["question"] == question
        assert read_count(ws) == n + 2
        assert c.put(path, json=dict(data, change=dict(change, title="Altered title"))).status_code == 409
        with client(uuid4()) as stranger:
            assert stranger.get(path).status_code == 404
            assert stranger.put(path, json=data).status_code in {404, 409}
        # A second start cannot replace the current topic. Existing read and edit paths
        # can still open, edit and remove marks with new paired writes disabled.
        assert c.put(path, json=dict(data, operation_id=str(uuid4()), expected=op)).status_code == 409
        monkeypatch.setattr(cfg, flag, False)
        assert c.get(path).json() == created
        assert c.put(path, json=data).json() == created
        remove = dict(kind="remove", pin_id=ids[1])
        response = c.put(path, json=dict(operation_id=str(uuid4()), expected=op, change=remove))
        assert response.status_code == 200
        one = response.json()
        assert one["changed"] and one["pins"] == 1 and one["page_navigation"]["interrupted"]
        assert not one["page_navigation"]["comparison"]
        assert c.put(path, json=data).json() == one and read_count(ws) == n + 2


def test_local_arithmetic_requires_pdf_research_only(workspace, monkeypatch):
    cfg = settings()
    monkeypatch.setattr(cfg, "reading_pdf_pairs_enabled", False)
    monkeypatch.setattr(cfg, "reading_pdf_spreads_enabled", False)
    key = "reading_pdf_arithmetic"
    with client(workspace[0]) as c:
        for feature, pages, research in [
            (False, True, True),
            (True, False, True),
            (True, True, False),
            (True, True, True),
        ]:
            monkeypatch.setattr(cfg, "reading_research_enabled", research)
            monkeypatch.setattr(cfg, "reading_pdf_areas_enabled", pages)
            monkeypatch.setattr(cfg, key + "_enabled", feature)
            flags = c.get("/v1/runtime-capabilities").json()
            if feature and pages and research:
                assert flags[key] is True
            else:
                assert key not in flags


def test_two_places_on_one_original_commit_once_and_can_use_the_current_reading(workspace, monkeypatch):
    ws, kb, url, _, _ = workspace
    cfg = settings()
    monkeypatch.setattr(cfg, "reading_research_enabled", True)
    monkeypatch.setattr(cfg, "reading_pdf_areas_enabled", True)
    monkeypatch.setattr(cfg, "reading_pdf_pairs_enabled", True)
    flag = "reading_pdf_spreads_enabled"
    monkeypatch.setattr(cfg, flag, False)
    body = _pages(9)
    with client(ws) as c:
        upload = c.post(
            f"/v1/knowledge-bases/{kb}/documents",
            params=dict(license="local-review-only", filename="study.pdf", ingestion_profile=PAGE_REVIEW),
            content=body,
            headers={"content-type": "application/pdf", "Idempotency-Key": str(uuid4())},
        )
        assert upload.status_code == 202
        run_ingestion(upload.json()["job"]["id"])
        version = upload.json()["version"]["id"]
        first = dict(
            version_id=version,
            source_sha256=sha256(body).hexdigest(),
            page=1,
            left=990,
            top=1010,
            right=8010,
            bottom=3010,
        )
        second = dict(first, page=2)
        question = "Are the two loads equal?"
        op = str(uuid4())
        change = dict(
            kind="pdf_spread",
            kb_id=str(kb),
            question=question,
            areas=[first, second],
            title="Measured delays",
            note="Missing load on the first page.",
        )
        path = "/v1/research-topics/" + op
        data = dict(operation_id=op, change=change)
        capabilities = "/v1/runtime-capabilities"
        n = read_count(ws)
        assert "reading_pdf_spreads" not in c.get(capabilities).json()
        assert c.put(path, json=data).status_code == 409
        monkeypatch.setattr(cfg, flag, True)
        with monkeypatch.context() as m:
            m.setattr(cfg, "reading_pdf_pairs_enabled", False)
            assert "reading_pdf_spreads" not in c.get(capabilities).json()
            assert c.put(path, json=data).status_code == 409
        assert c.get(capabilities).json()["reading_pdf_spreads"]
        with client(uuid4()) as stranger:
            assert stranger.put(path, json=data).status_code == 404
        for bad in [
            dict(kind="pdf_pair"),
            dict(areas=[first]),
            dict(areas=[first, first]),
            dict(areas=[first, second, second]),
            dict(areas=[first, dict(second, version_id=str(uuid4()))]),
            dict(areas=[first, dict(second, source_sha256="a" * 64)]),
        ]:
            assert c.put(path, json=dict(data, change={**change, **bad})).status_code == 422
        for areas in (
            [first, dict(second, page=3)],
            [dict(first, source_sha256="a" * 64), dict(second, source_sha256="a" * 64)],
        ):
            assert c.put(path, json=dict(data, change=dict(change, areas=areas))).status_code == 409
        assert read_count(ws) == n
        # Both areas are rebuilt twice in total: prepare, then verify the final view.
        batches = []
        restore = pdf_areas.restore_many

        def fail_on_recheck(*args):
            batches.append([a.page for a in args[2]])
            if len(batches) == 2:
                raise HTTPException(409, "pdf_area_source_changed")
            return restore(*args)

        with monkeypatch.context() as m:
            m.setattr(pdf_areas, "restore_many", fail_on_recheck)
            assert c.put(path, json=data).status_code == 409
            assert batches == [[1, 2], [1, 2]]
        assert c.get(path).status_code == 404 and read_count(ws) == n
        gate = Barrier(2)

        def send(_):
            gate.wait(timeout=20)
            response = c.put(path, json=data)
            assert response.status_code == 200
            return response.json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.map(send, range(2))
        assert one == two == c.get(path).json()
        assert read_count(ws) == n + 1
        entries = one["entries"]
        (turn,) = {e["material"]["reading_id"] for e in entries}
        assert one["note"]["basis"] == one["page_navigation"]["comparison"] == [e["id"] for e in entries]
        assert not one["note"]["checked"] and one["note"]["text"] == change["note"]
        assert [e["material"]["groups"][0]["area"] for e in entries] == [first, second]
        assert c.put(path, json=dict(data, change=dict(change, reading_id=turn))).status_code == 409
        # An explicit existing question can start a second comparison, without
        # appending a reading, changing the question, or reviving a removed mark.
        next_id = str(uuid4())
        next_path = "/v1/research-topics/" + next_id
        new = dict(change, reading_id=turn, areas=[first, dict(first, left=2000)], note=None)
        for bad in [dict(question="A different question"), dict(reading_id=str(uuid4()))]:
            r = c.put(next_path, json=dict(operation_id=next_id, change={**new, **bad}))
            assert r.status_code in (404, 409)
        with client(uuid4()) as stranger:
            assert stranger.put(next_path, json=dict(operation_id=next_id, change=new)).status_code == 404
        ok = c.put(next_path, json=dict(operation_id=next_id, change=new))
        assert ok.status_code == 200
        assert [e["material"]["reading_id"] for e in ok.json()["entries"]] == [turn, turn]
        assert len(set(ok.json()["page_navigation"]["comparison"])) == 2
        assert ok.json().get("note") is None
        monkeypatch.setattr(cfg, flag, False)
        assert c.get(path).json() == c.put(path, json=data).json() == one
        removed = c.put(
            path,
            json=dict(
                operation_id=str(uuid4()), expected=op, change=dict(kind="remove", pin_id=entries[1]["id"])
            ),
        )
        assert removed.status_code == 200 and removed.json()["page_navigation"]["interrupted"]
        assert c.put(path, json=data).json() == removed.json()
        assert read_count(ws) == n + 1
