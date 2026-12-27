"""The walkthrough exports only deterministic example sources."""

from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from scripts.reader_walkthrough import proposals, write


def test_walkthrough_uses_original_docx_and_refuses_to_replace_a_directory(tmp_path):
    target = tmp_path / "proposals"
    expected = proposals()
    assert len(expected) == 3
    write(target)
    with pytest.raises(FileExistsError):
        write(target)
    assert {file.name: file.read_bytes() for file in target.iterdir()} == expected
    for name, data in expected.items():
        assert name.endswith(".docx")
        with ZipFile(BytesIO(data)) as archive:
            assert archive.testzip() is None
            assert set(archive.namelist()) == {
                "[Content_Types].xml",
                "_rels/.rels",
                "word/_rels/document.xml.rels",
                "word/document.xml",
                "word/styles.xml",
            }
            text = "".join(ElementTree.fromstring(archive.read("word/document.xml")).itertext())
            assert "场景与数据均为虚构" in text and "提交方：" in text and "建议：" in text
