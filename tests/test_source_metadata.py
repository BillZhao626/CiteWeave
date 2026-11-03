"""Registered provenance cannot be inferred from a filename or grant export rights."""

import pytest
from pydantic import ValidationError

from citeweave.source_metadata import SourceMetadata, normalize_source_metadata
from citeweave.source_policy import external_model_allowed


def test_legacy_empty_registration_stays_unknown():
    assert normalize_source_metadata(None) == normalize_source_metadata({}) == {}
    assert SourceMetadata.model_validate({}).kind == "UNCLASSIFIED"


def test_classified_source_needs_a_manifest_and_explicit_registration():
    with pytest.raises(ValidationError, match="source_authority_requires_registered_manifest"):
        SourceMetadata(kind="FORMAL_STANDARD")
    value = normalize_source_metadata(
        dict(
            kind="VENDOR_CONTRIBUTION",
            source_manifest_sha256="a" * 64,
            registration="SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
            publisher="Original synthetic company",
        )
    )
    assert value["kind"] != "MEETING_CONCLUSION"
    assert not external_model_allowed({"source_format": "DOCX", "provider_outbound": False})


def test_catalogue_status_is_registered_data_and_preserves_old_payloads():
    old = dict(
        kind="MEETING_RECORD",
        version_label="R1-original",
        publisher="Original publisher",
        source_manifest_sha256="a" * 64,
        source_url=None,
        registration="SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD",
    )
    assert normalize_source_metadata(old) == old
    with pytest.raises(ValidationError, match="source_authority_requires_registered_manifest"):
        SourceMetadata(catalogue_status="approved")
    registered = normalize_source_metadata(old | {"catalogue_status": "approved"})
    assert registered == old | {"catalogue_status": "approved"}
    assert registered["kind"] == "MEETING_RECORD"  # No promotion to a technical conclusion.
    assert not external_model_allowed({"source_format": "DOCX", "provider_outbound": False})


@pytest.mark.parametrize(
    "url", ["file:///private", "https://name:password@example.invalid", "http://example.invalid"]
)
def test_reference_metadata_cannot_include_credentials_or_local_paths(url):
    with pytest.raises(ValidationError, match="source_reference_url_invalid"):
        SourceMetadata(source_url=url)
