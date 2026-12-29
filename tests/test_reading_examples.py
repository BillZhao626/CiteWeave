"""The trial documents go through the ordinary local upload and parser."""

from base64 import b64decode
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

from fastapi.testclient import TestClient

from citeweave.api import create_app
from citeweave.briefing.examples import originals
from citeweave.evidence import Scope
from citeweave.office_parsing import parse_office


def test_original_example_catalog_has_no_workspace_dependency_or_answers(tmp_path):
    token = "synthetic-document-reader-unit-example"
    # Isolate the read-only HTTP contract from database startup migrations.
    with closing(TestClient(create_app(token, uuid4()))) as c:
        assert c.get("/v1/reading-examples").status_code == 401
        response = c.get("/v1/reading-examples", headers={"Authorization": "Bearer " + token})
        assert response.status_code == 200
        docs = response.json()
    originals.cache_clear()
    assert len(docs) == len({v["filename"] for v in docs}) == 2
    assert [d.model_dump(mode="json") for d in originals()] == docs
    for ix, sample in enumerate(docs):
        assert set(sample) == {"filename", "content_base64", "source_sha256"}
        data = b64decode(sample["content_base64"], validate=True)
        assert sha256(data).hexdigest() == sample["source_sha256"]
        with ZipFile(BytesIO(data)) as z:
            assert z.testzip() is None
            assert all(b'TargetMode="External"' not in z.read(x) for x in z.namelist())
            assert all(i.create_system == 0 for i in z.infolist())
        target = tmp_path / sample["filename"]
        target.write_bytes(data)
        parsed = parse_office(target, Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()), "DOCX")
        assert len(parsed.blocks) == 14
        assert "虚构" in parsed.blocks[1].text
        assert ("10 时至 16 时" if ix == 0 else "9 时至 18 时") in parsed.blocks[4].text
        assert not parsed.gaps


def test_project_collection_is_opt_in_and_delivers_only_ordinary_originals():
    token = "synthetic-document-reader-project-example"
    with closing(TestClient(create_app(token, uuid4()))) as c:
        endpoint = "/v1/reading-examples"
        c.headers["Authorization"] = "Bearer " + token
        pair = c.get(endpoint).json()
        assert c.get(endpoint + "?collection=unlisted").status_code == 422
        rows = c.get(endpoint + "?collection=project").json()
        assert len(rows) == 4
        assert len({item["source_sha256"] for item in rows + pair}) == 6
        assert len({item["filename"] for item in rows + pair}) == 6
        originals.cache_clear()
        assert rows == [d.model_dump(mode="json") for d in originals("project")]
        assert c.get(endpoint).json() == pair
        for entry in rows:
            data = b64decode(entry["content_base64"], validate=True)
            assert sha256(data).hexdigest() == entry["source_sha256"]
            assert set(entry) == {"filename", "content_base64", "source_sha256"}
            with ZipFile(BytesIO(data)) as z:
                assert z.testzip() is None
                assert all(b'TargetMode="External"' not in z.read(x) for x in z.namelist())
                assert "原创演示资料" in z.read("word/document.xml").decode("utf-8")


def test_three_proposals_use_unmodified_word_ingest_and_no_inferred_roles(tmp_path):
    token = uuid4().hex
    with closing(TestClient(create_app(token, uuid4()))) as c:
        path = "/v1/reading-examples?collection=forum"
        assert c.get(path).status_code == 401
        c.headers["Authorization"] = "Bearer " + token
        response = c.get(path)
        assert response.status_code == 200
        rows = response.json()
        assert len(rows) == 3
        all_files = [f for name in ("library", "project", "forum") for f in originals(name)]
        assert len({file.source_sha256 for file in all_files}) == 9
        assert len({file.filename for file in all_files}) == 9
        originals.cache_clear()
        assert rows == c.get(path).json()
        bylines = set()
        for entry in rows:
            assert set(entry) == {"filename", "content_base64", "source_sha256"}
            data = b64decode(entry["content_base64"], validate=True)
            assert sha256(data).hexdigest() == entry["source_sha256"]
            with ZipFile(BytesIO(data)) as z:
                assert z.testzip() is None
                assert all(b'TargetMode="External"' not in z.read(name) for name in z.namelist())
            doc = tmp_path / entry["filename"]
            doc.write_bytes(data)
            body = parse_office(doc, Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()), "DOCX")
            assert not body.gaps and len(body.blocks) == 8
            assert "虚构" in body.blocks[1].text
            assert body.blocks[2].text.startswith("提交方：")
            bylines.add(body.blocks[2].text)
        assert len(bylines) == 3


def test_field_trial_delivers_readable_originals_without_granting_a_capability(tmp_path, monkeypatch):
    from citeweave.settings import settings

    token = uuid4().hex
    features = [
        "reading_section_guides_enabled",
        "reading_question_guides_enabled",
        "reading_linked_followups_enabled",
        "reading_scoped_guides_enabled",
    ]
    with closing(TestClient(create_app(token, uuid4()))) as c:
        endpoint = "/v1/reading-examples?collection="
        assert c.get(endpoint + "reports").status_code == 401
        assert c.get(endpoint + "briefing").status_code == 401
        c.headers["Authorization"] = "Bearer " + token
        known = {d.source_sha256 for n in ("library", "project", "forum") for d in originals(n)}
        assert len(known) == 9
        for name in ("reports", "positions"):
            docs = c.get(endpoint + name).json()
            assert len(docs) == 2
            for entry in docs:
                assert set(entry) == {"filename", "content_base64", "source_sha256"}
                data = b64decode(entry["content_base64"], validate=True)
                assert sha256(data).hexdigest() == entry["source_sha256"] not in known
                known.add(entry["source_sha256"])
                with ZipFile(BytesIO(data)) as z:
                    assert z.testzip() is None
                    assert all(b'TargetMode="External"' not in z.read(item) for item in z.namelist())
                file_path = tmp_path / entry["filename"]
                assert file_path.parent == tmp_path and not file_path.exists()
                file_path.write_bytes(data)
                body = parse_office(
                    file_path, Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()), "DOCX"
                )
                assert not body.gaps
                assert "虚构" in body.blocks[1].text
                assert [b.text.split(":")[0] for b in body.blocks[2:4]] == ["Source", "Title"]
            originals.cache_clear()
            assert docs == c.get(endpoint + name).json()
        packet = c.get(endpoint + "briefing")
        assert packet.status_code == 200
        assert packet.json() == c.get(endpoint + "reports").json() + c.get(endpoint + "positions").json()
        for flag in features:
            monkeypatch.setattr(settings(), flag, True)
        path = "/v1/runtime-capabilities"
        assert c.get(path).json()["reading_scoped_guides"]
        for flag in features:
            monkeypatch.setattr(settings(), flag, False)
            assert not c.get(path).json()["reading_scoped_guides"]
            monkeypatch.setattr(settings(), flag, True)


def test_field_notes_are_ordinary_uploads_with_reordered_values_and_different_conditions(tmp_path):
    token = uuid4().hex
    with closing(TestClient(create_app(token, uuid4()))) as c:
        url = "/v1/reading-examples?collection=field"
        assert c.get(url).status_code == 401
        c.headers["Authorization"] = "Bearer " + token
        notes = c.get(url).json()
        originals.cache_clear()
        assert c.get(url).json() == notes
    assert len(notes) == 2
    seen = {item.source_sha256 for item in originals("briefing")}
    records = []
    for note in notes:
        assert set(note) == {"filename", "content_base64", "source_sha256"}
        data = b64decode(note["content_base64"], validate=True)
        assert sha256(data).hexdigest() == note["source_sha256"] not in seen
        seen.add(note["source_sha256"])
        with ZipFile(BytesIO(data)) as z:
            assert z.testzip() is None
            assert all(b'TargetMode="External"' not in z.read(item) for item in z.namelist())
        file = tmp_path / note["filename"]
        assert file.parent == tmp_path and not file.exists()
        file.write_bytes(data)
        body = parse_office(file, Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4()), "DOCX")
        assert not body.gaps and "虚构" in body.blocks[1].text
        cells = [block.text for block in body.blocks if "/tbl[" in block.block_id]
        assert len(cells) == 21 and cells[:3] == ["场测项目", "早班", "晚班"]
        records.append({cells[n]: cells[n + 1 : n + 3] for n in range(3, len(cells), 3)})
    a, b = records
    assert a.keys() == b.keys() and list(a) != list(b)
    assert a["门状态"] == ["开启", "关闭"] and b["门状态"] == ["关闭", "关闭"]
    assert a["送达率 (%)"] == ["97.6", "95.4"] and b["送达率 (%)"] == ["94.0", "94.6"]
    assert a["P95 时延 (ms)"] == ["214", "235"] and b["P95 时延 (ms)"] == ["146", "150"]
