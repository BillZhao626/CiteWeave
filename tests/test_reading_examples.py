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
