"""Original controls: local indexing rights do not grant external source export."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from citeweave.conversation_contract import CoreConflict
from citeweave.document_profiles import document_profile
from citeweave.source_policy import (
    external_model_allowed,
    public_source_policy_code,
    require_external_model_history,
    require_external_model_versions,
)


@pytest.mark.parametrize(
    "error",
    [
        ValueError("source_external_model_not_authorized"),
        CoreConflict("provider_raw_secret"),
        RuntimeError("source_external_model_scope_invalid"),
    ],
)
def test_opaque_runtime_errors_do_not_become_public_policy_errors(error):
    assert public_source_policy_code(error) is None


def test_only_stable_local_policy_conflicts_are_public():
    assert (
        public_source_policy_code(CoreConflict("source_external_model_not_authorized"))
        == "source_external_model_not_authorized"
    )


@pytest.mark.parametrize(
    "name", ["general-text-pdf-v1", "telecom-protocol-pdf-v1", "telecom-protocol-pdf-v2"]
)
def test_existing_pdf_policy_preserved(name):
    assert external_model_allowed(document_profile(name))


@pytest.mark.parametrize(
    "profile",
    [
        None,
        {"provider_outbound": False},
        {"provider_outbound": "true"},
        {"source_format": "DOCX"},
        {"source_format": "XLSX"},
        {"provider_outbound": True, "source_policy": {"external_model_body": False}},
        {"source_policy": {}},
        {"source_policy": "approved"},
    ],
)
def test_omitted_malformed_or_restricted_native_policy_is_not_permission(profile):
    assert not external_model_allowed(profile)


@pytest.mark.parametrize("profile", [None, [], {"source_policy": {}}, {"provider_outbound": False}])
def test_local_generation_cannot_infer_permission_from_malformed_or_missing_policy(profile):
    from citeweave.source_policy import require_local_model_versions

    identity = uuid4()
    with pytest.raises(CoreConflict, match="source_local_model_not_authorized"):
        require_local_model_versions(
            Session([SimpleNamespace(id=identity, profile=profile)]), uuid4(), [identity]
        )


def test_local_only_source_stays_denied_to_external_generation():
    from citeweave.source_policy import require_local_model_versions

    identity = uuid4()
    db = Session(
        [
            SimpleNamespace(
                id=identity,
                profile={
                    "source_policy": {"local_processing": True, "external_model_body": False},
                    "provider_outbound": False,
                },
            )
        ]
    )
    require_local_model_versions(db, uuid4(), [identity])
    with pytest.raises(CoreConflict, match="source_external_model_not_authorized"):
        require_external_model_versions(db, uuid4(), [identity])


class Session:
    def __init__(self, versions):
        self.versions = versions
        self.reads = 0

    def scalars(self, statement):
        self.reads += 1
        assert "workspace_id" in str(statement)
        return self.versions


def test_one_restricted_version_blocks_mixed_evidence_without_license_override():
    allowed, restricted = uuid4(), uuid4()
    db = Session(
        [
            SimpleNamespace(id=allowed, profile=document_profile("general-text-pdf-v1")),
            SimpleNamespace(id=restricted, license="original", profile={"provider_outbound": False}),
        ]
    )
    with pytest.raises(CoreConflict, match="source_external_model_not_authorized"):
        require_external_model_versions(db, uuid4(), [allowed, restricted])
    assert db.reads == 1


def test_missing_version_is_not_silently_dropped_from_source_permission_check():
    with pytest.raises(CoreConflict, match="source_external_model_scope_invalid"):
        require_external_model_versions(Session([]), uuid4(), [uuid4()])


def test_all_selected_immutable_versions_must_be_resolved_even_when_ids_repeat():
    identity = uuid4()
    db = Session([SimpleNamespace(id=identity, profile=document_profile("general-text-pdf-v1"))])
    require_external_model_versions(db, uuid4(), [identity, str(identity)])
    assert db.reads == 1


def test_invalid_identity_rejected_before_database_or_external_side_effect():
    db = Session([])
    with pytest.raises(CoreConflict, match="source_external_model_scope_invalid"):
        require_external_model_versions(db, uuid4(), ["not-an-immutable-version"])
    assert db.reads == 0


def test_candidate_inspection_does_not_bypass_restricted_history_policy():
    identity = uuid4()
    source = SimpleNamespace(request=SimpleNamespace(scope=SimpleNamespace(version_ids=(identity,))))
    history = SimpleNamespace(
        selected=(), candidates=(SimpleNamespace(sources=(source,)),), state_projection=()
    )
    db = Session([SimpleNamespace(id=identity, profile={"provider_outbound": False})])
    with pytest.raises(CoreConflict, match="source_external_model_not_authorized"):
        require_external_model_history(db, uuid4(), history)
    assert db.reads == 1


def test_projected_state_requires_its_original_immutable_source_permission():
    identity = uuid4()
    history = SimpleNamespace(
        selected=(),
        candidates=(),
        state_projection=(SimpleNamespace(scope=SimpleNamespace(version_ids=(identity,))),),
    )
    db = Session([SimpleNamespace(id=identity, profile={"source_format": "XLSX"})])
    with pytest.raises(CoreConflict, match="source_external_model_not_authorized"):
        require_external_model_history(db, uuid4(), history)
