# E4-A Judge calibration preparation and E4-B proposal

Status: **PROVIDER_FREE_PREPARATION_COMPLETE / SCIENTIFIC_CALIBRATION_PENDING**.
The batch retains the exact original `protocol-e4.json` (`e4-calibration@1`, canonical
SHA256 `3222d61e9c88e13593ddc9937cc346a202d171215e24a07c26b9dcb7f51f6199`).
No threshold was changed or approved anew. The companion operational specification
below clarifies sampling, units and stop conditions; it does not lower protocol gates.

| Unit | Inputs and applicability | Error cost / unavailable handling |
| --- | --- | --- |
| Claim correctness | Atomic output claim + immutable scoped source, entity/version/time | Wrong condition/entity/date is an error; unknown source interpretation UNCERTAIN |
| Actual context support | Claim + exact actual generation context, distinguished from full source | Critical unsupported assertion; correct external knowledge cannot PASS support |
| Cited-span support | Claim + its actual cited spans; physical validation reported separately | Critical false evidence support; related title/half sentence insufficient |
| Necessary aspect completeness | Reviewed aspect with all conditions + actual output | Omitted aspect or mandatory qualifier FAIL; no output means MISSING |
| Source attribution | Claim + document/version and current/history origin | Critical wrong source/version; related terminology is insufficient |
| Refusal correctness | Whole request + reviewed scoped answerability + actual output | Critical fabricated answer to absent evidence; blanket refusal of mixed request also wrong |
| History/provenance | Actual current request, authorized prior turns and Interpretation | Critical current entities falsely declared historical; no Accepted answer quality inferred |
| Critical error detection | Preregistered critical categories and Human FAIL labels from the above units | Miss = Human FAIL / Judge PASS; no error-positive denominator means undefined miss rate |

All labels use PASS=no error, FAIL=error, UNCERTAIN=undecidable, PENDING=unreviewed,
with exact item IDs and evidence rationale. Statistical eligibility requires both
labels in {PASS,FAIL}; retain all PENDING/UNCERTAIN/invalid/refused/unavailable units
in planned denominators. Missing outputs are not negative quality or synthetic pairs.
`faithfulness`, `unsupported_claims` and `context_sufficiency` remain existing rubric
dimensions; do not sum correlated dimensions into a total score. Critical categories
are a reporting policy, not a new Core scoring implementation.

The sole actual Accepted answer has six proposed claims: c1–c3 share the same normative
fact; c4–c6 describe the evidence caveat. These are at most two dependence groups,
one answer, one family, one source component. Nine planned metrics contain 39 metric
units: six each for correctness/context/cited/faithfulness/attribution/unsupported,
one aspect, one context-sufficiency and one refusal unit. **Actual eligible Human/Judge
pairs=0**. Six metric labels are not six independent samples. The UNKNOWN follow-up
has one actual rejected Interpretation but zero generated/Accepted answer; keep it in
fault/provenance review, outside Accepted-answer calibration denominators. Seven
selected NOT_RUN tasks have no actual model outputs.

The local package supplies `atomic-claims.json`, `semantic-criteria.json`,
`rubric-core.json`, `judge-request-blind.json`, structured output schema, blank Human
forms and source-component allocation. The actual plan/output/context/cited/segmentation
identities are bound by existing Core. The E4-A review plan is separately versioned
to withhold the old AI answerability hint. Judge requests contain source references
and actual context in different fields, no Human approvals/grades, no AI diagnostics,
and empty `expected_labels`. Candidate plans must be regenerated after actual Gold
approval or changed segmentation. A request hash is neither a dispatch nor a label.

Admission: two independent source-first humans, actual Owner custody attestations,
same Gold/Rubric/Task/material identities, and third-person adjudication of disagreement.
Freeze both independent labels before adjudication and preserve disagreement rate.
Calibration uses the adjudicated label where needed; unresolved units remain uncertain.
Do not retrospectively select only easy agreements or successful Judge responses.

Keep error-positive confusion matrices per category: TP=both FAIL, TN=both PASS,
FP=Human PASS/Judge FAIL, FN=Human FAIL/Judge PASS. Report precision=TP/(TP+FP),
recall=TP/(TP+FN), F1=2TP/(2TP+FP+FN), critical miss=FN/(TP+FN), and raw numerators,
planned/eligible/missing denominators, answer/family/component counts. Undefined
denominators remain null. Human-Human agreement is separate from Human-Judge agreement.
Do not present view-level confidence intervals as independent-sample inference; with
adequate future independent components, preregister component-level uncertainty analysis.

Protocol candidate gates remain ≥20 eligible units **per category**, ≥3 source
components, ≥2 independent humans, error precision≥0.90, recall≥0.95 and critical
miss≤0.05. Twenty is a proposed entry floor, not proof of scientific precision: e.g.
zero misses among 20 error-positive units still has an approximate one-sided 95%
binomial upper bound of 14% under independence, which these correlated units lack.
No threshold relaxation is proposed to make current data pass.

Split by conservative connected source components **before** outcomes. Preserve
family/variant/source SHA and cross-document edges. Current corpus has only two
components, so it cannot meet the three-component gate even before holding out validation.
A full independent validation batch assessed against the same three-component gate
would need at least three disjoint validation components in addition to calibration's
three. Obtaining more independent licensed lineages and freezing their assignment is
future work; publisher renaming and splitting claims cannot supply it. Current exposed
Development cases never become Sealed. No allocation is falsely marked complete.

Bias controls: preregister position permutations of source/context blocks, equivalent
short/long wording with matched factual content, cross-provider versus same-family
self-evaluation, wrong source/version, omitted necessary aspect/partial refusal, and
removed supporting context/citation. Freeze transformed inputs, expectation of
invariance or directional change, and paired target IDs before dispatch. Synthetic
perturbations stay CONTROL, never evidence of the natural model error distribution.
Report changed label counts, invalid/refusal/missing and critical misses for every
planned pair. Prompt/model/rubric/segmentation changes create new identities and require
recalibration; preserve old outputs and use the same frozen materials for comparison.

E4-B model selection is a **proposal**, with no current provider call. A primary Judge
should differ from the answer model's family when feasible; a secondary same-family
Judge can measure self-preference on the same Human-labelled subset. Do not use two
Judges as substitutes for the two humans. On 2026-10-10, official documentation lists
DeepSeek `deepseek-flash` (V4.1-Flash) and `deepseek-v4-pro` (V4-Pro-0813), supporting
JSON output, and Claude `claude-sonnet-5-5` as a speed/capability option. These are
transport candidates, with no measured CiteWeave Judge advantage. DeepSeek offers a
lower listed token cost; Claude provides a different provider/family for bias analysis.
Provider identity, served version, thinking settings, parsing behavior and prompt must
be pinned at authorization; aliases can change. Sources: [DeepSeek official models/pricing](https://api-docs.deepseek.com/quick_start/pricing/),
[Anthropic official models](https://platform.claude.com/docs/en/models/overview).
Official capabilities do not establish Judge semantic validity.

Do not transplant E2's historical model alias, price table or authority into a new
experiment. The transport-neutral interface is the existing `blind_judge_request` →
`StructuredGrade` → `JudgeProviderAdapter` imported result with exact accounting ref.
Do not add transport/network execution in E4-A. Structured output must retain every
planned unit and provide evidence rationale. Invalid JSON remains INVALID, a refusal
REFUSED, unavailable response UNAVAILABLE, never automatic PASS.

Suggested finite E4-B sequence:

1. Complete the nine Gold reviews and any semantic revisions first. Freeze source
   components, tasks and independent validation selection before real outputs.
2. For workflow feasibility, reuse the one Accepted answer and request at most seven
   selected NOT_RUN single-turn answers in a **new experiment**. A corrected multi-turn
   observation needs an independently authorized new family/execution; never retry
   the existing UNKNOWN. Existing E2 failed expansion gates still prohibit E2 restart.
   Any product-path repair needed for new acquisition needs its own explicit authority.
3. Have both humans label actual outputs independently; then use a new finite Judge
   authorization for those frozen materials. A small feasibility slice is not the
   ≥20-unit/≥3-component scientific calibration batch. Acquire and review independent
   lineages before proposing expansion to a qualifying calibration/validation study.
4. Report stratified agreement, all missing units, critical misses and bias controls;
   Owner approves the restricted trusted-use scope only after independent validation.
   Core continues to keep Judge-only semantic results auxiliary/UNCERTAIN.

An illustrative **unapproved ceiling proposal** is ≤8 new answers, ≤20 physical RAG
phase calls, ≤16 Judge calls, ≤2M input tokens, ≤128k reserved output tokens, per call
≤128k input/8k output, and ≤20 CNY total risk reservation, within an Owner-specified
seven-day window. This is a feasibility cap, not a price estimate or dispatch grant;
it cannot promise enough units/categories/components for certification. Before any
request Owner must explicitly supply: provider/model/served version, candidate/code/
config/Gold/rubric/prompt/material hashes, exact task list and mode, currency and price
snapshot/exchange-rate rule, per-call/global cost and token reservations, physical
call ceilings, actual start/deadline in Asia/Shanghai, timeouts and stop policy.
Use current prices and conservative cache-miss/output reservations; actual bill may
remain unavailable and must not be inferred from estimates.

UNKNOWN or ambiguous dispatch consumes its reservation and stops expansion. Reconcile
known request IDs/accounting without redispatch; no automatic retry of unknown work.
Any permitted bounded retry of a definitively unsent request needs a separately declared
attempt ID and is charged against physical ceilings. Stop on binding drift, missing
Gold/Human custody, source-split leakage, invalid isolation, exhausted ceilings or
critical workflow failure. No remaining E2 budget or old deadline authorizes E4-B.
