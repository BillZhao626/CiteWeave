# ADR 0112: Self-contained native math source expressions

Status: Accepted; synthetic lifecycle and one full official Word local acceptance verified.

## Context

The native Office adapter preserves complete OMML trees, including run properties,
attributes and source characters. Serializing repeated JSON keys and repeated run
properties into retrieval text can exhaust the existing 20,000-child document bound.
The actual locally retained official Word source hit 46,998 children. Increasing
the limit, flattening mathematical text, dropping properties or truncating the
source would not solve source fidelity.

## Decision

Add a separately named `docx-structure-v2` profile with parser revision
`native-ooxml-source-locators-v3-local-property-definitions`. Existing
`docx-structure-v1` and `xlsx-structure-v1` continue to use their exact v2 parser
revision and canonical representation. PDF profiles are unchanged. Prospective
GUI DOCX uploads select the new explicit profile; the API retains both names.

Serialize each formula as readable QName source structure, preserving all child
order, node/attribute names, text and tails. The fixed namespace aliases `m` and
`w` are explicit source-syntax rules; unknown namespaces and names remain literal.
Repeated *exact* Word run-property subtrees are declared once within that formula
and referenced explicitly. Definitions are never global or fetched remotely.
Mathematical nodes such as fraction numerator/denominator, subscripts, superscripts,
operator attributes and literal characters are not replaced by property references.
No formula evaluation, glyph guessing, absent-default inference or property loss occurs.

Keep the complete original OMML tree and original tree SHA beside the source
expression and its SHA. Decode the expression back to the complete tree before
accepting it. Bind the expression's exact codepoint range to the complete canonical
paragraph/source unit. The decoder rejects unresolved, unused, duplicate or nested
property references, duplicate attributes and expanded-resource-limit violations.
Both publication and readback also require exactly the declared number of formula
sidecars for every source unit, consistent counts across its segments, unique formula
locators and known source-unit membership. Removing one or all sidecars cannot turn
an incomplete artifact into an apparently valid source view.

The authenticated native-evidence readback may show the complete source expression
and original tree for formulas that intersect the actual quote. This is a distinct
source inspection view. It does not enlarge the quote, alter the citation's span,
make unseen source text part of a saved generation context, or certify mathematical
semantics. A quote that intersects only part of a formula remains a fragment even
when the source inspection view can display the whole formula.

The native UI shows the original quote, exact formula path, complete source syntax,
original tree/attributes and hashes separately. It explicitly says when the quote
does not cover the complete formula. Source syntax is not presented as a rendered,
evaluated formula or a Human semantic-support certificate.

## Evidence and limits

The first exact full-tree expression prototype reduced the measured child count
to 25,391 and still failed the unchanged bound. Its failure is retained. Adding
formula-local exact property definitions then produced 13,420 children in the
prototype. The integrated overlay, including its explicit representation label and
source-unit bindings, produces 13,549 children using the same cached CPU tokenizers.
All 3,222 original formula trees, locators, parsed-part hashes and gap records match
the legacy parse. These measurements establish representation size and identity,
not answer quality, throughput or product READY.

There are 352 formula expressions longer than the unchanged 960-character canonical
segment size. Their segments and 160-character atoms remain explicit fragments.
The largest retained formula expression is 4,870 codepoints / 4,894 UTF-8 bytes;
its complete BGE-token count is at most 3,956 in this measured source. This does not
change any general read, context, parent, child, atom, token or task limit.

The source still contains 1,923 unsupported visual/embedded regions and 173 unevaluated
Word fields; their exact gap records are retained and incomplete units stay excluded.
Literal font-dependent characters and properties are preserved, without a claim that
every font glyph or mathematical meaning has been recovered. Transfer Gold, Human
review, external-body permission and actual 3GPP answers remain separate gates.

The first integrated full-Word admission passed chunking but exposed repeated
Qdrant-client initialization cost: three metadata-only constructions measured
7.04–8.12 seconds each on this host. Reusing the existing verified TLS context
alone still measured3.70–4.55 seconds; omitting the repeated compatibility probe
with that context measured0.021 seconds twice. These are local constructor
measurements, not an end-to-end throughput claim. The attempt was intentionally
stopped through the existing owned lease/fence transition, retaining1,824 private
points and its terminal failure/cleanup receipt; it was never marked READY.

The write adapter now matches the existing query transport's verified TLS and
explicit environment-proxy policy. Its initial client retains the compatibility
probe, while each write batch omits the duplicate probe. Every batch still creates
and closes its own client with a freshly checked remaining network/ownership
budget. Reusing a client with a stale timeout and passing unsupported per-upsert
timeout arguments were rejected. No payload, vector, fence, ranking or capacity
changes accompany this repair. Synthetic deadline, ownership, payload and failure
cleanup controls pass; a fresh full-Word product identity must establish the result.

## Alternatives

Keep full JSON: preserves identity but is the measured source of excessive children.
Use only full-tree QName syntax: exact but the measured 25,391 children still exceed
the bound. Drop formatting or concatenate `m:t`: rejected because fonts, operator
attributes and mathematical grouping can carry source meaning. Use a shared style
dictionary: rejected because an isolated formula would depend on unseen context.
Raise capacity or truncate: rejected because these weaken frozen bounds or source
coverage. Render into guessed plain notation: rejected because it changes source
representation without a proven mapping for all encountered constructs.

## Migration and validation

No schema DDL is needed: profile, artifact details and native sidecars already use
the existing immutable JSON structures. New processing requires a new immutable
DocumentVersion/profile and artifact/index identity. Rebuild of an old published
artifact keeps that artifact's original parser/offsets; it does not migrate it in
place. Original bytes, old versions, published artifacts and citations remain valid.

The API adds a typed native-math source view with an empty default for older data.
Regenerate OpenAPI/frontend types together. Actual owned ingestion, fenced READY,
local E5/Qdrant/BGE, native authorization/readback and browser verification are still
required for each real material. The integrated synthetic DOCX/XLSX product test
has exercised these paths and rebuild without reparse, with zero Provider phases,
paid calls or QueryRuns. Browser inspection verified the exact formula view and
fixed mobile min-content overflow. A separately frozen full official Word acceptance
then committed READY with42,606 canonical atoms and13,519 indexed children. Local
E5/Qdrant/BGE produced an undegraded2,004-token evidence pack, and authenticated
native readback matched the original immutable source. Its long-formula control
kept a160-character quote distinct from the complete1,714-character source expression.
The published database snapshot was retained before exact owned-resource cleanup.
No external answer or Transfer quality success is inferred from import and readback.
External model-body policy stays disabled for every native Office profile.
