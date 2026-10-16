"""Independent metric arithmetic and support union controls."""

import importlib.util
from pathlib import Path

import pytest

from citeweave.evaluation.support import support_coverage

spec = importlib.util.spec_from_file_location(
    "real_metrics", Path(__file__).resolve().parents[1] / "scripts/real_retrieval_metrics.py"
)
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


def test_chunk_ranking_unique_relevance_and_truncation():
    result = metrics.rank_metrics(["noise", "a", "a", "b", "n2", "n3", "c"], {"a", "b", "c", "missing"})
    assert result["recall@5"] == 0.5
    assert result["recall@10"] == 0.75
    assert result["mrr@10"] == 0.5
    assert 0 < result["ndcg@10"] < 1
    assert metrics.rank_metrics(["a", "a"], {"a"})["ndcg@10"] == 1
    assert metrics.rank_metrics([], set())["recall@5"] is None


def atom(start, end):
    return dict(source_id="original", block_id="clause", start_offset=start, end_offset=end)


def test_and_requires_entire_range_union_or_requires_complete_alternative():
    groups = [dict(group_id="g", alternatives=[[atom(0, 10), atom(20, 30)], [atom(40, 50)]])]
    aspects = [dict(aspect_id="a", required_groups=["g"])]
    partial = support_coverage([atom(0, 5), atom(5, 10), atom(20, 29)], groups, aspects, [])
    assert partial["required_aspect_coverage"] == 0
    assert support_coverage([atom(40, 50)], groups, aspects, [])["required_aspect_coverage"] == 1
    assert support_coverage([atom(0, 10), atom(20, 30)], groups, aspects, [])["group_coverage"] == 1


@pytest.mark.parametrize("other", [dict(source_id="wrong"), dict(block_id="wrong")])
def test_page_or_similar_text_cannot_be_relevance(other):
    assert not metrics.overlap(atom(0, 10), {**atom(0, 10), **other})
