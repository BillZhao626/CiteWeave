"""Metadata provenance never upgrades physical citations to semantic support."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_actual_metadata_support_distinct_from_body_citation():
    from rc_final_review import metadata_provenance

    result = dict(
        tool="get_document_metadata",
        status="OK",
        data=dict(document_version_id="immutable-original", pages=3),
    )
    diagnostic = metadata_provenance(
        "pages", 3, "immutable-original", [result], "The original station samples every thirty seconds."
    )
    assert diagnostic["context_metadata_verified"] is True
    assert diagnostic["cited_text_support"] == "NOT_ASSESSED_BY_METADATA_MATCH"
    assert diagnostic["human_verdict"] is None
    assert (
        metadata_provenance("pages", 3, "other-version", [result], "same body")["context_metadata_verified"]
        is False
    )
