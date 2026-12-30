"""Original PDFs through real, isolated ingestion and HTTP research mutations."""

from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from reportlab.pdfgen import canvas
from test_reading_integration import client, read_count, submit
from test_reading_integration import pytestmark as pytestmark
from test_reading_integration import workspace as workspace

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
        run_ingestion(upload1.json()["job"]["id"])
        reading = dict(question="负载下响应时间是多少？", version_ids=[one])
        assert submit(c, url, {**reading, "version_ids": [one, other]}).status_code == 409
        n = read_count(ws)
        first = submit(c, url, reading)
        assert first.status_code == 200
        b = first.json()["reading"]
        assert b["guidance"] and not b["references"] and not b["claims"]
        item = url + "/" + b["id"]
        preview = item + "/research/pdf-areas"
        find = item + "/research/pdf-pages"
        page = c.post(find, json=dict(version_id=one, term="17ms"))
        assert page.headers["cache-control"] == "no-store" and page.json()["pages"] == [2]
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
            assert foreign.post(preview, json=area).status_code in (403, 404)
            assert foreign.post(find, json=dict(version_id=one, term="17")).status_code in (403, 404)
        draft = upload(c, _pages(23), document_id=v1["document_id"])
        assert draft.status_code == 202
        assert c.get(topic).json() == current
        two = draft.json()["version"]["id"]
        run_ingestion(draft.json()["job"]["id"])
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
        assert submit(c, url, reading).status_code == 409
        assert c.post(preview, json=area).status_code == 409
        assert c.get(topic).json() == updated and c.put(topic, json=pin).json() == updated
        assert c.get(item).json() == first.json()
        assert read_count(ws) == n + 1
