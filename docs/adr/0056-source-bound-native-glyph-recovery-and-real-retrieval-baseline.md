# ADR 0056 — Source-bound native glyph recovery and real retrieval measurement

2026-10-16. Accepted for the Owner-authorized local Development task; production
defaults, paid execution and publication are not authorized.

The fixed RFC9000/9001/9002 PDFs fail structural parsing because six CIDs in an
embedded `NotoSerif-Bold2` subset map explicitly to U+FFFD. Each PDF uses the six
glyphs twice in the final-page author role. The actual pages (151/52/42), original
content streams, Identity-H/CIDToGIDMap, complete font bytes and ToUnicode streams
were examined. Rendered outlines read `EDITOR`; no normative body text is affected.
The subset lacks a Unicode cmap, so a general font fallback cannot establish
unique characters. Native warnings about other malformed CMap ranges remain
visible; the recovery does not suppress them.

Introduce opt-in `telecom-protocol-pdf-v2` with parser identity
`glyph-structure-v3-rfc-editor-map-v1` and a corresponding normalizer identity.
The recovery requires an exact allowlisted original PDF SHA, expected page count,
font bytes SHA, ToUnicode SHA, Identity-H and Identity GID mapping, unique font,
and original U+FFFD at CIDs 4–9. Only then map those CIDs to literal uppercase
`EDITOR`. This is a narrow manually verified font adapter, not general OCR or
automatic inference. Any different source or unsupported character still follows
the existing fail-closed parser. Source PDF bytes and source Gold offsets remain
unchanged. Old v1 profiles retain both behavior and identities.

Alternatives: deleting the author line would silently lose source text; accepting
U+FFFD would weaken citation integrity; replacing the PDF would change corpus
identity; applying OCR or guessing from answers would not establish literal
evidence. A general font outline resolver needs separate design and is unnecessary
for these six proven glyphs. The allowlist must not be extended by matching names
or neighboring words alone.

No durable schema migration is needed. New profiles produce distinct immutable
DocumentVersions, canonical hashes and structural artifact/profile hashes through
the existing ingestion lifecycle. Existing versions are never reinterpreted.
The API accepts the explicitly selected v2 profile; OpenAPI/types are regenerated.
No profile is selected by default. Five already supported PDFs retain exact
text/geometry under the new normalizer, but their identity hashes are intentionally
different. All eight PDFs and all 110 precise ranges were checked with the new
parser, including deterministic repeats; this is physical verification, not Human
Gold certification.

The real baseline uses existing guarded owned PostgreSQL lifecycle, product upload
and ingestion, Qdrant payload verification, StructuralRetriever, local E5/BGE,
EvidencePack and Evaluation Core observation seams. Labels are projected only on
the scoring side. Branch ranking remains per collection because raw BM25 scores
are scoped to each index; RRF/BGE rankings are global within the actual query
scope. Exact span-overlap defines binary child relevance, with unique-child
Recall/MRR/nDCG; complete range and AND/OR aspect support are separate metrics.
Unmapped or unexecuted tasks remain in the execution matrix and are not scored.

After the frozen baseline, at most one pool20→60 experiment may run if actual
traces show exact evidence lost at that cutoff. All other settings and data
identities remain fixed; the candidate is default-off. No generated answer,
Human assessment, Judge or autonomous Agent success is implied by retrieval.
