"""Immutable document-use policy before external-model side effects.

Local parsing, indexing and retrieval do not grant permission to export source
content. A license label is not a substitute for an explicit processing policy.
"""

from uuid import UUID

from sqlalchemy import select

from citeweave.conversation_contract import CoreConflict
from citeweave.document_profiles import page_review
from citeweave.domain import KnowledgeBaseRow, VersionRow


def public_source_policy_code(error):
    """Only known local policy codes may cross the runtime's opaque-error boundary."""
    if isinstance(error, CoreConflict) and str(error) in {
        "source_external_model_not_authorized",
        "source_external_model_scope_invalid",
        "source_local_model_not_authorized",
    }:
        return str(error)
    return None


def external_model_allowed(profile):
    if not isinstance(profile, dict) or page_review(profile):
        return False
    from citeweave.document_profiles import TEXT_MIME, native_text

    if profile.get("source_format") in TEXT_MIME or native_text(profile):
        return False
    policy = profile.get("source_policy")
    if policy is not None and (not isinstance(policy, dict) or policy.get("external_model_body") is not True):
        return False
    if "provider_outbound" in profile:
        return profile["provider_outbound"] is True
    # Native formats cannot inherit the legacy PDF policy by omitting a field.
    if profile.get("source_format") in {"DOCX", "XLSX"}:
        return False
    return True


def require_external_model_versions(db, workspace, version_ids):
    """Resolve selected immutable versions in the authorized workspace, never filenames."""
    try:
        expected = {UUID(str(value)) for value in version_ids}
    except (TypeError, ValueError, AttributeError):
        raise CoreConflict("source_external_model_scope_invalid") from None
    if not expected:
        return
    versions = list(
        db.scalars(
            select(VersionRow)
            .join(KnowledgeBaseRow, VersionRow.kb_id == KnowledgeBaseRow.id)
            .where(VersionRow.id.in_(expected), KnowledgeBaseRow.workspace_id == workspace)
        )
    )
    if {v.id for v in versions} != expected:
        raise CoreConflict("source_external_model_scope_invalid")
    if any(not external_model_allowed(v.profile) for v in versions):
        raise CoreConflict("source_external_model_not_authorized")


def require_external_model_history(db, workspace, history):
    """Both inspected candidates and selected history can enter an Interpreter wire."""
    versions = {
        version
        for group in (*history.selected, *history.candidates)
        for source in group.sources
        for version in source.request.scope.version_ids
    }
    versions.update(version for entry in history.state_projection for version in entry.scope.version_ids)
    require_external_model_versions(db, workspace, versions)


def require_local_model_versions(db, workspace, version_ids):
    """Local processing still requires current workspace/source authorization."""
    try:
        expected = {UUID(str(value)) for value in version_ids}
    except (TypeError, ValueError, AttributeError):
        raise CoreConflict("source_external_model_scope_invalid") from None
    if not expected:
        return
    versions = list(
        db.scalars(
            select(VersionRow)
            .join(KnowledgeBaseRow, VersionRow.kb_id == KnowledgeBaseRow.id)
            .where(VersionRow.id.in_(expected), KnowledgeBaseRow.workspace_id == workspace)
        )
    )
    if {v.id for v in versions} != expected:
        raise CoreConflict("source_external_model_scope_invalid")
    for version in versions:
        if not isinstance(version.profile, dict) or page_review(version.profile):
            raise CoreConflict("source_local_model_not_authorized")
        policy = version.profile.get("source_policy")
        if policy is not None:
            allowed = isinstance(policy, dict) and policy.get("local_processing") is True
        else:
            allowed = external_model_allowed(version.profile)
        if not allowed:
            raise CoreConflict("source_local_model_not_authorized")


def require_local_model_history(db, workspace, history):
    versions = {
        version
        for group in (*history.selected, *history.candidates)
        for source in group.sources
        for version in source.request.scope.version_ids
    }
    versions.update(version for entry in history.state_projection for version in entry.scope.version_ids)
    require_local_model_versions(db, workspace, versions)
