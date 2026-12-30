"""Explicit opt-in document policies; legacy identities and limits are unchanged."""

import json
from hashlib import sha256

from citeweave.pipeline import PIPELINE_VERSION, PROFILE

PARSER_REVISION = "glyph-structure-v2"
CHILD_POLICY = "structural-child-v1"
STRUCTURAL_PIPELINE = "pdf-structure-e5-child-v1"
TARGETS = ("general-text-pdf-v1", "telecom-protocol-pdf-v1", "telecom-protocol-pdf-v2")
OFFICE_TARGETS = ("docx-structure-v1", "xlsx-structure-v1", "docx-structure-v2", "docx-structure-v3")
PAGE_REVIEW = "local-review-pdf-pages-v1"
LOCAL_PDF_TARGETS = ("local-review-pdf-v1", PAGE_REVIEW)
TEXT_TARGETS = {"text-lines-v1": "TEXT", "markdown-lines-v1": "MARKDOWN"}
TEXT_MIME = {"TEXT": "text/plain", "MARKDOWN": "text/markdown"}
OFFICE_MIME = {
    "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "XLSX": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def content_hash(value):
    return sha256(canonical_json(value).encode()).hexdigest()


def canonical_block_bytes(blocks):
    yield b"["
    for i, block in enumerate(blocks):
        if i:
            yield b","
        yield canonical_json(block.model_dump(mode="json")).encode()
    yield b"]"


def canonical_blocks_hash(blocks):
    result = sha256()
    for part in canonical_block_bytes(blocks):
        result.update(part)
    return result.hexdigest()


def document_profile(name=PIPELINE_VERSION):
    if name == PIPELINE_VERSION:
        return dict(PROFILE)
    if name == PAGE_REVIEW:
        return {
            **document_profile("local-review-pdf-v1"),
            "document_profile": PAGE_REVIEW,
            "parser_revision": "glyph-locator-only-v1",
        }
    if name in LOCAL_PDF_TARGETS:
        return {
            **document_profile("general-text-pdf-v1"),
            "document_profile": name,
            "source_format": "PDF",
            "provider_outbound": False,
            "source_policy": {
                "revision": "local-source-processing-v1",
                "local_processing": True,
                "external_model_body": False,
                "public_redistribution": "NOT_ESTABLISHED",
            },
        }
    if name in TEXT_TARGETS:
        from dataclasses import asdict

        from citeweave.text_lines import REVISION as TEXT_REVISION
        from citeweave.text_lines import TextLimits

        base = document_profile("local-review-pdf-v1")
        limits = TextLimits()
        return {
            **base,
            "pipeline": "native-text-e5-child-v1",
            "document_profile": name,
            "parser_revision": TEXT_REVISION,
            "source_format": TEXT_TARGETS[name],
            "text_limits": asdict(limits),
            "limits": {**base["limits"], "pages": 0, "bytes": limits.max_bytes},
        }
    if name in OFFICE_TARGETS:
        from dataclasses import asdict

        from citeweave.equation_source import PARSER_REVISION as EQUATION_REVISION
        from citeweave.office_parsing import REVISION, OfficeLimits
        from citeweave.omml_source import PARSER_REVISION as MATH_REVISION

        base = document_profile("general-text-pdf-v1")
        return {
            **base,
            "pipeline": "native-office-e5-child-v1",
            "document_profile": name,
            "parser_revision": EQUATION_REVISION
            if name == "docx-structure-v3"
            else MATH_REVISION
            if name == "docx-structure-v2"
            else REVISION,
            "source_format": "DOCX" if name.startswith("docx-") else "XLSX",
            "provider_outbound": False,
            "source_policy": {
                "revision": "local-source-processing-v1",
                "local_processing": True,
                "external_model_body": False,
                "public_redistribution": "NOT_ESTABLISHED",
            },
            "office_limits": asdict(OfficeLimits()),
            "limits": {**base["limits"], "pages": 0},
        }
    if name not in TARGETS:
        raise ValueError("unknown_ingestion_profile")
    return {
        **PROFILE,
        "pipeline": STRUCTURAL_PIPELINE,
        "document_profile": name,
        "parser_revision": "glyph-structure-v3-rfc-editor-map-v1"
        if name == "telecom-protocol-pdf-v2"
        else PARSER_REVISION,
        "child_policy": CHILD_POLICY,
        "unit_kind": "structural_child",
        "bm25_scope": "index_build",
        "limits": {
            "bytes": 32 * 1024 * 1024,
            "pages": 600,
            "atoms": 100000,
            "children": 20000,
            "deadline_seconds": 7200,
            "child_atoms": 24,
            "child_chars": 960,
            "e5_body": 192,
            "e5_heading": 32,
            "e5_input": 256,
            "bge_body": 320,
            "bge_query": 128,
            "bge_pair": 512,
            "parent_tokens": 4096,
            "parent_children": 24,
        },
    }


def structural(profile):
    return profile.get("document_profile") in (*TARGETS, *OFFICE_TARGETS, *TEXT_TARGETS, *LOCAL_PDF_TARGETS)


def page_review(profile):
    return profile.get("document_profile") == PAGE_REVIEW


def native_office(profile):
    return profile.get("document_profile") in OFFICE_TARGETS


def native_text(profile):
    return profile.get("document_profile") in TEXT_TARGETS


def native_source(profile):
    return native_office(profile) or native_text(profile)


def local_processing_only(profile):
    return (
        profile.get("document_profile") in (*OFFICE_TARGETS, *TEXT_TARGETS, *LOCAL_PDF_TARGETS)
        and profile.get("provider_outbound") is False
        and profile.get("source_policy")
        == {
            "revision": "local-source-processing-v1",
            "local_processing": True,
            "external_model_body": False,
            "public_redistribution": "NOT_ESTABLISHED",
        }
    )


def source_mime(profile):
    if native_text(profile):
        return TEXT_MIME[profile["source_format"]]
    return OFFICE_MIME[profile["source_format"]] if native_office(profile) else "application/pdf"


def validate_profile(profile):
    expected = document_profile(profile.get("document_profile", PIPELINE_VERSION))
    if profile != expected:
        raise ValueError("ingestion_profile_mismatch")
    return expected
