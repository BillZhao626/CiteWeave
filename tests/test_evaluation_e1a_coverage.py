"""Explicit source groups and linked variants must constrain sample independence."""

from types import SimpleNamespace

from test_evaluation_foundation_review import original_dataset, original_source, original_task

from citeweave.evaluation.foundation.coverage import coverage_report


def test_declared_source_group_connects_different_bytes_and_editions():
    left = original_source("left", family="left-lineage")
    right = original_source("right", family="right-lineage").model_copy(update={"sha256": "d" * 64})
    tasks = (
        original_task("left-task", "left", "Development", group="related-source-translation"),
        original_task("right-task", "right", "Development", group="related-source-translation"),
    )
    bundle = SimpleNamespace(dataset=original_dataset("visible", tasks, (left, right)), gold=())
    assert coverage_report((bundle,))["source_connected_clusters"] == 1
