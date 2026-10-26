# ADR 0113: Reversible physical JSONB encoding for large native roots

Status: Accepted; actual SQL and one frozen full official Word local acceptance passed.

## Context

The actual full Word ingestion wrote its private child index but did not reach
READY. The existing 10-second PostgreSQL statement timeout interrupted insertion
of its structure-root row. Earlier failed attempts and their resource receipts
remain distinct from a successful product import.

Local reconstruction with Word02's actual scope and unchanged parser files
measured 80,728,233 bytes using default JSON serialization. Of these, native_math
occupies 48,327,303 bytes and native_locators 27,468,796 bytes. The full original
OMML trees remain required source evidence; discarding properties, formulas,
locators or source gaps would change the domain artifact and its meaning.

## Decision

Change only the physical binding/result codec of StructureNodeRow.details. Its
SQL type remains JSONB. A large DOCX root produced by the known v3 native parser
may be stored as a strict versioned zlib/base64 envelope with its compact JSON
byte count and SHA256. All ORM result readers decode it to the exact original
dictionary before any domain hashing, source validation, API projection or rebuild.
Draft values and source representations are never modified or resealed by storage.

Keep artifact_order in the physical top level for the existing SQL sort, and
validate it against the decoded domain value. Delegate SQL JSON-key coercion to
JSONB so an artifact_order path key does not pass through the root-value encoder.
Other sidecar fields are physically opaque; this decision does not promise that
arbitrary SQL JSON-path queries into a compressed root keep working. Current
runtime code accesses those fields through ORM details after decoding.

Use a 1MiB encoding threshold and a finite (1GiB minus one byte) JSON safety
ceiling. This is a physical-codec bound, not a new or raised parser, source, node,
child, atom, context or task allowance. Values outside the optional encoding
range, and values whose envelope does not save bytes, retain the old plaintext
write path. Thus the codec does not silently reject sources previously admitted
by the domain. Decoder envelopes must independently satisfy the finite ceiling.

Reject unknown/enlarged envelope shapes, invalid size/order/hash headers, invalid
base64, incomplete, concatenated or trailing compressed streams, mismatched size
or SHA, duplicate JSON keys, nonfinite JSON, nested codec markers and unexpected
domain shapes. Bound decompression by the validated declared length plus one byte
and the independent absolute ceiling before JSON parsing; never flush an
unconsumed stream without a bound. Error codes contain no source/payload values.

JSONB itself removes duplicate physical JSON object keys before ORM processing;
the decoder cannot recover evidence of already-normalized input. The controlled
encoder builds a unique-key dictionary, and duplicate keys in compressed domain
JSON are rejected explicitly.

## Compatibility and migration

Existing plaintext v1/v2 native and PDF details read unchanged. Already published
plaintext v3 roots also remain valid. No published row is rewritten. Raw source
bytes, canonical text/offsets, full OMML trees, node/child/span identities, scope,
artifact tree/membership hashes and source policy remain domain-equal after decode.
Rebuild receives the original domain artifact and uses existing validation.

Alembic0017 records reader support for the new physical storage representation,
without changing SQL types or rewriting existing rows. Downgrade refuses while
encoded rows remain, preserving their complete source data; an empty database
can downgrade and upgrade normally. PostgreSQL
continues to contain the full business truth; no external blob, sidecar service
or new infrastructure is introduced. Database dumps retain the envelope and remain
private source-bearing artifacts. Raw SQL diagnostics must distinguish physical
storage JSON from the decoded domain view.

## Alternatives

Raise statement/task/lease limits: rejected because it weakens the existing
operational bounds and does not reduce the oversized root. Drop formulas or
locators: rejected because it changes evidence coverage and identity. Move source
sidecars into LocalBlobStore: rejected for this repair because it adds a separate
business-read dependency and an additional authority/availability contract. Add
fake structural nodes as storage shards: rejected because it changes hierarchy,
hashes, reader semantics and row accounting. A new sidecar table is unnecessary
for the measured case and would require DDL and broader reader changes.

## Validation and practical limits

Local trusted size probing reduced the measured root to about 4.92MB of base64
JSON and proved exact dictionary/content-hash restoration. Controls include
corruption/bounded expansion, old plaintext compatibility, exact synthetic OMML
draft/citation restoration, unchanged JSONB DDL, SQL-key coercion and an actual
owner-bound PostgreSQL JSONB sort/read/write check at the unchanged 10s setting.
A real original-root SQL insert including encoding took1.468s and read including
decoding took2.844s under the unchanged10s statement setting. A separately frozen
full Word product attempt reached READY/PUBLISHED with42,606 atoms and13,519 indexed
children, actual E5/Qdrant/BGE retrieval and exact native quote/formula readback.
Provider phases, paid calls and QueryRuns were zero. The complete READY database
dump was retained before exact owned test DB/index cleanup. Populated0016->0017
upgrade preserved the root hash, all3,222 trees and row counts; encoded downgrade
was refused without data loss. These measurements are local receipts, not a
general performance guarantee or Transfer-answer quality certification.

The codec does not shrink full NodeView API responses: decoding still reconstructs
the roughly 80MB domain root. One local observation took approximately 2.4 seconds
to decompress and parse. Navigation summaries, response size and query latency
are separate work; no performance or Transfer-answer success is inferred here.
