# ADR 0078: Owned scoped evaluation binding catalog

Status: Opt-in evaluation adapter; actual eight-source legacy identity and four complete task scopes verified (2026-10-19).

The real execution harness eagerly retains all8 complete physical source bindings
and repeatedly expands their geometry into Python mappings/whole JSON strings
for the corpus identity of each turn. This is evaluation overhead, not product
answer quality. Actual available memory was approximately3.2GiB after starting
the pinned local models. It can confound finite retrieval/deadline measurements.

Add optional `--binding-metadata` to the existing release runner, restricted to
the ignored release root and the exact original eight source IDs. Metadata is
only an expected-identity input. In an ownership-verified disposable PostgreSQL
database, capture reads each complete current published binding with the existing
`load_pg_binding`, including immutable canonical blobs, all Block/Span geometry,
scope, quote, version and index checks. Nothing is admitted from metadata alone.

The catalog retains only explicit metadata references and full-body hashes.
Its corpus SHA is the **exact existing canonical JSON byte identity of the full
ordered binding list**, including the final newline. A binding-specific bounded
JSON iterator uses the original native models, JSON encoder and sorted keys;
it does not materialize a full corpus mapping/string. Unsupported types,
serializers or excluded fields fail rather than silently change the identity.
Authored controls must compare exact old/new bytes, Unicode, float formatting,
UUIDs, tables, full geometry and1/2/8-source identities.

For each actual task, the adapter explicitly loads only that task's complete
bindings from current owned PostgreSQL and compares every full-body identity
with capture. The original EvidenceResolver and existing current-PG verification
still receive complete ProductEvidenceBinding objects and retain all validation.
Metadata references have no blocks/spans and cannot stand in as evidence.
No cross-task native body cache is retained. Source membership/order and the
global identity fields of existing execution records remain unchanged.

The eager loader remains the default. Alternatives rejected: retaining all
geometry or a cross-run cache preserves memory pressure; metadata or a fake lazy
Pydantic binding risks masquerading as evidence; changing to metadata-only hashes
would alter the execution identity meaning. This is an adapter to existing
evaluation/owned-database mechanisms, not a new evaluation platform.

No business migration, source offset, product retrieval algorithm, API, prompt,
scope, ranking, model or limit changes. Actual eight-source corpus equality and
current-index/body-drift rejection must be proved before using it for paid E2E.

Actual controls15/16 proved all8 individual legacy binding hashes and exact old
corpus SHA `91c5a1bc70c6c6270c9a0bb4abea9b2aeba168b6241cb5ac9f662c753fd5bb83`.
Capture retained336MiB working set after completion; this is not a controlled
memory/latency comparison. Control16 peaked at1,813MiB while preserving full
current task-scope reads, original EvidenceResolver and verify_pg_binding. Four
real scope checks and wrong expected-index/body reference rejection passed.
Control15's later DB fault-injection attempt was correctly blocked by the published
index immutability trigger; its original exit1 and missing post-fault receipts are
retained. No trigger was disabled. Control16 did not mutate any database row.
The CLI additionally requires `--binding-corpus-sha256` with metadata and rejects
a changed overall identity before authority/provider admission, including a valid
reordered corpus. No Source/Gold/context substitution follows from these checks.
