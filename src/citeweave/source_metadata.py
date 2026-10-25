"""Registered source authority, independent of license, content truth and Human Gold."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator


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

    @model_validator(mode="after")
    def registered_identity(self):
        if self.kind != "UNCLASSIFIED" and (
            not self.source_manifest_sha256
            or self.registration != "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD"
        ):
            raise ValueError("source_authority_requires_registered_manifest")
        if self.source_url is not None:
            url = urlsplit(self.source_url)
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                raise ValueError("source_reference_url_invalid")
        return self


def normalize_source_metadata(value):
    """No filename/title guessing; {} remains unknown for historical identities."""
    if value is None or value == {}:
        return {}
    if isinstance(value, SourceMetadata):
        value = value.model_dump(mode="json")
    if not isinstance(value, dict):
        raise ValueError("source_metadata_object_required")
    return SourceMetadata.model_validate(value).model_dump(mode="json")
