# Evaluation Core v1.0 — E3-Final independent audit

2026-10-10. **CONDITIONAL GO** for the repaired engineering candidate, restricted
to provider-free file workflows and owned isolated workspace/testing. Final identities,
actual counts and Gate A–G are in [acceptance](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md).
Historical recovery remains partially verified; engineering readiness is not
Human Gold/Judge/Benchmark scientific certification.

## Scope and evidence method

Original source `29ce5599b0942cc7211b20e1ccafd058a0474acd`, handoff
`c5372fbbb1f0f89842e81d5ee41749d01341f22c`, E2 execution candidate
`e26fe4bd07c73f48ae52e5cb4fa72bdacbd79d0f` were verified from Git. The initial
working tree was clean. Reviewed current contracts, evaluators, adapters, regrading,
comparison, review/Judge imports, CLI, auth/UI, migration and test entry points.
No old employer/lab code, `审计私有/`, Sealed materials or old RAGFlow data was read.

Evidence uses read-only catalogues and raw JSON arithmetic as well as tests. The
first pre-repair controls recorded 4 failures/1 pass. Expanded controls executed
against Git-extracted original source, explicitly preimported and path-asserted,
recorded 10 failures/6 deselections. An earlier attempted pytest path override loaded
the current editable installation instead (10 passes); that run is invalid as
original-candidate evidence and is retained. These defect-test failures prove gaps,
not that every original function failed. Repair PASS is never assigned to the
original candidate. Two further semantic-boundary controls were added during repair;
the final expanded original-source run recorded **12 failures/6 deselections**, with
the verified import path (`original-import-verified-expanded-02.log/xml`).

## Findings and repair

| Finding | Severity / original evidence | Repair |
| --- | --- | --- |
| Database admission relied on name/configured DSN | HIGH; source/startup/fixture trace | Explicit admin DSN, generated owner/OID/comment, pre-SQL configuration and live admission, cleanup identity verification; [DB review](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md) |
| Dataset task could disappear from comparison | HIGH; original counterexample | Every dataset task must appear in plan; original E2 retains all 68 |
| Receipt reused as two repeats | HIGH; original counterexample | Reject duplicate execution receipt hashes within a view |
| Same execution looked like two system observations | MEDIUM; original counterexample | `SAME_EXECUTION_REGRADING` vs `INDEPENDENT_EXECUTIONS`, separate counts, no independence claim |
| State strings / negative observations accepted | MEDIUM; three original counterexamples | Closed execution states and nonnegative latency/estimated cost |
| Metric definition changed under same version | HIGH; original counterexample | Previous metric/rubric/Gold same-id/version byte drift rejected; new rubric@2/metric@2 artifacts |
| Gold approval reused provisional version | MEDIUM; original counterexample | Approval has distinct reviewed version; original packets remain immutable |
| Nonblind Human declaration accepted by import | HIGH; original counterexample | Require blind independent import; authenticity still requires Owner custody |
| Claimed reviewed status and hashes could forge formal scores | HIGH; repair-phase focused boundary control/source trace | Require replayable ReviewPlan/ReviewImport, exact identity/material bindings and recomputed semantic score; preserve plan with new projection |
| Agent recovery accepted changed arguments | HIGH; original counterexample | Recovery requires same tool/arguments/key; declared semantic parameter constraints participate in success |

No retrieval sorting, top20, generation prompt, Acceptance, provider ledger or durable
business schema semantics were changed. `migrations/env.py` only adds owned-test
admission and guard transaction handling; no new Alembic revision or production DDL.
No second Core, Agent Runtime, scheduler or BI was introduced. Alternatives and
artifact migration impact are recorded in ADR0038.

## What the platform can actually do

It imports frozen executions, grades deterministic rules, records a new score revision,
keeps missing labels and full planned denominators, compares compatible scoring
standards, imports bound Human/Judge declarations and displays a safe authenticated
read projection. Reviews, approvals, adjudication and calibration remain local CLI
operations; a refresh creates new artifacts. There is no evaluation write HTTP API.

RAG R1/R2 compute finite source-bound retrieval/evidence coverage, stage losses,
conditional Recall/MRR/nDCG and exact physical citations. R3/R4 separate fact,
aspect, actual-context/cited support, attribution/refusal/history criteria and preserve
missing semantic labels. R5 reports acceptance separately from quality and retains
unknown outcomes, missing observations and completed historical cost. Actual Gold
and score-input Gold remain separate. No single composite score is defined.

Agent A1–A5 grade tool choice/necessary alternatives, schema/declared arguments,
permissions, dependencies/result consumption, repetition/bounds, exact final state,
recovery/retry safety and observed steps. Sixteen in-memory traces and adversarial
controls validate these rules. Timing/tokens/cost remain MISSING when unobserved.
**AGENT_EVALUATOR_ENGINEERING_VERIFIED; REAL_AGENT_QUALITY_MEASURED = false.**

## Independent E2 receipts and offline results

All 540 original JSON files were actually rehashed: manifest
`df65cff45927bf2a01731b45f74e05ddd7f04a127dbad5ba72bff387cf05ade6`.
Raw manifest identity remains `158157d2c98d14c46f9ab4a67bbfbda7e2f24f323b1900f4c39fdc865ca68b45`.
Sixty families/68 tasks retain 1 ACCEPTED, 1 UNKNOWN and 66 NOT_RUN.

An independent script reads raw ranges/spans/candidate IDs and uses direct arithmetic,
without importing the evaluated graders. It reproduces definition range ranks
Dense2/29, RRF2/41, complete Dense/RRF group and incomplete top20/BGE/Pack/context.
Conditional Recall@20=0.5, MRR=0.5, nDCG=0.38685280723454163; these are finite
witness diagnostics, not general retrieval effectiveness. Direct source slicing and
version/scope comparison reproduces the valid citation. This cannot establish
semantic entailment: the defining continuation is absent from generation context.

The actual history request/response is replayed against the real provenance validator:
`interpretation_incomplete_provenance`, no Generation/Acceptance/head advance,
UNKNOWN retry forbidden. Synthetic counterfactuals remain separately labeled.
Three completed historical phases preserve 4604 input/626 actual output/6144 reserved
output tokens and estimated 0.00635536 CNY; actual bill UNAVAILABLE. The durable
`output_tokens` phase field is a reservation limit, not actual output usage; the
independent oracle uses `usage.completion_tokens` for 626.

The real offline CLI creates new score chains without touching original receipts or
scores. Same-source repeats are checked for deterministic scoring; same-standard
comparison preserves all 68 and identifies same-execution regrading. Changed rubric
cannot produce a direct quality delta. A synthetic missing-step/valid-alternative
Agent pair demonstrates task-success delta +1 only as an engineering control.

## Operations, failures and limitations

Actual HTTP tests exercise valid/invalid authentication, path-override denial,
read projection, SPA, and POST/PUT/PATCH/DELETE rejection. Real Chromium clicks
metrics/denominators, trace/evidence, review queue, score/rubric identities, compatible
and incompatible comparison, UNKNOWN and Agent permission failure, then reloads.
Screenshots supplement those assertions. Raw archives and provider credentials are
not served. External HTTP is denied in the backend browser fixture.

Fourteen synthetic CLI operations exercise Gold approval/binding, Human import,
disagreement/adjudication, valid/invalid/refused Judge import, paired/batch calibration,
Gold-only refresh, repeated review refresh and comparison. These declarations do not
increase actual Human/Judge counts. The first CLI diagnostic retained an encoding
error and mismatched synthetic rubric; UTF-8 logging and correct fixture binding
resolved it. The first full gate retained five obsolete name-only guard failures;
updated tests assert rejection. The first new PG guard rollback failure and log
preservation limit are explained in the DB review. Docker initially was not ready;
bounded ordinary startup later succeeded with no IPC deletion/reset/prune.

Full backend/frontend gates and owned PG/browser checks are rerun on the repaired
candidate. Integration deselection is not PASS; duplicate runs are not independent
sample counts. Existing Python deprecations/Vite chunk warnings remain. No new real
E5/BGE, broker/worker-loss campaign, paid provider/Judge, representative RAG benchmark,
real Agent quality or scientific independence certification was performed.

Historical exact schema/ACL/sequence equivalence lacks preincident evidence. Arbitrary
manually supplied projection/receipt references are not authenticity signatures;
trusted frozen import and Owner custody remain required. Database ownership is
process-local and abrupt death can leave an owned resource. Scientific Human Gold,
Judge calibration/source split/independent verification remain E4 conditions.
