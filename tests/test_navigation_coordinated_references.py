"""A sibling is eligible only for a pair actually coordinated in the source."""

from types import SimpleNamespace as Node

import pytest

from citeweave.navigation_coordinated_references import paired_entities


def test_explicit_pair_maps_to_parallel_published_titles():
    assert paired_entities(
        Node(title="Deactivating Primary Channels"),
        Node(title="Deactivating Secondary Channels"),
        "Primary\nand Secondary channels cease operation.",
    ) == ["Primary", "Secondary"]


@pytest.mark.parametrize(
    ("second", "origin"),
    [
        ("Deactivating Secondary Channels", "Only Primary channels cease operation."),
        ("Deactivating Secondary Channels", "Primary or Secondary channels cease operation."),
        ("Deactivating Secondary Channels", "Secondary and Primary channels cease operation."),
        ("Monitoring Secondary Channels", "Primary and Secondary channels cease operation."),
        ("Deactivating Secondary Profiles", "Primary and Secondary channels cease operation."),
        ("Deactivating redundant Channels", "Primary and redundant channels cease operation."),
    ],
)
def test_unprinted_or_inconsistent_coordinated_terms_do_not_expand(second, origin):
    assert paired_entities(Node(title="Deactivating Primary Channels"), Node(title=second), origin) is None
