# ADR 0108: Native Office ingestion with immutable logical source locators

Status: Development implementation. Actual product acceptance and Transfer answer
quality must be verified separately; this ADR grants no model-use or publication rights.

## Problem and decision

Already acquired official TS38.212 PDFs contain Type3 glyphs without a verifiable
Unicode mapping. The product previously rejected those PDFs and accepted only
PDF uploads. A same-version official Word original and existing RAN1 DOCX/XLSX
members are available locally. Guessing glyphs, flattening math, converting to an
unrelated PDF, or silently dropping Office objects cannot repair source identity.

Add opt-in `docx-structure-v1` and `xlsx-structure-v1` profiles to the existing
logical Document / immutable DocumentVersion and fenced ingestion workflow.
Validate native MIME, OOXML main content type, internal package relationships,
ZIP paths, duplicate/encrypted entries, byte/inflation bounds, CRCs and XML limits.
DTD/entities and macro packages are rejected. Office code, external relationships
and spreadsheet formulas are never executed or fetched.

The parser preserves XML-defined literal text, paragraph order, table coordinates,
sheet/cell identities, exact formula source and separately labeled cached results.
OMML is represented by an explicitly versioned source-tree syntax with its parsed
tree, attributes, node order, text, tails and hashes retained. This is not a claim
that a PDF glyph was recovered or a formula was semantically interpreted. Unknown
font mappings, embedded/OLE/visual content, unresolved tracked changes and missing
formula material remain explicit coverage gaps. Canonical supported text remains
inspectable; incomplete regions are excluded from retrieval membership. Source-wide
gaps remain recorded and visible rather than counted as supported rules.

Native locators identify real package parts and paragraph/table/sheet/cell paths,
with part and container SHA. Office sources have `page_count=0` meaning physical
pages are NOT_APPLICABLE; no logical unit is called a PDF page and no boxes are
invented. The existing structural pipeline publishes source-bound atoms, children,
index identity and sealed native sidecars only in its existing durable READY commit.
Rebuild reads the frozen canonical/structural material without reparsing the source.

The new parser identity is `native-ooxml-source-locators-v2-segmented`. Long native
source units use explicit canonical segments of at most 960 codepoints; original
part/XML path, full representation SHA, complete unit length and segment ranges
remain recorded. This prevents repeating a very long paragraph in every 160-character
atom's durable block JSON. Joining all segments must reconstruct the exact original
canonical representation and hash. Quote offsets are relative to the canonical
segment and expose their corresponding complete-source-unit range. A source-tree
fragment is never certified as a complete formula merely because its bytes are
preserved; the full AST/segment set and later semantic review remain necessary.

## Permission and product boundary

Every native profile durably records `provider_outbound=false` and an explicit
local-only source-processing policy. Local parsing/indexing and original-source
inspection do not establish permission for an external model or redistribution.
The `local-review-only` license selection explicitly expresses this limited local
processing assertion; the old PDF license set is unchanged. Even another native
license label cannot remove the profile's model restriction. Production Provider
boundaries must enforce the actual immutable source policy for prepared content,
history and Agent observations; a harness convention is insufficient.

The existing authenticated content route returns native MIME and exact original
bytes as an attachment. A new authenticated native-evidence route validates the
workspace, published artifact, source version, canonical block, exact span and part
locator before returning the quote and coverage state. PDF evidence behavior stays
unchanged. Native UI renders logical source coordinates and explicit gaps, never a
fabricated physical page or recalculated spreadsheet value.

## Bounds, alternatives and migration impact

The native representation input limit is 10,000,000 characters, independently
declared in the new profiles. It is based on a local measurement of the already
acquired official Word source: 7,973,440 characters of preserved text/math syntax.
The first 5M candidate rejection remains recorded. This changes no PDF, query,
Anchor, ranking, model-context or task limit. Package bytes remain bounded to
32MiB, inflated parts to 256MiB, a single part to 64MiB, and XML/part/cell counts
are independently bounded. Existing structural child/token limits remain intact.

Rejected alternatives include guessing Type3 mappings, treating Word as the same
physical PDF source, stripping equations/objects, evaluating Office formulas,
publishing a second knowledge platform, or treating local parse success as READY.

Migration 0016 adds immutable `source_metadata` JSONB to DocumentVersion. Existing
versions receive an empty object, explicitly UNCLASSIFIED, rather than an inferred
authority. Registered classification requires a source-manifest SHA and records
that it is not independent Human Gold. A database trigger prevents later changes;
changing source registration requires a new source version. Metadata participates
in new upload idempotency identities; omitted metadata retains historical identity.
Format policy remains in the existing immutable Version profile JSON, and native
locator/coverage/math sidecars are sealed in existing structure-node details.
Source registration grants neither external model nor redistribution permission.
All prior PDF profiles and citation-offset identities retain
their existing definitions. Rollback stops new native uploads; existing native
versions remain immutable and must not be read by a PDF-only older application.

Validation includes original synthetic OOXML controls, package/identity tampering,
formula/cache separation, coverage exclusions, no fake geometry, native source scope,
auth/MIME and PDF regressions. Actual owned PostgreSQL/Qdrant READY, local E5/BGE,
rebuild and browser inspection are required product acceptance evidence. Human Gold,
authorized real Transfer answers and independent Test remain separate requirements.

Actual isolated local-service acceptance passed for the original DOCX and XLSX
fixtures: upload, immutable source metadata, fenced READY, real local E5/Qdrant,
BGE, authenticated exact native spans, effective duplicate delivery and rebuild
without reparsing. Conversation, Agent and Query restricted-source controls made
zero Provider/accounting calls and created no Provider phases or Query reservation.
This executes the worker business function directly, not Redis/Celery delivery.

The first full official TS38.212 v19.4.0 Word acceptance failed honestly at the
unchanged 20,000 retrieval-child limit before READY/index publication. Parsing
7,973,440 canonical characters and 75,659 preliminary atoms did not establish a
successful product ingestion. Its original failure and owned-resource cleanup
remain retained locally. No limit was increased in response. The independent
RAN1 contribution and formal Transfer answers still require actual acceptance;
they cannot inherit the synthetic result or a parser-only preflight.
