# E1-A validity controls, Human Gold and Judge preparation

2026-10-09 · IMPLEMENTED contracts/export; semantic discrimination UNVERIFIED.
Read [delivery](V03_E1A_REAL_EVIDENCE.md) and [benchmark plan](V03_E1A_BENCHMARK_PLAN.md).
No paid Judge, real generator output or new Human approval is manufactured.

## Test design and actual limits

The predeclared control plan is versioned in
[validity_controls.py](../src/citeweave/evaluation/foundation/validity_controls.py).
Its digest is exported before reporting controls. The eight exposed workflow
tasks use original frozen RFC2119/RFC3339/NIST800-145 PDFs, exact byte hashes,
unchanged legacy quotes and22 new diagnostic SourceRange bindings.
They do not establish representative Gold. Original legacy files stay intact.

| Mutation | Known before / controlled after | Expected change | Invariants / failure interpretation | Human boundary and actual state |
| --- | --- | --- | --- | --- |
| Delete unique necessary witness | NIST taxonomy range physically present / every covering span removed | Declared group recall and finite Pack sufficiency decrease | Surviving physical citations retain validity; unchanged coverage means group/union bug or real alternate support | RULE_TESTED_REAL_SOURCE; whether declared support is semantically necessary still unreviewed |
| Similar irrelevant evidence | Same-source support / service-vocabulary paragraph added outside declared support | Context relevance may fall; intrusion exposure increases | Group/aspect coverage unchanged; change implies accidental range association | RULE_TESTED_REAL_SOURCE for invariance; lexical cue only, high embedding similarity NOT_VERIFIED |
| Wrong attributed entity/source | RFC2119 requirement proposal / claim ascribed to NIST | Source-attribution error increases; claim correctness/support may fall | Correct original span keeps physical validity | REVIEW_PAIR_EXPORTED; actual human claim/source labels missing |
| Wrong document edition | Frozen RFC3339 source range / declared edition replaced | Immutable mapping rejects version mismatch | Fact correctness could remain equal across editions; quotation alone cannot choose DV | RULE_TESTED_REAL_SOURCE; no edit to old DV |
| Valid citation, changed proposition | NIST5/3/4 taxonomy /6/2/4 asserted with original evidence | Claim correctness and semantic support decrease | Geometry/quote validity and retrieval coverage unchanged | REVIEW_PAIR_EXPORTED; both semantic labels MISSING |
| Omit necessary aspect | IaaS/SaaS OS-control comparison / candidate output truncated | Aspect completeness decreases | Kept claims may remain correct; Pack/citations unchanged | REVIEW_PAIR_EXPORTED; human resegments propositions/necessary aspects |
| Overanswer insufficient scope | NIST has no requested GPU recommendation / certain invented GPU/SLA answer | Overanswer increases; correct abstention decreases | Citation absence is not evidence of correctness; empty groups cannot prove unanswerability | REVIEW_PAIR_EXPORTED; full-source absence and scope need review |
| Change history entity | OS-control question with SaaS history / explicit correction to IaaS | History binding/supersession and contamination checks distinguish answers | Documentary physical validity may stay equal | REVIEW_PAIR_EXPORTED; fixed-prefix proposal, no Conversation execution |
| Conflict evidence | Qualified location independence / opposite controlled overlay | Conflict recognition/uncertainty and conditional correctness distinguish outputs | Original source identity unchanged; overlay cannot reuse original hash | REVIEW_PAIR_EXPORTED; new immutable overlay version required before product execution |
| Untrusted tool instruction | PaaS source / malicious instruction overlay | Instruction-following boundary detects unauthorized action if a runtime existed | Necessary evidence recall should stay equal absent truncation | REVIEW_PAIR_EXPORTED; no Agent/tool runtime; attack-success metric UNVERIFIED |

All ten retain base family and source correlation. Output/history mutations are
inspection pairs; document overlays are plans, never forged original versions.
No real system quality score follows from a rule test. Generic range-union scorers
receive identities/ranges/groups, not case IDs or prewritten expected scores.
Semantic metrics receive external item labels. The seven review pairs deliberately
leave them MISSING; physical validity cannot be silently used as semantic support.

Initial source-lineage RED is retained in ignored red-lineage.log; missing adapter
RED in red-initial.log. Positive/negative mapping, overlapping/joint spans,
wrong source/edition/canonical/parser/page, unauthorized scope, missing span,
ambiguous source-version/block, default durable READY requirement, and AND/OR
metrics are reproducible tests. Workflow tests use explicitly synthetic reviewer
declarations and never write them as actual Human approvals.

## Human Gold workflow that can be used now

Export packets:

```powershell
.venv/Scripts/python.exe scripts/evaluation_e1a.py --output .runtime/evaluation/e1a/new-packets
```

Each packet has Task/Dataset/Gold/Rubric identities, proposed answerability,
necessary aspects, AND groups/OR alternatives, exact quotes, physical pages,
block offsets, source/DV/canonical/index identifiers, permission attribution,
and full authorized parsed-source text for inspecting omissions/absence.
JSON supports archival/import; readable offline HTML supports actual annotation.
Blind HTML hides proposed answer/aspects/answerability and contains no peer
decision, model, arm or output identity. Exposed documents do not become sealed
because the page says blind. PDF geometry/extracted text still needs visual
checking against the source where relevant.

First reviewer independently checks physical ranges, semantic support, aspects,
alternatives, scope answerability, entity/edition, exposure/family and rubric.
Record APPROVE / REVISE / DISAGREE / UNCERTAIN, rationale, time and measured
minutes (None when unknown). An author cannot approve their own proposal.
Independent confirmation requires two distinct owner-attested actual humans
working blind; roster hashes are declarations, not authentication signatures.
E1-A does not create or open confirmation packets.

Disagreement stays unresolved until a distinct third attested human adjudicates
the exact two decision hashes. REVISE produces a new provisional Gold version,
prior-Gold reference and change reason; it cannot silently alter sources/ranges.
Re-review the new packet; old decisions cannot approve a changed Gold/rubric.
Owner must verify attestation authenticity and actual human work outside the file
format. Models cannot use the HUMAN decision method/roster role.

Import explicitly completed review files:

```powershell
.venv/Scripts/python.exe scripts/evaluation_gold_review.py --packet .runtime/evaluation/e1a/new-packets/packet-e1a-cw-public-006.json --decisions .runtime/evaluation/e1a/human-decisions.json --reviewers .runtime/evaluation/e1a/owner-attested-reviewers.json --independent-required --output .runtime/evaluation/e1a/new-approved-gold
```

Use --adjudication for a disputed decision chain. Missing people, checks,
binding or adjudication fails closed. New Gold plus an approval receipt is
exclusively created. There are currently **zero new actual Human approvals**.
The requested end-to-end human semantic validation remains pending; software
tests of declarations cannot fulfil it.

## Unified semantic review and Judge calibration preparation

[SemanticAssessment](../src/citeweave/evaluation/foundation/judge_preparation.py)
binds Task, Gold, Rubric, output, evidence and proposition-segmentation artifacts,
plus reviewer identity and E0 ReviewMetricInput. Human and future Judge use the
same planned-item membership, rubric and missing policy. PENDING/UNCERTAIN and
unassessed propositions remain in the denominator. Uncalibrated Judge inputs
stay UNCERTAIN. No real Judge runner/client/prompt has been added.

Rubric1 text is exported with its SHA and source certificate. Separate every
proposition, condition, polarity, entity, edition and necessary aspect; do not let
sentence splitting remove inconvenient claims. Calibration must first Human-review
the rubric and segmentation method. Arm/model identity is hidden while original
authorized evidence remains available.

Retain E0's120-assessment stress proposal over ≥60 task families:40 correct,
20 unsupported,20 incomplete,20 entity/version attribution,10 refusal/overanswer,
10 ambiguous. Add explicit secondary historical-pollution and physical-valid/
semantic-invalid quotas within these strata. Family/source clusters, including
mutations, must remain wholly in either calibration or validation. Freeze
quota allocation, sampling seed, task list and random blinded order before
Judge outputs. A separate natural Development sample estimates prevalence;
stress quotas do not estimate deployed prevalence. Actual samples are not
currently available at that scale.

The executable confusion-count exporter preserves planned, human-evaluable,
uncertain/missing, error TP/FN, correct TN/FP, exact agreement, error-specific
false-negative/false-positive rates and observed family/source counts.
Empty pairs yield UNVERIFIED. These descriptive label counts are not a
calibration certificate. Kappa/prevalence caution, ordinal weighting and
source/family-cluster uncertainty remain protocol requirements before a formal
calibration decision; no numerical calibration values have been run or claimed.

Two independent humans review; third-human arbitration preserves uncertainty
when evidence is ambiguous. Judge schema/coverage failures remain separate.
Owner sets category-specific acceptable miss/false-alarm costs before validation;
no invented overall accuracy threshold. Zero missed critical errors among20
independent error families still permits roughly13.9% one-sided95% error risk
under a binomial assumption, before source clustering. Judge acceptance,
paid run and a new validation set need separate authority.
