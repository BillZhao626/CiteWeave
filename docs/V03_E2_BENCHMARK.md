# E2 Development Benchmark register and Gold contract

2026-10-10. Authored before Provider responses. New Gold is **PROVISIONAL**;
Human Gold review, Judge calibration and independent confirmation remain pending.
This document describes construction and scope; actual execution and observed
quality belong to the separately frozen E2 receipts/report.

## Finite batch and source depth

The executable authoring register contains60 task families and68 task turns:
52 single-turn families and8 actual two-turn closed-loop families. Each follow-up
depends on its own real accepted initial product turn. A failed or unaccepted
prefix cannot be replaced with a fabricated answer or fixed history. There are
no5–8-turn families, repeats, independent Confirmation or Challenge executions.

Dataset version2 corrects a predispatch adapter defect in version1: the authoring
adapter counted a prior user message and assistant answer as two history units,
but the existing Runtime contract counts their single accepted durable Turn.
Version1's pilot admission failed with `e2_closed_loop_lineage_conflict` before
any paid dispatch. Its frozen manifest, candidate commit and failed log remain
immutable. All8 follow-ups now declare one prior accepted Turn, with metadata
`task_authoring_version=2`; initial tasks retain authoring version1. The fixed
`evaluation-task-v1` schema revision is unchanged. Gold semantic content,
questions, source ranges and rubric thresholds are unchanged, and new review
applicability binds the corrected Task bytes. A regression builds all68 tasks
and admits both the full plan and16-turn pilot through the actual Runtime mode
validator, while retaining rejection of the original count and reversed order.

The initial60–100-family interval was a construction planning range, not a
statistical adequacy claim. These60 families were individually authored around
operational decisions, conditions, exceptions, source identity and scientific
interpretation. No task was added from observed model success/failure. The
200-family medium-term target remains a separate acquisition/review objective.

| Frozen source | Physical pages | Authored family allocation | Substantive use |
| --- | ---: | ---: | --- |
| RFC2119, March1997 |3|6| Requirement force, justified exceptions, optional-feature interoperation, imperative limits, security explanation, attribution |
| RFC3339, July2002 |17|10| Two-digit reception, unknown offset, ordering conjunction, hour/profile boundaries, leap seconds, case, historical zones, rare options |
| NIST SP800-145, September2011 |7|10| Independent5/3/4 counts, consumer-control boundaries, location abstraction, qualified elasticity, metering, private/public/hybrid taxonomy |
| USGS Circular1301,2006 |16|8| Construction chronology, unit-comparison exceptions, sediment decline, observation/hypothesis separation, velocity contrast, seasonal sampling bias |
| RFC9111, June2022 |35|16| Cache-key construction, freshness precedence/equality, authenticated reuse, no-cache/no-store, must-understand exception, Vary, incomplete content, validators, stale errors, privacy, private fields, directive semantics |
| RFC2616, June1999 |177|4| Historical/current Warning, query freshness, invalidation host/origin boundary and global invalidation limitations |
| USGS FactSheet2007-3034, April2007 |4|6| Drought baseline, rainfall/streamflow yield, reservoir time scales, cumulative consumptive accounting, groundwater share, pumping conditions |

Allocation is by primary authoring family, not disjoint source membership.
Cross-document tasks include RFC2119/RFC3339, RFC2119/NIST, and RFC2616/RFC9111.
The corpus contains3 domains and3 publisher groups (IETF/NIST/USGS). Because
cross-document tasks connect IETF and NIST, the actual conservative source graph
has only2 connected components. Neither7 documents nor60 families proves60
independent observations. Publisher groups, connected components, families,
turns and repeats must be reported separately. No view-level binomial interval
or broad cross-domain population claim is justified by this quota sample.

Difficulty is declared before outcomes:35 hard,22 intermediate and3 basic
families. A hard designation indicates conjunctions, conditional exceptions,
cross-source interpretation, historical/current distinction, or scientific
scope/structure; it is an authoring proposal requiring Human audit. Follow-ups
retain their family difficulty and do not increase independent-family counts.

## Source acquisition, rights and excluded candidates

Original source bytes, extracts, page renders, index bindings and review packets
stay ignored under `.runtime/evaluation/e2/session-20261010/`. The supported
source manifest freezes each original SHA256, edition label, provenance, local
path and rights tag. Existing RFC2119/RFC3339/NIST/USGS1301 bytes are reused;
their old Gold and receipts are untouched. Existing exposed RFC2616 is a
historical reference, not a revived product policy. Its current comparator is
the separately downloaded [official RFC9111 PDF](https://www.rfc-editor.org/rfc/rfc9111.pdf).

The [RFC Editor use policy](https://www.rfc-editor.org/series/rfc-use/) grants RFC
use subject to the [IETF Trust provisions](https://trustee.ietf.org/documents/trust-legal-provisions/),
including restrictions on modification. Original RFC documents and notices are
preserved; authored questions and paraphrased candidate facts do not purport to
amend a standard. Raw RFC files and extracts are excluded from publication.

NIST SP800-145 itself states that it is not subject to copyright and requests
attribution. The [NIST publication licensing policy](https://www.nist.gov/open/license)
also distinguishes employee-authored publications from third-party materials.
Credit: Peter Mell and Timothy Grance, *The NIST Definition of Cloud Computing*,
NIST SP800-145,2011, [DOI](https://doi.org/10.6028/NIST.SP.800-145).

[USGS policy](https://www.usgs.gov/faqs/are-usgs-reportspublications-copyrighted)
permits USGS-authored information with credit while retaining third-party
exceptions. Credit: Dale W. Blevins, *The Response of Suspended Sediment,
Turbidity, and Velocity to Historical Alterations of the Missouri River*,
[Circular1301](https://pubs.usgs.gov/circ/2006/1301/pdf/circ_1301.pdf),2006;
Mark N. Landers and Jaime A. Painter, *How Much Water Is in the Apalachicola,
Chattahoochee, and Flint Rivers, and How Much Is Used?*,
[FactSheet2007-3034](https://pubs.usgs.gov/fs/2007/3034/),2007. Only authored text
supports Gold. Photos, maps and third-party graphics are neither redistributed
nor treated as necessary visual evidence. The fact sheet contains multi-column
prose, plots and diagrams; its selected claims are stated explicitly in prose.
Original PDF SHA identifies the exact acquired representation rather than
assuming that a stable URL never receives an editorial update.

USGS Circular1139 was acquired from its official source but failed the unchanged
production parser with `unsupported_glyph_to_codepoint_mapping`. It remains in
`sources/source-register-all.json` as a prefreeze excluded source. It contributes
zero READY documents and zero scored task turns; the parser limitation remains
visible. Initial HTTP403/download404 attempts were acquisition failures, not
quality results. The accessible fact sheet was selected and authored before
task freeze; no product parser or Gold was tuned to accommodate the failed PDF.

RFC7234's official/ETSI PDF attempts returned404; that proposed asset was not
adopted. A preliminary public RFC8174 discovery was withdrawn when filename
inventory identified existing holdout custody. No holdout file or sealed task
content was opened. The public discovery is retained as exposure history, and
no new unseen-source or Sealed claim is made for that source.

## Necessary aspects, exact evidence and review

`e2_benchmark.py` binds candidate Gold to actual PostgreSQL READY readbacks using
the existing Task/Dataset/Gold/Aspect/SupportGroup/SourceRange contracts. There
is no second production retrieval/generation implementation. Source hashes,
edition labels, parser revision and79 independently authored canonical clause
hashes fail closed on drift. SourceRange includes immutable DV/canonical/parser,
physical page, literal block offsets and quote hash. The79 guards also retain an
author-affiliation clause that is not required by any task. Multiple ranges in one
alternative are AND evidence. Equivalent title/author text on two Circular1301
pages is an explicit OR alternative rather than a requirement to retrieve both.

Each task retains family, source cluster, edition, difficulty, necessary evidence,
answerability, capability tags, exposure, Gold status and variant lineage.
Counts5/3/4 have three independent necessary aspects; the three Authorization
exceptions likewise have independent aspects. A candidate reference is not a
single catch-all answer-requirements label. Conditions, provenance, numerical
scope and limitations are represented explicitly. Unsupported requests in
partial questions create separate refusal/over-answer review obligations.

Unanswerable proposals have no fabricated positive evidence or successful
finite-support denominator. Absence requires inspection of the complete frozen
scoped edition; until Human review, scope-relative refusal quality is provisional.
Question-authored false premises and irrelevant notes are controlled exposed
diagnostics. They do not amend source text. The noise/metamorphic-labelled view
has no separately executed equivalent clean view, so it cannot establish a
paired metamorphic effect or robustness estimate.

Science PDF pages were rendered and inspected against original prose. The
production glyph parser sometimes interleaves adjacent columns and graph labels
in an otherwise exact canonical line. The current range proposals preserve
those literal lines rather than repairing or reordering product evidence.
Consequently finite character coverage can be conservative and cannot be read
as a minimal semantic-support measurement. Original page review is mandatory
for the science packets. Parsed glyph identity does not establish layout fidelity.

All68 new Gold entries remain PROVISIONAL. No old Human approval is inherited,
no Human identity/submission is generated, and no independent reviewer or
arbitration is invented. Candidate correctness/completeness/support judgements
must be reported apart from any future reviewed formal scores. Human queue
priorities are all partial/absence/negation, version conflicts, multi-hop,
scientific scope, and all actual closed-loop outcomes. Review must preserve
disagreements and create new label versions rather than overwrite this freeze.

One prefreeze authoring correction removed the Harvard affiliation from the
`source-ownership` task's necessary aspects: its unchanged question asks for
source organizations, so IETF/NIST attribution and the unsupported GPU request
define its obligations. This compatibility repair occurred before paid dispatch
or outcome observation. The unused original affiliation clause guard remains
retained among the79 source checks; no source text or product behavior changed.

## Pilot and campaign admission

The pilot is preselected12 families/16 turns, at most32 RAG physical dispatches
when each turn has Interpretation and Generation. It includes known E1-B Pack
loss locations, normative integration, four real two-turn families, refusal,
version boundary, conditional exceptions and science structure. Selection is
declared by `PILOT_FAMILIES`; it is not a best-of subset. All60 families/68 turns
are the finite Development campaign denominator, with no replacement of errors.
Pilot turns are reused as their already planned campaign executions, not
silently repeated. Provider admission, cost reservations, UNKNOWN, deadlines,
Acceptance and stopped-resource restoration belong to the E2 execution contract.

New source/model/Prompt/ranking/task/Gold or execution-code identities require a
new experiment; a changed experiment cannot overwrite old outcomes. The review
queue and finite trace diagnostics can support the next Agent task contract, but
this authoring batch alone establishes neither semantic accuracy nor Agent entry.
