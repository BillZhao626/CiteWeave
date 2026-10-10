"""Focused review of E0 source lineage across edition/metadata changes."""

from test_evaluation_foundation_review import original_dataset, original_source, original_task

from citeweave.evaluation.foundation.governance import check_leakage


def test_same_source_identity_across_changed_editions_still_blocks_confirmation():
    left_source = original_source("stable-source", family="first-declaration")
    right_source = left_source.model_copy(
        update={"family": "new-declaration", "version": "2", "sha256": "b" * 64}
    )
    left = original_dataset(
        "visible",
        (original_task("left", "stable-source", "Development", group="left-group"),),
        (left_source,),
    )
    right = original_dataset(
        "sealed-metadata-only",
        (original_task("right", "stable-source", "SealedConfirmation", group="right-group"),),
        (right_source,),
        exposure="OWNER_SEALED",
    )
    assert any(f.blocks_independence for f in check_leakage((left, right)))
