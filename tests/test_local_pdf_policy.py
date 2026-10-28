"""Explicit source policy boundaries; authored controls are not real answer tests."""

import copy
import re

import pytest

from citeweave.document_profiles import (
    OFFICE_TARGETS,
    TARGETS,
    document_profile,
    local_processing_only,
    source_mime,
    structural,
    validate_profile,
)
from citeweave.source_policy import external_model_allowed


def test_local_pdf_keeps_existing_parser_bounds_and_denies_external_body():
    profile = document_profile("local-review-pdf-v1")
    baseline = document_profile("general-text-pdf-v1")
    assert source_mime(profile) == "application/pdf"
    assert structural(profile) and local_processing_only(profile)
    assert profile["parser_revision"] == baseline["parser_revision"]
    assert profile["limits"] == baseline["limits"]
    assert not external_model_allowed(profile)
    assert profile["source_policy"]["public_redistribution"] == "NOT_ESTABLISHED"
    assert validate_profile(profile) == profile


@pytest.mark.parametrize("change", ["outbound", "policy", "limit", "parser"])
def test_immutable_local_profile_rejects_policy_or_parse_drift(change):
    profile = copy.deepcopy(document_profile("local-review-pdf-v1"))
    if change == "outbound":
        profile["provider_outbound"] = True
    elif change == "policy":
        profile["source_policy"]["external_model_body"] = True
    elif change == "limit":
        profile["limits"]["children"] += 1
    else:
        profile["parser_revision"] = "different-parser"
    with pytest.raises(ValueError, match="ingestion_profile_mismatch"):
        validate_profile(profile)


def test_license_alone_cannot_authorize_external_source_export():
    assert not local_processing_only(document_profile("general-text-pdf-v1"))
    assert not local_processing_only({"document_profile": "local-review-pdf-v1", "provider_outbound": False})
    profile = document_profile("local-review-pdf-v1")
    profile["source_policy"]["external_model_body"] = True
    assert not local_processing_only(profile)


def test_profile_copies_cannot_change_future_immutable_identities():
    profile = document_profile("local-review-pdf-v1")
    profile["source_policy"]["external_model_body"] = True
    profile["limits"]["children"] = 1
    fresh = document_profile("local-review-pdf-v1")
    assert not external_model_allowed(fresh)
    assert fresh["limits"] == document_profile("general-text-pdf-v1")["limits"]


def test_upload_api_accepts_explicit_profile_and_retains_original_names():
    from citeweave.api import create_app

    app = create_app(admin_token="original-synthetic-token-32-characters")
    params = app.openapi()["paths"]["/v1/knowledge-bases/{kb_id}/documents"]["post"]["parameters"]
    profile = next(p for p in params if p["name"] == "ingestion_profile")
    pattern = profile["schema"]["pattern"]
    assert re.fullmatch(pattern, "local-review-pdf-v1")
    for name in [*TARGETS, *OFFICE_TARGETS]:
        assert re.fullmatch(pattern, name)
    assert not re.fullmatch(pattern, "filename-approved-for-external-export")
