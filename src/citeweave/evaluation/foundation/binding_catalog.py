"""Owned evaluation bindings: exact old identity, full current task-scope reads.

References are metadata, never evidence. Only select() returns original fully
validated ProductEvidenceBinding objects. No native bodies are cached here.
"""

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from citeweave.db import transaction
from citeweave.evaluation.foundation.contracts import Contract, Source
from citeweave.evaluation.foundation.database_safety import require_owned_database
from citeweave.evaluation.foundation.real_evidence import ProductEvidenceBinding, load_pg_binding
from citeweave.evidence import Block, Box, EvidenceSpan, Scope, TableCell

_MODELS = {ProductEvidenceBinding, Source, Block, Box, EvidenceSpan, Scope, TableCell}


class _Object(dict):
    def __init__(self, value):
        self.value = value

    def __len__(self):
        return len(type(self.value).model_fields if isinstance(self.value, BaseModel) else self.value)

    def items(self):
        if isinstance(self.value, BaseModel):
            cls = type(self.value)
            if (
                cls not in _MODELS
                or cls.model_computed_fields
                or cls.__pydantic_decorators__.field_serializers
                or cls.__pydantic_decorators__.model_serializers
                or any(f.exclude for f in cls.model_fields.values())
            ):
                raise ValueError("unsupported_binding_json_model")
            values = ((name, getattr(self.value, name)) for name in cls.model_fields)
        else:
            values = self.value.items()
        for key, value in values:
            if type(key) is not str:
                raise ValueError("binding_json_string_keys_required")
            yield key, _json_value(value)


class _Array(list):
    def __init__(self, value):
        self.value = value

    def __len__(self):
        return len(self.value)

    def __iter__(self):
        return (_json_value(value) for value in self.value)


def _json_value(value):
    if isinstance(value, BaseModel) or type(value) is dict:
        return _Object(value)
    if type(value) in (tuple, list):
        return _Array(value)
    if isinstance(value, UUID):
        return str(value)
    if value is None or type(value) in (str, bool, int, float):
        return value
    raise ValueError("unsupported_binding_json_value")


def binding_json_chunks(binding):
    """Exact canonical(binding) body, excluding its single trailing newline.

    The pure Python iterencoder respects these bounded wrappers; do not switch
    to json.dumps' C encoder or substitute an arbitrary BaseModel serializer.
    """
    if type(binding) is not ProductEvidenceBinding:
        raise ValueError("complete_product_binding_required")
    encoder = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    for chunk in encoder.iterencode(_json_value(binding)):
        yield chunk.encode("utf8")


def binding_digest(binding):
    result = hashlib.sha256()
    for chunk in binding_json_chunks(binding):
        result.update(chunk)
    result.update(b"\n")
    return result.hexdigest()


class BindingReference(Contract):
    source: Source
    workspace_id: str
    kb_id: str
    document_id: str
    document_version_id: str
    canonical_sha256: str
    parser_revision: str
    index_name: str
    index_identity_sha256: str
    binding_sha256: str = Field(pattern="^[0-9a-f]{64}$")


def _read_reference(db, blobs, metadata):
    value = load_pg_binding(
        db,
        blobs,
        metadata.source,
        workspace_id=metadata.workspace_id,
        kb_id=metadata.kb_id,
        version_id=metadata.document_version_id,
        expected_index=metadata.index_name,
        expected_canonical=metadata.canonical_sha256,
        expected_parser=metadata.parser_revision,
    )
    if (
        value.index_identity_sha256 != metadata.index_identity_sha256
        or value.authority != "POSTGRESQL_READBACK"
        or value.ready_status != "READY"
    ):
        raise ValueError("binding_catalog_current_identity_mismatch")
    return value


@dataclass(frozen=True)
class OwnedBindingCatalog(Sequence):
    """Metadata-only sequence; full-body reads remain explicit and owned."""

    references: tuple[BindingReference, ...]
    identity_sha256: str
    blobs: Any

    def __init__(self, references, identity_sha256, blobs):
        object.__setattr__(self, "references", tuple(references))
        if (
            not 1 <= len(self.references) <= 8
            or len({r.source.id for r in self.references}) != len(self.references)
            or len({(r.workspace_id, r.kb_id) for r in self.references}) != 1
        ):
            raise ValueError("binding_catalog_scope_or_duplicates")
        if type(identity_sha256) is not str or not re.fullmatch("[0-9a-f]{64}", identity_sha256):
            raise ValueError("binding_catalog_identity_required")
        object.__setattr__(self, "identity_sha256", identity_sha256)
        object.__setattr__(self, "blobs", blobs)

    def __len__(self):
        return len(self.references)

    def __getitem__(self, key):
        return self.references[key]

    @classmethod
    def capture(cls, metadata, blobs):
        if not 1 <= len(metadata) <= 8:
            raise ValueError("binding_catalog_source_limit")
        if (
            len({m.source.id for m in metadata}) != len(metadata)
            or len({(m.workspace_id, m.kb_id) for m in metadata}) != 1
        ):
            raise ValueError("binding_catalog_scope_or_duplicates")
        references = []
        complete = hashlib.sha256(b"[")
        for index, expected in enumerate(metadata):
            with transaction() as db:
                require_owned_database(db.connection())
                binding = _read_reference(db, blobs, expected)
            one = hashlib.sha256()
            if index:
                complete.update(b",")
            for chunk in binding_json_chunks(binding):
                complete.update(chunk)
                one.update(chunk)
            one.update(b"\n")
            references.append(
                BindingReference(
                    **{
                        name: getattr(binding, name)
                        for name in BindingReference.model_fields
                        if name != "binding_sha256"
                    },
                    binding_sha256=one.hexdigest(),
                )
            )
            del binding
        complete.update(b"]\n")
        return cls(references, complete.hexdigest(), blobs)

    def select(self, source_ids):
        requested = tuple(source_ids)
        if not requested or len(set(requested)) != len(requested):
            raise ValueError("binding_catalog_exact_task_sources_required")
        chosen = [r for r in self.references if r.source.id in requested]
        if {r.source.id for r in chosen} != set(requested):
            raise ValueError("binding_catalog_task_source_missing")
        result = []
        with transaction() as db:
            require_owned_database(db.connection())
            for reference in chosen:
                binding = _read_reference(db, self.blobs, reference)
                if binding_digest(binding) != reference.binding_sha256:
                    raise ValueError("binding_catalog_full_body_drift")
                result.append(binding)
        return tuple(result)

    def receipt(self):
        return dict(
            revision="owned-complete-binding-catalog-v1",
            identity_sha256=self.identity_sha256,
            identity_bytes="Exact legacy canonical([complete_binding.model_dump(mode=json), ...]) including final newline",
            references=[r.model_dump(mode="json") for r in self.references],
            body_cache="NONE; only task-scoped fully revalidated bodies are returned",
        )

    def require_identity(self, expected):
        if (
            type(expected) is not str
            or not re.fullmatch("[0-9a-f]{64}", expected)
            or self.identity_sha256 != expected
        ):
            raise ValueError("binding_catalog_corpus_identity_mismatch")


def task_bindings(bindings, source_ids):
    if isinstance(bindings, OwnedBindingCatalog):
        return bindings.select(source_ids)
    return tuple(b for b in bindings if b.source.id in source_ids)
