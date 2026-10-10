# v0.3 Benchmark Coverage, Dataset Governance and Judge Calibration

Status: **PROPOSED E0 engineering contract, 2026-10-09**. E0 implementation is authorized; this formal campaign proposal, new Gold, model/Judge execution and sealed opening are **NOT approved or executed** by this document. Historical Human acceptance and consumed execution budgets are unchanged. Related: [asset inventory](V03_EVALUATION_ASSETS.md), [system/metric/receipt contract](V03_EVALUATION_SPEC.md), [accepted comparison methods](V02_COMPARISON_PROTOCOL.md).

## Coverage and evidence layers

| Layer | Purpose / sampling unit | Inputs and required evidence | Interpretation / present boundary |
| --- | --- | --- | --- |
| L1 | Contract, authorization, transaction, idempotency, fencing and UNKNOWN; fault scenario | Original fixture, real contract/service path, when needed isolated PG, deterministic counterexample and actual terminal readback | Tests prove a stated invariant under tested faults. They do not estimate model answer quality. Existing tests plus E0 failure/denominator checks are reusable. |
| L2 | Dense/BM25/union/RRF cutoff/reranker/Pack; task family | Frozen authorized versions/index, necessary AND/OR support groups, complete stage ranks and actual spans | Stage losses are observable; finite Gold is incomplete. Semantic sufficiency requires review. No default retrieval or ranking change. |
| L3 | Final correctness, necessary aspects, support, source attribution and refusal; task family | Durable accepted output, current authorized evidence, reviewed assertions/aspects and answerability | Rule checks cannot manufacture semantic truth. Report completion/coverage beside conditional quality. Real-model certification remains pending. |
| L4 | Coreference, correction, conflict, noise, counterfactual, history contamination and domain/structure shift; related family | Predeclared paired views/mutations, fixed-prefix or closed-loop mode, lineage/scope, actual history and product outputs | Views and repeat executions are dependent. No reclassifying failure into an easier category after outputs are opened. |
| L5 | Tool arguments, selection/dependencies, loops/terminal outcome, task result and safety; future research task | Tool schema/version, allowed results/paths/dependency predicates, complete step trajectory, final durable result | DESIGNED ONLY in E0. No Agent Runtime, tools, framework or synthetic Agent performance claim. |
| L6 | End-to-end time, stages, resource use, throughput, failure and cost; planned workflow/load block | All planned executions, monotonic clocks, durable terminal readback, queue/load mode, usage/reservations and resource samples | Provider-free timing is harness timing. Real chain and capacity require separately frozen load/budget/environment; no production SLO claim. |

Every report labels evidence class: `CONTRACT_TEST`, `RELIABILITY_INTEGRATION`, `DEVELOPMENT_DIAGNOSTIC`, `REGRESSION`, `INDEPENDENT_CONFIRMATION`, `CHALLENGE`, `REAL_MODEL_BENCHMARK` or `PERFORMANCE_PROFILE`. Model execution is an orthogonal property; an exposed real-model Development result is still Development.

## Formal new RAG benchmark proposal

Target **200 newly governed task families**, **two views per family / 400 primary views**. These are authoring targets, not existing assets or 200 guaranteed statistically independent draws. Primary tags are mutually exclusive for planning counts; secondary tags overlap and must not be pooled as separate samples. Keep the old exposed datasets as an additional regression catalogue; they do not fill the new sealed quota.

| Primary dimension and expected failure | Development | Regression | Owner Sealed | Challenge | Total / share | L2–L5 contract focus |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Basic facts and multi-aspect conditions: omission, polarity or extra claim | 10 | 8 | 12 | 2 | 32 / 16% | Necessary support/aspects, correctness, completeness, support |
| Multi-document integration: one source dominates, dependencies missed | 8 | 4 | 10 | 2 | 24 / 12% | AND/OR evidence, source coverage, necessary aspects |
| Entity/version attribution: correct quotation assigned to wrong entity/edition | 6 | 6 | 10 | 2 | 24 / 12% | Physical identity versus semantic source attribution |
| Missing evidence/refusal: over-answer, false refusal, partial answer hiding gaps | 8 | 6 | 12 | 2 | 28 / 14% | Scope-relative answerability, abstention/partial refusal |
| Multi-turn binding/correction/history pollution: stale facts or intent | 12 | 8 | 16 | 4 | 40 / 20% | Referent/constraint preservation, current evidence, supersession |
| Conflicting evidence/misinformation: conflict erased, confidence invented | 4 | 2 | 8 | 2 | 16 / 8% | Authority/version conditions, conflict recognition, uncertainty |
| Noise/irrelevant paragraphs: false support, Pack loss, injected instruction | 6 | 2 | 6 | 2 | 16 / 8% | Stage retention, irrelevant intrusion, non-Evidence instruction |
| Controlled counterfactual/version changes: pretrained fact overrides source | 4 | 2 | 6 | 0 | 12 / 6% | Source-consistent controlled propositions, exact version |
| Cross-structure/domain: layout or terminology shift | 2 | 2 | 0 | 4 | 8 / 4% | Supported text-PDF structures, domain and structure strata |
| **Total** | **60** | **40** | **80** | **20** | **200 / 100%** | **400 primary views** |

All rows additionally carry source/domain/structure/language/difficulty labels. Proposed overall constraints: at least four domains, at least three supported text-PDF structure strata (short flat, nested/cross-page, normative prose with lists), at least 25% multi-document, at least 30% two-to-four-turn targets, at least 10% five-to-eight-turn targets, at least 25% requiring three or more necessary support groups. These are overlapping workload design quotas, not estimated user frequencies. Conditional noise/conflict/version/counterfactual mutations share a family with their base; every family and derivative belongs to one governance split.

Proposed domain mix: protocols/standards40%, other software/distributed systems20%, non-network technical engineering20%, original operational manuals20%; proposed question-language mix Chinese60%/English40%. Owner review must confirm license, domain authority and what is represented before freezing. Only supported text-PDF inputs are required; OCR/arbitrary tables are not claimed as covered. In Challenge, at least ten families use two domains or document genres entirely absent from Development and Regression. Failures there measure this stated distribution shift, not universal generalization.

Proposed source-correlation minimums: Development12, Regression8, Sealed16 and Challenge6 disjoint source groups. A source group includes connected editions/derived texts and shared support clauses. More questions from the same source group improve coverage, not independent sample size. Source-group counts are authoring checks and uncertainty clusters, not a claim that 42 documents represent all domains. If disjoint licensed source groups cannot be supplied, reduce the claimed scope or replace the plan before execution; do not quietly relax leakage rules.

Future L5 extension: **20 separate research-task families / 40 views**, with no E0 execution. Four families each for dependent cross-reference research, version/entity choice, missing-tool/insufficient evidence, tool-observation injection, and bounded-loop/failure termination. Gold records acceptable outcome assertions, permitted alternatives and required dependency predicates instead of one exact tool sequence. Same result with a valid alternative path is allowed; unauthorized calls, missing required provenance, UNKNOWN redistribution or limit breaches fail independently of answer quality. This is an interface proposal, not implementation authorization.

## Sample size and repetition rationale

The sealed target of **80 families** supports a moderate first engineering confirmation, not narrow precision. For a Bernoulli family success outcome with independent representative sampling, a worst-case 95% Wilson interval at 40/80 is approximately **39.3%–60.7%** (half-width10.7 percentage points). Eighty perfect observations still have a one-sided95% upper bound of about **3.68%** for the failure probability under those same assumptions. Do not translate no observed violation into no risk. Approximately385 independent observations are needed for a nominal ±5-point worst-case normal planning margin; this project's first campaign intentionally does not promise that precision.

Actual families are clustered by source and selected for failure coverage rather than drawn from a measured user population. Report the finite-campaign result first. Paired family bootstrap uses all views/repeats of a sampled family together; a second analysis resamples source groups where source correlation exists. Small source-cluster counts, missing outcomes and quota sampling limit interpretation. A Wilson interval for views or repeated runs is invalid evidence of independent population precision. Dimension strata containing only a few families remain descriptive. Freeze uncertainty method/seed/resample count before opening results; analytical reporting can occur later and does not change primary metrics.

Primary plan: one execution per view per arm, retaining every planned execution. Stability supplement: preselect20 families stratified across dimensions, both views, **two additional repeats** per view/arm. Thus400 primary +80 extra =480 planned executions per arm; two paired arms require960, before history preparation, warmups and Judge calls. Repeats estimate output variation/terminal consistency; they do not increase independent `n`. Sampling parameters and tool/retrieval settings remain fixed. No retry-for-a-better-answer and no best-of selection.

Views can be direct/paraphrase, base/perturbation or fixed-prefix/closed-loop only when mode is explicitly frozen. Closed-loop uses the arm's actual accepted history and a predeclared clarification branch; subsequent unexecuted targets remain planned. A paired arm comparison uses the same Task, Gold, corpus, run mode and repeat ID. Alternate arm order across source/family blocks to reduce drift effects; record execution time and Provider model alias/date. If only one arm exists, no improvement claim is available.

## Dataset and Gold lifecycle

Dataset governance role, exposure and label review are independent fields. An exposed approved Development set stays exposed; an unseen unreviewed set is not usable Gold. Proposed states:

- Authoring candidate: source rights recorded, original/AI-assisted origin explicit, labels unreviewed. Public E0 counterexamples stay `SYNTHETIC`, exposed, unreviewed, even when a deterministic test expectation is known.
- Reviewed Development or Regression: exact dataset/Task/Gold/rubric/source hashes, review attestation and approved alternatives; content available for engineering. Edits create a new version.
- Owner sealed: content generated/selected under independent custody, content hash committed before candidate opening, access/exposure log and reviewed Gold. Implementation team can inspect safe metadata only. E0 must not auto-discover or open this content.
- Authorized opening: one exact candidate/arm manifest and Human decision binds the sealed content hash, planned membership, budgets, deadline and scoring policy. Execution authorization is separate from data approval.
- Exposed after opening: preserve opening receipt and original report; future tuning demotes those tasks to regression. Failed confirmation is not relabeled to Development in its original report. Confirmation renewal needs newly governed material.

Leakage validation operates on a graph, not random question rows. Edges connect same base family, derived/paraphrased question, same source bytes or edition chain, shared source support/clause, adjacent context likely revealing answers, translated/extracted copies and linked source groups. All connected components stay in one split. All mutations and repetitions inherit the base component. Similarity checks can propose extra edges; a human resolves whether similarity is a true content leak. A metadata check alone cannot prove no semantic leak.

Legacy sources reused across historical dev/test receive an explicit `legacy_correlated_exposed` status in compatibility metadata. They remain separate from new independent splits; their originals are never edited to satisfy new rules. Safety variants intentionally reusing Development support remain Development-associated diagnostics, not new Challenge independence. Gold/new rubric corrections retain old hashes, defect record, author/reviewer decision and score revision; historical original scores remain available.

Gold includes necessary assertions/aspects, immutable source version and full source ranges, AND/OR evidence alternatives, scope-relative answerability and partial-answer policy, conditions/polarity/entity attribution, severity and permitted equivalence. Counterfactual original fixtures must be labeled as controlled worlds, not presented as current factual standards. Source authenticity/physical validity and semantic sufficiency are separate review questions. AI-generated candidate answers and synthetic labels never count as independently reviewed Gold.

Required review checks: literal range resolution and hashes; evidence answers every necessary aspect; omitted conditions/negation are not silently accepted; cross-document entity/version mapping; unanswerable cases truly lack requested evidence in declared scope; valid alternate support; ambiguity/clarification branch; family and source leak map; rubric disagreement policy. Review attestations name role/date/hash and actual effort when measured; unknown effort stays unknown.

## Human workload assumptions

The following are planning assumptions requiring Owner capacity approval, not measured times or execution quotas:

| Work item | Basis | Estimated effort |
| --- | --- | --- |
| Gold first pass | 400 views ×8–12 minutes; includes necessary aspects/source checks | 53–80 hours |
| Independent second Gold review | 400 views ×4–6 minutes | 27–40 hours |
| Gold arbitration | Assumed10% of views ×10 minutes | About7 hours |
| Rights/custody/source/grouping setup | Explicit planning allowance | 10 hours |
| **Full dataset Gold total** | No model outputs scored yet | **About97–137 hours** |
| Output first review for two primary arms | 800 outputs ×4–6 minutes | 53–80 hours |
| Independent confirmation output review | 80 families ×2 views ×2 arms =320 outputs ×4–6 minutes | 21–32 hours, additional |

Additional stability outputs, Challenge critical reviews, Judge calibration and disputes are budgeted separately. Primary output review uses800 rather than960 because stability review is separate. Actual units/minutes are recorded after work. An incremental E1 diagnostic can approve only Development60/120 views first; this narrows the current stage without pretending the final benchmark consists of the old12 views. Gold completion, output scoring and paid computation are different work budgets.

## Rule, Judge and Human mechanism

Rules establish identity, physical span validity, schema, stage membership, terminal state, accounting and declared dependency checks. They do not establish factual correctness, semantic support, ambiguity resolution or adequate completeness. The historical judge-v4 prompt/schema remain unchanged; its deterministic exact-refusal branch is reported as RULE. E0 adds no online Judge.

A new semantic rubric is versioned by text/schema/scorer/claim segmentation hashes. Claim segmentation preserves every factual proposition, including attributed entity, version, condition and polarity; sentence-index alignment remains available for old metrics. Human review can split a sentence's multiple claims and records those edits as an assessment revision. Judge cannot silently drop hard claims, relabel them nonfactual, invent Gold or add unattached Evidence. Missing fields, malformed structure, unresolved support, truncated output and unavailable source become missing/uncertain judgement rather than PASS.

Proposed calibration packet: **120 output assessments**, representing at least60 task families and multiple source groups, independent of sealed confirmation. Sampling quotas:40 substantially correct,20 unsupported claims,20 incomplete answers,20 source/entity/version errors,10 incorrect/partial refusal cases and10 ambiguous/unresolvable cases. These are stress quotas for Judge discrimination, not the real-world error distribution. Packets may use clearly labeled original synthetic mutations and separately authorized real Development outputs; report them separately. A naturally sampled Development slice must additionally estimate operational prevalence before calibration accuracy is weighted to an observed deployment mix.

Two humans score independently, hidden arm/version/model identity and randomized answer order, with original authorized evidence available. A third review/arbitration resolves disagreements or preserves `UNCERTAIN`; consensus is not retroactively attributed to the first reviewers. If only one human is available, document single-review limitations and do not claim independent calibrated Gold. Calibration and validation family/source groups are split before rubric revision. After failed validation, tune on calibration only and obtain new validation; do not tune on sealed outputs.

Report per-dimension confusion matrices, balanced accuracy/sensitivity/specificity, exact agreement and weighted agreement for ordinal0/.5/1 labels, Cohen's kappa with prevalence caution, schema/coverage failure rate, uncertain rate, and **critical-error false-negative rate**. Denominators are human-evaluable units; uncertain human/Judge units are explicit, with sensitivity bounds. Claim labels within outputs/families are clustered, not independent. Zero missed errors among20 independent error-bearing families gives only an approximate one-sided95% upper bound13.9%; it cannot certify <1% critical-error detection risk. A Judge acceptance threshold requires Owner-reviewed error costs and a new validation sample, not an invented overall95% agreement gate.

Arbitrated disagreements feed a versioned regression packet. Show Judge prompts/config/usage independently of generator identity; possible same-model bias is a limitation. No result-contingent Judge retries, repair/resampling or automatic new Human labels. Judge improvements create a separate scoring revision with old labels intact. Human-reviewed sufficient Pack plus an incorrect claim can support a generation-error attribution; finite support overlap alone cannot.

## Hypothesis, pairing and decision protocol

Before outputs, freeze a hypothesis record with observed problem/evidence, causal candidate, falsifying example, one controlled difference, arms, primary/secondary metrics, hard invariants, data/source/family strata, modes/repeats, planned denominator, acceptable regressions, uncertainty analysis and finite stop conditions. No new semantic optimization is authorized by this E0 request.

Pair key is `(Task identity, family, view, mode, repeat, corpus snapshot)` with separate arm/config/candidate hashes. Preserve wins/ties/losses/unavailable, all missing executions, and both conditional semantic quality and all-plan task completion. Missing scores do not become ties; UNKNOWN/failure cannot become successful answers. All-plan lower/upper bounds can assign unknown semantic outcomes0/1 for sensitivity, clearly labeled bounds. Necessary aspect and support group sizes differ by task, so report both micro units and family-macro results with explicit weights; do not let verbose answers dominate.

Report `complete` means every planned assessment is recorded as measured or truly inapplicable; it is not a quality PASS. Failure/UNKNOWN cannot be relabeled N/A to remove missing primary quality. Per-arm ratios preserve their own numerators/denominators; different factual-claim counts do not by themselves make a valid paired support comparison unavailable. Corrupted/partial append-only file artifacts are quarantined and recorded as unavailable; E0 file storage does not claim crash-atomic publication or replace PG's business authority.

Decision order: hard authorization/source/Acceptance/budget gates first; then per-dimension substantive regressions and task utility; then latency/resource/cost trade-offs. No single composite score hides a scope violation, unsupported claim or unmeasured cost. A candidate can remain Pareto-incomparable. Paired permutation/sign tests or clustered bootstrap can be used only with a frozen unit and sufficient exchangeability/sample conditions; few families/source clusters require descriptive results. Report all planned arms and failed attempts, not the winner alone.

Costs include attempted/failed executions, interpretation/generation, history preparation, warmup and approved Judge calls. Report total spend/reservation/UNKNOWN exposure and cost per human-qualified successful task, with qualified-success denominator and missing/unknown cost count. Zero successes yields undefined cost per success. Provider usage, offline token envelope, rate-card estimate and actual charge are distinct. Compare quality-cost-latency on the same paired workloads and clock definitions. Stages can overlap; do not sum nested spans into E2E. Closed/open load, offered arrival rate, queueing, timeout censoring and successful/terminal throughput must be named before load execution.

## E1 and E2 prerequisites and stop conditions

**E1 — Development production-path validation; not independent confirmation.**

1. Review E0 contracts/negative tests and frozen product runner identity; bind all actual source/prompt/config/lock dependencies. Human accepts any proposed new data/rubric before semantic claims.
2. Build reviewed Development families incrementally, validate source permissions/DocumentVersion/parser/canonical/READY index identities; no sealed content accessed. Preserve old12-view diagnostic use explicitly.
3. Freeze one exact campaign manifest, modes/arms/repeats, planned cases, five-dimensional call/input/output/total-token/monetary bounds, deadline, current rate/model/account identity, UNKNOWN/cancel/retry limits and provider authority. There is no transferable historical paid grant.
4. Separately authorize real E5/BM25/Qdrant/BGE/DeepSeek execution and optional Judge calibration. Pilot only after request-envelope admission, isolated PG readback and safe export are proved. Human may review outputs without paid Judge.
5. Deliver raw per-execution receipts, completion/missing counts, claims/aspects/support labels, stage-loss observations and uncertainty/cost/latency limits. Real performance is a separate frozen load manifest, not concurrent uncontrolled quality execution.

**E2 — Independent confirmation and Challenge, after candidate freeze.**

1. Owner supplies independently governed new sealed80-family content/Gold, source disjointness checks and custody/exposure attestations. Safe metadata/counts/hashes can be reviewed before opening; developer-authored/exposed files cannot be sealed by renaming.
2. Lock candidate, all arms/configurations, approved primary metrics/limits and calibrated Judge validation or complete Human scoring plan. Development failure fixes create a new candidate identity.
3. Owner explicitly authorizes one bound opening/decision and finite paid execution. Record opening and access; terminate on hash/source/authorization drift, UNKNOWN, missing necessary Gold, exhausted budget/deadline or a hard invariant failure.
4. Report all planned confirmation outputs, unexecuted suffixes, task-family/source-cluster uncertainty and independent human adjudication. No tuning on partial results; opened material becomes exposed after the decision.
5. Execute separately frozen Challenge source/domain/structure perturbations with boundary-limited conclusions. No current main quality certification, generalized safety or Agent benefit is claimed before actual evidence.

If Owner data/review/budget is unavailable, retain `PENDING/UNVERIFIED` and deliver a descriptive Development report. Lack of a real Judge is not fixed by reusing synthetic expected labels as Human truth. Agent implementation is a separate future task and E0 ends before it. E1/E2, commit/push/PR/tag/Release and paid Provider/Judge calls do not follow automatically from E0 completion.
