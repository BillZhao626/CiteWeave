# ADR0034 — Real evidence, review packets and component observation adapters

2026-10-09 · IMPLEMENTED for Owner-authorized E1-A; Human architecture review
pending. No migration, business semantic or product ranking/Prompt change.

## Problem

An immutable Gold SourceRange can be jointly covered by multiple atoms or
contained in a larger atom. Equating it to one retrieval child/span misses valid
support and can turn overlapping representations into an incorrect AND
requirement. Source labels and substring lookup cannot select a unique edition,
canonical block, authorized DV or READY index. Candidate/Pack readbacks alone
also cannot establish full branch execution, BGE availability or model input.
Reviewers need readable originals and explicit decisions, not JSON-only proposals.

## Decision

Reuse E0 Task/Gold/metric registry/receipts/certification/ArtifactStore and existing
SourceRange/SupportGroup/Aspect, evidence.bind/resolve, support range-union logic,
StructuralRetriever/StructuralCandidate/EvidencePack. Add only evaluation adapters:

- Read explicit source-hash/edition/canonical/parser/scope/DV/index bindings from
  PostgreSQL plus LocalBlobStore; verify committed READY/PUBLISHED, stored canonical
  geometry, physical spans, structural artifact metadata and captured-index drift.
  Offline snapshots are separately labelled UNVERIFIED for durable readiness.
  Durable resolution requires PG readback by default; repeated source IDs/versions
  fail ambiguous, never fuzzy-match repeated text.
- Preserve original exact ranges and all intersecting product witnesses. Stage
  coverage unions materialized source-relative ranges, keeps AND within
  alternatives / OR between alternatives and AND necessary groups per aspect.
  New range metric IDs do not redefine E0 atom metrics or historical ranking.
- Observe supplied existing structural retrieval once. Retain per-index parallel
  Dense/BM25 ranks, full RRF and top20 pool, BGE identities/ranks and available
  batch timings, Pack expansion/decisions, serialized model-context presence.
  Partial exports are incomplete by default; wrapper success attests observed
  retrieval completion. Serialization presence does not claim Provider dispatch.
- Export local-only HTML/JSON Human packets with source/rubric identities and
  full scoped text; blind proposals separately. Decisions bind exact packet,
  Gold and rubric. Distinct owner-attested humans and third-person adjudication
  are governance inputs, never synthesized. Gold changes create new versions.
- Adapter-only certification uses E1A_PROVIDER_FREE / source-range-review-v1;
  E0 controlled-product preflight rejects that profile. Source/fixture/config
  hashes still bind exact bytes and dependencies; no new paid authority exists.

## Alternatives

1. Clip/replace original Gold to match current atoms: easier equality, but changes
   frozen offsets/necessary support and invalidates honest retrieval measurement.
2. Fuzzy substring/name search for a version: tolerates parser differences, but
   ambiguous duplicates/editions/authorization cannot be resolved safely.
3. Rebuild retrieval or adopt another evaluation runtime: easier broad observability,
   but risks different ranking/context/ledger semantics and extra infrastructure.
4. Add Gold/review tables/API now: useful for concurrent annotation, but requires
   access-control/lifecycle/migrations beyond this bounded local foundation.

## Migration and limitations

No Alembic/schema/API/generated frontend/runtime/ranking/Prompt/Acceptance/ledger
change. New local artifacts stay ignored and exclusively created; partial output
is retained/quarantined rather than overwritten. Certificates are checksums, not
signatures. No new framework/dependency or business state authority.

PG fixtures create/drop only UUID databases and may populate explicit test index
metadata without an external collection. That verifies durable adapter behavior,
not real ingestion/Qdrant/model quality. Full E5/BM25/Qdrant/BGE with representative
real documents, new Human Gold, semantic controls and Judge calibration remain
UNVERIFIED until actual evidence exists. This task cannot satisfy those conditions
using synthetic labels, nor promote historical exposed material to confirmation.
