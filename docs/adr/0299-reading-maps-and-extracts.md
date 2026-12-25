# ADR 0299 · Start at the document and drill into its sources

Local reader candidate. Follows ADRs 0297 and 0298.

## Motivation

The document outline and the local interpretation serve different purposes. On a lengthy meeting record the old overview extracted two isolated conclusion lines. A comparison put a study on one subject beside a different technical decision. A user asking about an exception had to reread a long paragraph twice. Uploading a document also required a detour through another workspace surface.

## Changes

* Give the reader its own local-only intake dialog, backed by the existing upload endpoint, immutable profiles and shared serializer. Send one idempotency key per selected file and keep it on an in-dialog retry. The regular upload form retains its license options. A successful upload creates a job. The reader uses the server-confirmed READY version for reading. Only the user elects to use those new versions as the next scope.
* Scan eligible authored titles in order. An equal or higher level closes an area. Count nonempty readable body blocks excluding tables, with nested areas included in their ancestors. Show up to four largest non-overlapping roots. A dominant root also gets up to three visible child links. These are navigation limits. The counts describe coverage, not importance. A heading can prefill a question if it is unique and fits verbatim in a quoted topic. The user can change the question and must explicitly send it.
* Prefer a complete statement for an overview and retain a distinct unresolved item when available. Scope-specific reading continues to preserve entire qualified lists. A comparative lead needs a uniquely supported common attribute, additional shared subject evidence and compatible directions. Otherwise show separate attributed statements. No statement is inferred from an absent match.
* Render source text directly for an unannotated lead. The journal stores its ordered label sequence. The authenticated resolver rehydrates every full block on each read. A restated exception can lead with its checked sentence only when the current filters match that sentence. Display its full original interpretation in the evidence group.
* Preserve a unitless bound, subject, exclusivity and the difference between studying feasibility and planning execution. A separate repair can address failed fields and translate detached open issues under their own keys. Newly invented parenthetical abbreviation expansions fail closed. These checks establish limited invariants, not semantic equivalence. Keep the originals accessible.
* Move the final choice of claims after annotation. One renderer serves both quoted and translated items. Remove the previous comparison of unrelated label lists.

## Alternatives, storage and rollback

A frequency-based central sentence favored administrative notices in a large record. A long-form excerpt tended to lose caveats in compression. Picking the whole shortest sentence can hide necessary conditions. The candidate keeps a concise complete statement when available and the full qualified group otherwise. It does not run a text generator on demand.

New response fields default to empty or absent for existing committed readings. The request fingerprint and stored payload hashes remain unchanged. Regenerate the OpenAPI types. No schema migration after 0025. Disabling notes prevents reuse on future turns. Roll back the reader application without removing the journals. Check additive fields and pipeline identifiers before serving newer histories with any older client.
