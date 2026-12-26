"""Literal UTF-8 files, synthetic only. No Word, PDF or external links required."""

from copy import deepcopy
from dataclasses import replace
from uuid import uuid4

import pytest

from citeweave.document_profiles import (
    document_profile,
    local_processing_only,
    native_office,
    native_source,
    source_mime,
    structural,
    validate_profile,
)
from citeweave.evidence import Scope
from citeweave.office_structure import parse_office_structure, validate_native_draft
from citeweave.source_policy import external_model_allowed
from citeweave.text_lines import TextLimits, check_text, lines, parse_text, verify_lines


def parse(raw, profile="markdown-lines-v1"):
    scope = Scope(workspace_id=uuid4(), kb_id=uuid4(), revision_id=uuid4())
    p = document_profile(profile)
    result = parse_text(raw, scope, p)
    draft = parse_office_structure(result, p)
    content = [b.model_dump(mode="json") for b in result.blocks]
    root = draft["nodes"][0]["details"]
    verify_lines(raw, p, content, root)
    validate_native_draft(draft)
    return p, content, root, draft


@pytest.mark.parametrize(
    "name,mime", [("text-lines-v1", "text/plain"), ("markdown-lines-v1", "text/markdown")]
)
def test_profile_is_structural_and_strictly_local(name, mime):
    p = document_profile(name)
    assert validate_profile(p) == p and local_processing_only(p)
    assert native_source(p) and not native_office(p) and structural(p)
    assert source_mime(p) == mime and not external_model_allowed(p)
    missing = {"document_profile": name}
    assert not external_model_allowed(missing)
    missing["provider_outbound"] = True
    assert not external_model_allowed(missing)
    tampered = deepcopy(p)
    tampered["provider_outbound"] = True
    tampered["source_policy"]["external_model_body"] = True
    assert not external_model_allowed(tampered)
    with pytest.raises(ValueError):
        validate_profile(tampered)


def test_authoritative_bytes_count_blank_lines_without_normalizing_quotes():
    raw = "\ufeff\r\n# 测试标题 \r   \n一📌e\u0301\t \r\n一📌e\u0301\t \n".encode()
    p, blocks, root, draft = parse(raw)
    locators = [root["native_locators"][b["block_id"]]["native_locator"] for b in blocks]
    assert [x["line_number"] for x in locators] == [2, 4, 5]
    assert blocks[1]["text"] == blocks[2]["text"] == "一📌e\u0301\t "
    assert blocks[1]["block_id"] != blocks[2]["block_id"]
    assert [n["kind"] for n in draft["nodes"]] == ["document", "native_part", "native_section"]
    for b, x in zip(blocks, locators, strict=True):
        assert raw[x["line_byte_start"] : x["line_byte_end"]].decode() == b["text"]
        assert not b["boxes"] and not b["char_boxes"]
    locators[2]["line_number"] = 4
    with pytest.raises(ValueError, match="text_source_line_changed"):
        verify_lines(raw, p, blocks, root)
    with pytest.raises(ValueError):
        verify_lines(raw.replace(b"\r", b"\n"), p, blocks, root)


def test_a_quote_or_code_block_is_never_a_heading_or_a_decision():
    raw = """# Session
~~~~example
# Draft
会议决定购买。
~~~
~~~~
> 同意。
原计划的引用仍在继续。

    ### 示例
<!--
同意申请。
-->
<script>
同意。
</script>

## Next
建议讨论标记。
""".encode()
    _, blocks, root, draft = parse(raw)
    visible = [b["text"] for b in blocks if b["block_id"] not in root["exclusions"]]
    assert visible == ["# Session", "## Next", "建议讨论标记。"]
    assert [n["title"] for n in draft["nodes"] if n["kind"] == "native_section"] == visible[:2]
    assert root["native_coverage"]


def test_plain_lines_do_not_acquire_markdown_structure():
    raw = " # 一般内容\n固定文字\n\n\t带缩进的内容\r".encode()
    _, blocks, root, draft = parse(raw, "text-lines-v1")
    assert not root["exclusions"]
    assert all(n["kind"] != "native_section" for n in draft["nodes"])
    assert [b["text"] for b in blocks] == [" # 一般内容", "固定文字", "\t带缩进的内容"]


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\n \r\t",
        b"\xff\xfeX",
        b"hello\x00end",
        b"\x1b[31m",
        b"%PDF-1.7",
        b"PK\x03\x04",
        b"~~~\nonly code\n~~~",
        b"x" * 961,
    ],
)
def test_invalid_or_entirely_unreadable_input_has_no_usable_projection(raw):
    with pytest.raises(ValueError):
        check_text(raw, document_profile("markdown-lines-v1"), "paper.md")


def test_limits_apply_before_any_official_ingestion_job():
    for k in ("max_bytes", "blocks", "text_characters", "physical_lines"):
        tiny = replace(TextLimits(), **{k: 1})
        with pytest.raises(ValueError):
            list(lines(b"x\n\nxx", "TEXT", tiny))
    with pytest.raises(ValueError, match="text_extension_mismatch"):
        check_text(b"hello", document_profile("text-lines-v1"), "photo.png")
    p, blocks, root, _ = parse(b"first\n" + b"z" * 1107)
    assert len(blocks) == 3 and len(root["exclusions"]) == 2
    with pytest.raises(ValueError, match="text_source_missing_block"):
        verify_lines(b"first\n" + b"z" * 1107, p, blocks[:-1], root)
