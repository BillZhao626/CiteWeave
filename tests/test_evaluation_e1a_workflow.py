"""No second human is invented; uncertainty and rubric/output binding survive."""

import pytest

from citeweave.evaluation.foundation.gold_workflow import HumanReviewer, ReviewDecision
from citeweave.evaluation.foundation.judge_preparation import calibration_counts


def test_judge_without_real_pairs_is_unverified():
    assert calibration_counts(())["status"] == "UNVERIFIED"


def test_model_cannot_construct_human_review_identity():
    with pytest.raises(ValueError):
        HumanReviewer(
            id="model", role="JUDGE", owner_attestation={"id": "a", "version": "1", "sha256": "a" * 64}
        )
    with pytest.raises(ValueError):
        ReviewDecision(
            packet_sha256="a" * 64,
            gold_sha256="b" * 64,
            rubric_sha256="c" * 64,
            reviewer_id="model",
            method="JUDGE",
            decision="APPROVE",
            checked_items=(),
            rationale="model output",
            timestamp="2026-10-09",
        )
