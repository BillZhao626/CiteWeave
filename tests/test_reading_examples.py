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
