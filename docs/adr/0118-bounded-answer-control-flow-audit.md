# ADR 0118: separate candidate evidence from review and publication authority

Status: accepted for the bounded retrieval correction and suspension of the failed
review route. The candidate/validation responsibility model below is a design
boundary, not a newly implemented semantic validator or publication bypass.

## Evidence and scope

The Owner requested a bounded architecture audit after the real qualification of
3ee042a. Stop new prompt tuning and same-route paid experiments. Preserve the
existing infrastructure, Evaluation Core, source scope, budgets and release gates.
Inspect retrieval/Agent exception propagation and generation/review/publication,
using saved actual requests, contexts, drafts, responses and outcomes. No new
Provider call is needed for this audit.

The two four-task review qualifications retain their original scores. E produced
two finals and one complete PASS; G produced one final and one complete PASS.
G's twelve Provider calls all completed. This does not make its three absent
finals successful or authorize redispatch. The older matched four tasks had two
complete PASS results and four finals. Neither review candidate is promoted.

Read-only ablation of the eight saved executions found seven native candidates.
Nonblind Development inspection identifies four with the necessary content,
including an authentication candidate whose optional source relation is wrong.
One MSS candidate is incomplete; two Agent candidates are wrong. These are stage
annotations, not new product PASS results, Human labels or a safe selection rule.

## Findings at the control-flow boundaries

### Follow-up acquisition attribution (2026-10-29, zero Provider)

The two actual G persistent-congestion queries were reproduced with the original
516-point RFC9002 index snapshot, the same source identities, pinned local E5/BGE,
pool60/paragraph configuration and unchanged four-seed selection. Both seed lists
and complete evidence prompt bytes match the saved actual observations. Historical
Agent branch candidates were not saved: the following ranks belong to this exact
local context reproduction, not an invented historical trace.

The establishing conditions rank fifth and sixth after BGE but are excluded by
the seed-count limit. The duration formula body is absent from both Dense40 and
BM2540 unions for both queries. Its separate multiplier appears in the second
query's union, without the formula body, and is not selected. This exposes two
distinct acquisition boundaries: rule/formula fragmentation before recall, and
condition exclusion after successful recall. Presence of the right document or
an example is not coverage of the governing rule.

Both invalid dual-window proposals target anchors that cannot reach that formula
under either of their proposed single window modes. The actual model subsequently
corrects the parameters and continues. More detailed argument errors alone are
therefore not a demonstrated repair. One authored alternative read from the
already observed E5 example-heading anchor, using adjacent_children=8, succeeds
through the existing authorized application tool. It returns formula, multiplier
and establishing conditions within the unchanged physical bounds, but lacks the
duration introduction. The tool already has this capability; automatic anchor
selection, semantic completeness and a corrected final answer remain unproved.

This control was selected after examining the failure. It is not autonomous Agent
E2E, a retrieval policy to deploy, a new PASS, or permission to enlarge limits.
No prompt, ranking, source index semantics, tool counters or production code were
changed for this follow-up. Original G outcomes and all release gates remain.

### Initial eight-execution audit

1. **Retrieval can terminate before generation.** In G GOAWAY an actual recalled
   HEURISTIC parent is deliberately excluded by physical-unit eligibility. The
   optional expression transform receives its empty derived groups and interprets
   them as corrupt incomplete membership. It raises and terminates the whole
   request. No native generator or reviewer ran for this case. A reviewer change
   cannot resolve it.
2. **Source acquisition and inference can fail before review.** G persistent
   congestion did not observe the governing formula or rule introduction at any
   time, rather than merely losing it from the final working set. The model sent
   two invalid reads with mutually exclusive windows. INVALID_ARGUMENT is returned
   to the model and does not immediately abort the loop; those calls consume its
   finite tool allowance. The native answer then generalizes a numerical example.
   E's native answer had the formula but contradicted its own calculation and the
   explicit loss premise. The same topic therefore has different earliest faults.
3. **A well-bound review can be wrong.** E GOAWAY starts with a correct native
   retry boundary. Its reviewer adds an unnecessary proof condition and removes
   permission from another sentence. V1 accepts the source substrings; v2 rejects
   the unreported edit on replay. Even a fully reported edit would still require
   semantic validation. Edit accountability is not that validation.
4. **A review failure can strand a useful candidate.** E MSS emits malformed
   review JSON. G MSS contains the required content in its native draft, but its
   reviewer requests REVISE while returning byte-identical text. Rejecting the
   revision is correct under the frozen contract. This proves a candidate was
   available, not that a trusted automatic recovery decision was available.
5. **KEEP is not independent validation.** Authentication preserves necessary
   content. E's KEEP misses an unsupported optional source relation. Changing the
   reviewer to read-only would prevent its direct rewrite, but the saved findings
   still include false positives, missed claims and incomplete corrections. No
   new read-only model was executed or shown accurate by this ablation.

## Necessary work and repeated checks

| Boundary | Responsibility | Decision |
| --- | --- | --- |
| Retrieval hit to PostgreSQL atom | Scope, published immutable membership, source/version/hash and exact spans | Keep; a rebuildable index cannot grant source authority. |
| Pack to generation | Same request scope, complete bounded serialized context, actual visible citations | Keep; this checks the actual model input. |
| Native answer | Proposed content and citation references | Preserve exact candidate/context identity; citation syntax is not semantic support. |
| Review proposal | Reported issue and requested edit | A substring/edit proof establishes binding only. No blanket authority to rewrite the whole answer. |
| Changed answer | References and exact edit coverage | Keep while reading the historical experiment; it checks a different text. |
| Final transaction | Current authorization, owner/fence, immutable source resolution and atomic head update | Keep; earlier checks cannot rule out revocation or stale execution. |
| Pure interpretation validation at several seams | Same typed request/decision invariants | Some repeated computation, but no extra Provider call. Not the demonstrated quality bottleneck. |

Deleting repeated-looking citation/scope checks would remove different trust and
time boundaries. A new model Judge at every seam would add expense without fixing
these responsibility gaps. Neither action is selected.

## Bounded implemented correction

Only run the optional expression transform after physical-unit admission produced
groups. An excluded parent remains excluded, without reading more atoms or
asserting complete evidence. Membership, cross-version, source/hash and token
checks for eligible groups are unchanged. Do not catch arbitrary ValueError,
database, timeout or scope exceptions and continue with partially checked input.

The actual G GOAWAY replay uses its frozen branch hits and exact query vectors,
revalidated against an owned restored PostgreSQL snapshot and the pinned local
retrieval models. Before the fix, enabling expressions fails; disabling them
produces a 48-atom Pack. After the fix both paths produce that same prompt hash
and seed-token count. This proves recovery of that retrieval control flow only.
There is no new answer, task PASS, Qdrant search or Provider call.

Optional source-dependency budget refusal already has a typed path that keeps the
entire validated base unchanged and records the complete expansion as not admitted.
Do not generalize this into swallowing unclassified integrity/authorization
failures. Existing Agent DENIED, ambiguous transport and deadline behavior remain
conservative. The invalid dual-window arguments cannot be silently rewritten into
a different tool request or refunded to enable another call.

## Generation, diagnosis, correction and publication responsibilities

Retire the current optional review route from further prompt/schema qualification.
Keep its historical implementations and receipts readable, and keep it disabled
by default. Do not convert malformed KEEP or a no-op REVISE to acceptance, and do
not promote the source fix based on retrieved formula presence.

The next bounded responsibility model is:

- A candidate is immutable proposed text tied to its exact input, evidence,
  source versions and native receipt. Saving it does not publish it.
- Validation produces issue records with their observed support and explicit
  unknowns. It cannot replace candidate text or certify its own semantic accuracy.
- A correction is a separate proposal tied to the candidate and affected issues.
  Applying it needs a validation rule that actually proves the claimed property;
  source substring presence alone cannot do so for normative reasoning.
- Publication chooses an eligible, completely validated candidate and rechecks
  the existing durable scope/fence invariants. Otherwise keep a diagnosable
  candidate plus an incomplete-validation result, not a fabricated final.

Normal review currently saves private, immutable sidecar drafts; Agent retains
the native draft and exact input citations in its durable Trace. This is useful
diagnostic preservation, but it is not a general PostgreSQL-owned candidate and
validation state machine or a resumable publication authorization. This audit
does not pretend that new machinery exists. Introducing such durable state needs
an explicit schema/API contract, Alembic migration, source-revocation behavior and
idempotent selection tests. It must not re-dispatch a completed/unknown phase.

No trustworthy general semantic validator has been demonstrated by the saved
assets. Post-hoc selection of the four apparently good candidates would leak the
development assessment into the algorithm. Therefore the audit does not implement
an automatic native fallback or replace the stopped reviewer with another model.

## Evidence and release interpretation

Private reproducible receipts live under
`.runtime/evaluation/release-quality-20261017/quality64-architecture-ablation-01`
and `quality64-goaway-runtime-local-01`: all eight selected actual executions,
unchanged source hashes, exact candidates/contexts/review responses/traces,
separate stage annotations, pre-fix failure and post-fix retrieval comparison.
They append analysis and do not rewrite old Gold, Human decisions or task scores.

The existing Evaluation Workspace remains the only platform. Actual G final,
missing outcomes, evidence and trace must be shown there; native drafts must stay
visibly diagnostic. The publication gate remains the original 27/32 main tasks,
separate governance case, 85% necessary coverage, 90% reviewed support, zero severe
blockers, real Human and independent Test. Local replay cannot certify those gates.
The retained Champion has 14/32 main Development PASS results; no improvement to
that full-set result or RC qualification is claimed here.

## Alternatives and migration impact

Rejected: whole-system rebuild, another Agent framework, another evaluation
platform, extra 3GPP sources, more native iterations, larger evidence budgets,
free-form reviewer rewrite, parser repair, unconditional native fallback, or an
extra paid reviewer. None is required by the observed retrieval admission defect,
and several bypass the demonstrated missing semantic authority.

The implemented correction has no durable schema, API, prompt, ranking or index
change and needs no migration. Historical hashes and paid ledgers stay unchanged.
The candidate/validation responsibility model is deliberately not reported as an
implemented migration or a proven answer-quality gain.

The subsequent [ADR0119](0119-native-candidate-retention-before-review.md)
implements only native receipt retention and authorized diagnostic readback in
PostgreSQL. General semantic validation, verified correction and publication
selection remain outside that implementation; the stopped review route stays
stopped and no historical score is promoted.
