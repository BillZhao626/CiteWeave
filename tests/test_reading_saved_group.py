"""An optional reading group is not a source grant, a title or a draft."""

from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from citeweave.briefing.saved_group import GroupChange, Membership, SavedGroup, _digest, _load
from citeweave.domain import ReadingGroupRow


def member(i):
    return {"version_id": str(UUID(int=i)), "digest": str(i) * 64}


def test_membership_order_is_explicit_and_forget_is_distinct_from_missing():
    snapshot = GroupChange.model_validate(
        dict(expected_head=uuid4(), expected_revision=None, checks=[member(2), member(1)])
    )
    assert [m.version_id.int for m in snapshot.checks] == [2, 1]
    assert snapshot.model_copy(update={"checks": ()}).model_dump(mode="json")["checks"] == []
    with pytest.raises(ValidationError):
        GroupChange.model_validate(dict(expected_head=uuid4(), expected_revision=None))
    assert SavedGroup(thread_id=uuid4(), revision=uuid4(), checks=None).checks is None


@pytest.mark.parametrize(
    "entries",
    [
        [member(1), member(1)],
        [member(i) for i in range(1, 6)],
        [{**member(1), "title": "Approved"}],
        [{**member(1), "digest": "f" * 63}],
        [{**member(1), "publisher": "North"}],
    ],
)
def test_membership_rejects_tampered_role_or_invalid_extent(entries):
    with pytest.raises(ValidationError):
        Membership.model_validate({"checks": entries})


def test_stored_identity_binds_exact_thread_revision_and_order():
    from fastapi import HTTPException

    thread, revision = uuid4(), uuid4()
    first = {"checks": [member(2), member(1)]}
    row = ReadingGroupRow(
        thread_id=thread, revision=revision, payload=first, digest=_digest(thread, revision, first)
    )

    class Storage:
        def get(self, entity, key, *, populate_existing):
            assert entity is ReadingGroupRow and populate_existing
            return row

    stored, rows = _load(Storage(), thread)
    assert stored is row and len(rows) == 2
    with pytest.raises(HTTPException, match="reading_group_invalid"):
        _load(Storage(), uuid4())
    row.payload = {"checks": list(reversed(first["checks"]))}
    with pytest.raises(HTTPException, match="reading_group_invalid"):
        _load(Storage(), thread)
    row.payload = first
    row.revision = uuid4()
    with pytest.raises(HTTPException, match="reading_group_invalid"):
        _load(Storage(), thread)
