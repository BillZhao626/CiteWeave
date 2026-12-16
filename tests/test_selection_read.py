from types import SimpleNamespace

import pytest

from citeweave.structural_repository import ATOM_READ_LIMIT, SelectionRead


def window(read):
    return SelectionRead(
        SimpleNamespace(snapshot=object(), atoms=read, neighbors=None, frontmatter_children=None)
    )


def test_overlap_reuses_only_this_retrieval():
    requests = []

    def read(ids, *, direct_json):
        assert direct_json
        requests.append(ids)
        return {k: object() for k in ids}

    scoped = window(read)
    initial = scoped.atoms({"a", "b"})
    assert scoped.atoms({"b", "c"})["b"] is initial["b"]
    assert scoped.atoms({"b"}) == {"b": initial["b"]}
    assert window(read).atoms({"b"})["b"] is not initial["b"]
    assert requests == [{"a", "b"}, {"c"}, {"b"}]


def test_disallow_short_or_extra_reads_and_excessive_requests():
    source = window(lambda ids, **kw: {"a": None, "b": None})
    for ids in ({"a"}, {"a", "b", "c"}):
        with pytest.raises(ValueError, match="membership"):
            source.atoms(ids)
    source.atoms({"a", "b"})
    with pytest.raises(ValueError, match="limit"):
        source.atoms({"a", "b", *range(ATOM_READ_LIMIT - 1)})
