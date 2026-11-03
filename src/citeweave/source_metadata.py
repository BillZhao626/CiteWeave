"""Registered source authority, independent of license, content truth and Human Gold."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator


class SourceMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal[
        "UNCLASSIFIED",
        "FORMAL_STANDARD",
        "MEETING_RECORD",
        "MEETING_CONCLUSION",
        "VENDOR_CONTRIBUTION",
        "RESEARCH_PROPOSAL",
    ] = "UNCLASSIFIED"
    version_label: str | None = Field(default=None, min_length=1, max_length=200)
    publisher: str | None = Field(default=None, min_length=1, max_length=200)
    source_manifest_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    source_url: str | None = Field(default=None, max_length=2048)
    registration: Literal["UNCLASSIFIED", "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD"] = "UNCLASSIFIED"
    catalogue_status: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def registered_identity(self):
        if (self.kind != "UNCLASSIFIED" or self.catalogue_status is not None) and (
            not self.source_manifest_sha256
            or self.registration != "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD"
        ):
            raise ValueError("source_authority_requires_registered_manifest")
        if self.source_url is not None:
            url = urlsplit(self.source_url)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("source_reference_url_invalid")
        return self

    @model_serializer(mode="wrap")
    def preserve_old_registration(self, handler):
        value = handler(self)
        if self.catalogue_status is None:
            value.pop("catalogue_status", None)
        return value


def normalize_source_metadata(value):
    """No filename/title guessing; {} remains unknown for historical identities."""
    if value is None or value == {}:
        return {}
    if isinstance(value, SourceMetadata):
        value = value.model_dump(mode="json")
    if not isinstance(value, dict):
        raise ValueError("source_metadata_object_required")
    return SourceMetadata.model_validate(value).model_dump(mode="json")


def source_registration(binding):
    """Project only captured registration; old snapshots keep their exact payload.

    Registration describes the source, not the truth of its body or permission
    to send it to a provider. Never infer missing fields from titles/filenames.
    """
    value = getattr(binding, "source_metadata", None)
    if value is None:
        return {}
    registered = normalize_source_metadata(value)
    # URL and manifest SHA remain in the immutable snapshot for verification.
    # They identify custody, not the document's meeting/title/approval status.
    return {
        "source_metadata": {
            k: registered[k]
            for k in ("kind", "version_label", "publisher", "registration", "catalogue_status")
            if registered.get(k) is not None
        }
    }


def prompt_source(binding, label):
    return dict(
        source=label,
        title=binding.filename,
        version=binding.version_id,
        **source_registration(binding),
    )
