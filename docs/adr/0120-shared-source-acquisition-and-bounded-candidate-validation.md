# ADR 0120: shared source acquisition and bounded candidate validation

Status: implemented as explicit candidate capabilities; real answer qualification
and promotion remain unverified. Historical profiles and receipts remain readable.

## Problem and decision

The architecture audit at `f93e32b` identified distinct failures: Agent could not
select the published locators already available to Normal; native Office spans
were constrained by PDF page rules; observed reads could disappear from the final
working set; and optional reviewer edits could damage a correct native draft or
strand it on an invalid/no-op response. Retaining a native candidate alone cannot
make a wrong draft safe to publish. E/G source and output records remain the
authority for those historical outcomes, not this candidate's component tests.

Share authorized physical reads through `source_windows`. Normal's structural
adapter and Agent now resolve the same immutable READY build and exact spans.
PDF windows retain their one-page radius. Native windows verify published OOXML
part/path and original span offsets instead of inventing a PDF page. Native
quotation declarations use `page_kind=native_source`, empty pages and exact
contiguous spans of one original source unit. They do not infer sentence
continuity between unrelated paragraphs or certify entailment.

`SourceAcquisitionTools` is an explicit alternative factory, not a new default
Agent framework or planner. A metadata listing offers actual authorized aliases;
an optional scoped search delegates to the same Normal NavigationRetriever.
An explicit `read_source_location` reads every indexed member of the offered
published subtree, without Dense/BM25/Top-K filtering. The same 64-atom,
6000-quote-byte, 2048-E5-token and 49-child bounds apply. Oversized units are
rejected without clipping. A finer locator or a disclosed gap is required; no
additional model decision, tool allowance, recursive download or scope expansion
is granted. Published membership is not proof that parsing, cross-references or
task semantics are complete. Rebuilt/stale alias identities fail closed.

Existing need-bound whole-read retention and the strict observed-superset fitter
also recognize explicit locator reads. Location metadata survives compaction so
the model can legally select a location it actually saw. Receipts distinguish
actual read, omission, budget rejection and UNKNOWN semantic support. The new
factory can continue after typed optional capability/budget rejection; actual
ACL, scope, stale build and identity errors remain fatal. Historical factories
retain their original selection/replay behavior.

## Generation, finite checks, correction and publication

An explicitly declared `bounded-source-validation-v1` policy separates four roles:

1. Preserve the completed native output under Alembic0019 without changing it.
2. Assess observed citation labels, supported literal arithmetic and explicit
   numeric comparison consistency. A potential contradictory threshold denial is
   an unresolved blocking issue, never an automatically rewritten conclusion.
   General claim/source support and rule applicability remain UNKNOWN.
3. A controlled correction may replace only an unquoted literal arithmetic
   result whose exact rational calculation gives an integer. Its independent
   text/hash and offset/expression proof accompany the original candidate.
   Agent quotation JSON is never edited this way. Unsupported syntax, symbolic
   substitutions, actor/premise inference and general semantic rewrites are not
   authorized corrections. Chained equations are not compared against a mere
   RHS numeric prefix. Quoted source errors are not silently repaired.
4. Publish only text matching a durable eligible assessment under the existing
   authorization, current scope, owner/fence, head and deadline checks. Eligibility
   means **these declared finite checks**, not a certificate that every claim is
   true or that release gates have passed.

For this explicit policy an independently authorized optional reviewer is
advisory. It cannot edit text, confer eligibility or veto an otherwise eligible
candidate through JSON/no-op/BLOCK assertions. Its actual response and rejected
protocol remain observable. No review call is added by default; legacy behavior
is retained for old policies. Provider DISPATCHED/UNKNOWN is still unresolved:
the candidate receipt never permits a resend or bypass of an uncertain phase.

This addresses deterministic responsibility boundaries, not all R3 semantics.
An unsupported authentication explanation, subtle actor/exception error or a
well-formed but false natural-language claim can still escape finite checks.
Real same-condition E2E, claim/source review, Human and independent Test remain
required. No test PASS or replay grants release eligibility.

## Persistence, recovery and compatibility

Alembic0020 adds immutable `cw7_candidate_validations` and a small immutable
`cw7_run_validation_policies` table. Normal declares its policy before generation;
Agent includes it in its preexisting configuration fingerprint. Each candidate
and check revision has one deterministic effective validation identity. Inserts
must match the actual native hash, selected text hash, active parent owner/fence
and deadline. API readback reauthorizes sources and replays the finite check.
Database publication guards reject missing or ineligible checks for declared
policies. No old Run, final, provider phase, Gold or score is backfilled.

Empty downgrade is supported. A populated downgrade refuses to discard receipts;
roll back by selecting the legacy policy/factory for future Runs, retaining data,
and fix forward if necessary. This does not retry an existing Run or grant any
old/expired campaign authority. Historical candidate payloads remain unchanged;
read-only API adds a separate validations list and the UI keeps both original and
corrected candidates explicitly diagnostic until their actual Run publishes.

The existing Evaluation Workspace exposes deterministic stage observations from
hash-bound actual Trace through an authenticated read endpoint. Acquisition and
final-visibility counts do not assert that a missing atom was necessary. Mixed
execution identities or missing stage records stay UNKNOWN. Historical AI causal
annotations are labelled provisional; no second Core, rewritten score, inferred
Human certification or changed denominator is introduced.

## Alternatives and verification

Rejected: freely accepting reviewer rewrites, publishing every saved draft,
silently expanding Top-K/context/tool limits, a new Agent framework, and a new
general semantic engine. None resolves the observed responsibility fault with
an independently verifiable smaller contract. Merely disabling review also
leaves false native drafts unaddressed.

Meaningful controls cover source authorization and native/PDF location identity,
whole subtree bounds, actual final wire retention, false arithmetic, chained
equation protection, advisory malformed/no-op/changed reviews, UNKNOWN no resend,
immutable SQL receipts, publisher refusal without checks, populated migration
preservation and downgrade refusal. Authored mock responses and source-only
counterfactuals verify component behavior; they are not new real-model answers.
Real RFC32+governance and Scheme A 3GPP outcomes remain separate qualifications.

The real retained TS38.212 Word additionally contains 1904 legacy `Equation.3`
objects. The current native parser reports these as unsupported embedded content;
for example the LDPC segmentation variables and maximum-block-size equations
contain such objects. They are not OMML and are not recovered by this change.
An oversized LDPC subtree is independently rejected by the existing atom bound.
Neither a successful Polar unit read nor OMML source-tree readback proves the
legacy equations readable. Scheme A requires a faithful authorized representation
and actual generation validation before it can be called usable. No source gap,
unread formula or pending Human criterion is waived.
