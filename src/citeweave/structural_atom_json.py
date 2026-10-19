"""Request-local row projection; validation stays in StructuralRepository.atoms.

Pydantic parses both complete source JSON strings before this projection escapes
the repository. Defer only the duplicate conversion to mutable Python mappings,
not quote, scope, character geometry or immutable span validation.
"""

import json
from dataclasses import dataclass
from functools import cached_property
from uuid import UUID


@dataclass(frozen=True)
class JsonAtom:
    id: UUID
    version_id: UUID
    text: str
    block_json: str
    evidence_json: str

    @cached_property
    def block(self):
        return json.loads(self.block_json)

    @cached_property
    def evidence(self):
        return json.loads(self.evidence_json)
