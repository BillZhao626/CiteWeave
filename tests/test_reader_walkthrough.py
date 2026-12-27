"""The walkthrough exports only deterministic example sources."""

from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from scripts.reader_walkthrough import meeting, proposals, stations, write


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


def test_meeting_example_keeps_one_exception_and_the_unrelated_neighbour_separate(tmp_path):
    target = tmp_path / "conditions"
    write(target, conditions=True)
    with pytest.raises(FileExistsError):
        write(target, conditions=True)
    (only,) = target.iterdir()
    assert {only.name: only.read_bytes()} == meeting()
    with ZipFile(only) as archive:
        assert archive.testzip() is None
        tree = ElementTree.fromstring(archive.read("word/document.xml"))
        paragraphs = ["".join(row.itertext()) for row in tree.findall(".//{*}p")]
        assert "场景与数据均为虚构" in paragraphs[1]
        assert "except for school groups" in paragraphs[-4]
        assert "weekdays only" in paragraphs[-2]
        assert "Food" in paragraphs[-1]


def test_station_walkthrough_contains_native_numbering_and_no_written_list_prefixes(tmp_path):
    target = tmp_path / "stations"
    with pytest.raises(ValueError):
        write(target, conditions=True, reasons=True)
    assert not target.exists()
    write(target, reasons=True)
    files = {p.name: p.read_bytes() for p in target.iterdir()}
    assert files == stations() and len(files) == 2
    for data in files.values():
        with ZipFile(BytesIO(data)) as archive:
            assert archive.testzip() is None
            root = ElementTree.fromstring(archive.read("word/document.xml"))
            assert len(root.findall(".//{*}numPr")) == 2
            assert "场景与数据均为虚构" in "".join(root.itertext())
            items = [p for p in root.findall(".//{*}p") if p.find(".//{*}numPr") is not None]
            assert all(not "".join(p.itertext())[0].isdigit() for p in items)
            numbering = ElementTree.fromstring(archive.read("word/numbering.xml"))
            assert len(numbering.findall(".//{*}num")) == 1
            assert b"numbering.xml" in archive.read("word/_rels/document.xml.rels")
            assert b"/word/numbering.xml" in archive.read("[Content_Types].xml")
