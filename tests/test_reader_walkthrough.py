"""The walkthrough exports only deterministic example sources."""

from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest

from scripts.reader_walkthrough import counters, editions, field_test, meeting, proposals, stations, write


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


def test_handbook_has_two_editions_and_a_real_table(tmp_path):
    target = tmp_path / "history"
    with pytest.raises(ValueError):
        write(target, reasons=True, versions=True)
    write(target, versions=True)
    with pytest.raises(FileExistsError):
        write(target, versions=True)
    assert {f.relative_to(target).as_posix(): f.read_bytes() for f in target.rglob("*.docx")} == editions()

    def document(file):
        with ZipFile(target / file) as package:
            assert package.testzip() is None
            return ElementTree.fromstring(package.read("word/document.xml"))

    first = "".join(document("v1/云岭观测夜手册.docx").itertext())
    second = "".join(document("v2/云岭观测夜手册.docx").itertext())
    assert "18 时 30 分到东门" in first and "西门" not in first
    assert "19 时 15 分到西门" in second and "东门" not in second
    table = document("值班器材表.docx").findall(".//{*}tr")
    assert [["".join(cell.itertext()) for cell in row.findall("./{*}tc")] for row in table] == [
        ["观测台", "备用电池", "脚架"],
        ["南台", "0", "2"],
        ["北台", "6", "3"],
    ]


def test_counter_proposals_have_different_meanings_of_since(tmp_path):
    files = counters()
    assert set(files) == {"海湾书店 · 图书节.docx", "星河书园 · 图书节.docx"}
    target = tmp_path / "counters"
    with pytest.raises(ValueError, match="single walkthrough"):
        write(target, scope=True, reasons=True)
    write(target, scope=True)
    for name, data in files.items():
        assert (target / name).read_bytes() == data
        with ZipFile(BytesIO(data)) as document:
            text = "".join(ElementTree.fromstring(document.read("word/document.xml")).itertext())
        assert "提交方：" + name.split()[0] in text
        assert text.count("since") == text.count("Proposal 1:") == 1
        phrase = "one desk cannot" if name.startswith("海湾") else "this month began"
        assert "since " + phrase in text


def test_reproducible_study_example_keeps_the_unmeasured_conditions(tmp_path):
    target = tmp_path / "study"
    write(target, study=True)
    assert {f.name: f.read_bytes() for f in target.iterdir()} == field_test()
    with ZipFile(next(target.iterdir())) as z:
        parsed = ElementTree.fromstring(z.read("word/document.xml"))
    lines = ["".join(p.itertext()) for p in parsed.findall(".//{*}p")]
    assert "白天" in lines[-2]
    assert "Pine" in lines[-1] and "低于 Reed" in lines[-1] and "没有测量" in lines[-1]
    with pytest.raises(ValueError):
        write(tmp_path / "mixed", study=True, scope=True)


def test_register_walkthrough_separates_the_paper_from_an_approval_with_exceptions(tmp_path):
    from scripts.reader_walkthrough import proceedings

    target = tmp_path / "register"
    with pytest.raises(ValueError):
        write(target, register=True, study=True)
    write(target, register=True)
    with pytest.raises(FileExistsError):
        write(target, register=True)
    data = {file.name: file.read_bytes() for file in target.iterdir()}
    assert data == proceedings() and len(data) == 2
    paragraphs = {}
    for name, content in data.items():
        with ZipFile(BytesIO(content)) as archive:
            assert archive.testzip() is None
            tree = ElementTree.fromstring(archive.read("word/document.xml"))
            paragraphs[name] = ["".join(row.itertext()) for row in tree.findall(".//{*}p")]
            assert "场景与数据均为虚构" in paragraphs[name][1]
    paper = paragraphs["北岸书库-试点提案.docx"]
    minutes = paragraphs["数字化工作组-18会议纪要.docx"]
    assert "NZ-2403" in paper[0] and any("保留三年" in p for p in paper)
    assert not any("三年" in m for m in minutes)
    approval = next(i for i, t in enumerate(minutes) if "通过 NZ-2403" in t)
    assert "仅限" in minutes[approval]
    assert "照片不在" in minutes[approval + 1] and "待经费" in minutes[approval + 2]
    assert any("NZ-2403" in t and "北岸书库" in t for t in minutes)
