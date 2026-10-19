# ADR 0076: Opt-in direct complete atom JSON validation

Status: Experimental, default off (2026-10-19)

The v6 local control retained one binding timeout before seed counting. Actual
PG-only profiles of six previously executed recall pools read 1,005–1,223 atoms
per complete parent set. Both PostgreSQL/JSON decoding and immutable source
validation materially contributed. These are local component measurements, not
answer-quality or end-to-end latency results.

Add an explicit `structural_navigation_direct_atom_json=False` setting and
`navigation-v7` evaluation profile (v6 plus this reader). The repository projects
the same five ChunkRow columns, casting the two complete JSONB values to text.
Pydantic directly parses each entire EvidenceSpan and Block, including every
character box. The existing common scope/source/text/identity checks and
`resolve_span` still run for **every** atom in the complete bounded parent set
before any model-facing unit is returned. The 2,000-atom limit is unchanged.

Only the duplicate conversion of those already validated JSON strings into
Python mappings is deferred until the corresponding row property is used. A
request-local frozen projection retains exact raw strings; its cached properties
decode the original mappings, preserving omitted defaults and original values.
There is no source cache across requests, alternate quote authority, connection
decoder override, metadata-only evidence, or partial source validation.

Alternatives considered: two-phase grouping from unvalidated parent hints would
require new boundary and tamper proofs; increasing binding deadlines would hide
the cost; keeping all parsed corpus bindings in memory previously created memory
pressure and does not validate each current request. This smaller adapter change
preserves all existing source validation and unit/Pack selection semantics.

No migration, schema, API, indexing, default behavior, prompt, ranking, offset,
scope, model, deadline or token/byte budget changes. Older profiles keep their
original ORM reader. Validation must compare actual complete row content, derived
units, model input and Pack/candidate states, and retain all failed states.
Local timing alone cannot authorize paid full33 execution or a release.
