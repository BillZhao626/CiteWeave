"""Authored mock-only grants; never paid dispatch authority or historical balances."""

from datetime import timedelta

from citeweave.evaluation.foundation.contracts import digest
from citeweave.evaluation.foundation.release_authority import ReleaseQualityGrant


def synthetic_campaign_grant(**values):
    # Current Agent/wire controls use current timestamps. The expired historical
    # CampaignGrant contract stays tested with its historical clock, unchanged.
    return ReleaseQualityGrant(
        **values,
        issued_at=values["expires_at"] - timedelta(minutes=10),
        owner_request_sha256=digest("AUTHORED_MOCK_ONLY_NO_REAL_PROVIDER_AUTHORITY"),
        logical_tasks=8,
        requests_per_task=8,
    )
