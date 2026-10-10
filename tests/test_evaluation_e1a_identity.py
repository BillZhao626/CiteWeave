"""Adapter-only source snapshots never attest controlled product execution."""

import pytest

from citeweave.evaluation.foundation.identity import CertificationBinding


def values():
    return dict(
        release_commit="a" * 40,
        fixture_sha256="b" * 64,
        dataset_sha256="c" * 64,
        rubric_sha256="d" * 64,
        configuration_sha256="e" * 64,
    )


def test_e1a_snapshot_profile_has_separate_adapter_identity():
    binding = CertificationBinding(**values(), profile="E1A_PROVIDER_FREE", adapter="source-range-review-v1")
    assert binding.profile == "E1A_PROVIDER_FREE"
    with pytest.raises(ValueError):
        CertificationBinding(**values(), profile="E1A_PROVIDER_FREE", adapter="conversation-public-api-v1")
