# Evaluation recovery and Human Gold preparation — 2026-10-15

**ENGINEERING_COMPLETE / AWAITING_HUMAN_GOLD_REVIEW.**
This task implements offline preparation, with no new Provider/Judge calls,
business migration, runtime/default changes or Git publication.

Baseline `8ed23816d366931642b7f2e3657cdb2f5db33247`; branch
`codex/v03-evaluation-dataset-recovery`. Architecture: [ADR0052](adr/0052-exposed-dataset-preparation-and-human-review-import.md).
Engineering commit: `52e2859e8313e00f36f9e542cd7db5ba9fdb0272`.

## Recovery ledger

| Area | Recovered fact and source | Remaining boundary |
|---|---|---|
| RC | [bounded contract](V03_BOUNDED_RC_CONTRACT.md), [final state](V03_RC_FINAL_STATE.json): Candidate B approved; Python 0.3.0rc1/API/UI 0.3.0-rc.1 locally prepared; last published 0.2.0 | No Release/Push/PR/Tag authority; A1/V2 default off |
| E0 | [spec](V03_EVALUATION_SPEC.md), [assets](V03_EVALUATION_ASSETS.md): file contracts, governed execution/metrics/reports | Engineering foundation is not semantic certification |
| E1-A/B | [real components](V03_E1B_REAL_COMPONENTS.md): fixed public sources, real component/isolated PG evidence | Historical chain evidence, not a new live environment check |
| E2 | [system report](V03_E2_SYSTEM_QUALITY_REPORT.md): 60 families/68 planned, 1 ACCEPTED/1 UNKNOWN/66 NOT_RUN; 3 completed transports; estimate 0.00635536 CNY, bill unavailable | UNKNOWN retained; no redispatch or old budget reuse |
| E3 | [platform](EVALUATION_CORE_V1_PLATFORM.md), [restricted freeze](EVALUATION_CORE_V1_OWNER_FREEZE_DECISION.md): shared Core, regrading, comparison, Workspace, review/calibration contracts | Science pending; no second evaluation platform |
| E4 | [Gold report](EVALUATION_E4A_GOLD_QUALITY_REPORT.md), [Owner preliminary](EVALUATION_E4A_OWNER_PRELIMINARY_REVIEW.md), [expert reconciliation](EVALUATION_E4BC_EXPERT_CONSENSUS.md): 9 proposals, 3 revised; mediated expert opinions; formal Human Gold 0 | Owner nonblind preliminary acceptance is not formal Gold or independent review |
| E5 / A0–A13 | [E5 Dev state](EVALUATION_E5_DEV_STATE.json): 12 turns, 10 ACCEPTED/1 UNKNOWN/1 FAILED; later [A13](EVALUATION_A13_STATE.json) remains 4 COMPLETED/4 FAILED, 24 requests | Accepted execution is not correct semantics; primary NIST/USGS autonomous final unverified |
| Latest RC calls | [RC final state](V03_RC_FINAL_STATE.json): original 6 slots/4 attempted/13 physical requests | Preserved failures, 2 NOT_RUN, Human answer labels 0/Judge uncalibrated |
| E6 | No distinct delivered v0.3 E6 stage found in the current navigation/specs; older [Comparison Protocol](V02_COMPARISON_PROTOCOL.md) uses E6 for a deferred history/state experiment | Do not invent a completed stage or conflate numbering |
| PostgreSQL | EvalRun/EvalCase durability and historical READY bindings exist; schema remains 0015 | This task starts no DB; current durable rows/index readiness not reread. Historical full recovery remains PARTIALLY_VERIFIED |

The only preparation blockers were new projection duplicate detection conflating identical
questions with different prefixes, and an exporter encoding alias. Both were fixed and
tested. Ordinary historical provider errors were recorded without rerunning them.

## Dataset and denominators

The final recovery Dataset is version3 at
`.runtime/evaluation/recovery-20261015/final-candidate-v3/dataset.json`.
Open `.runtime/evaluation/recovery-20261015/final-candidate-v3/review/owner-review.html`.
Intermediate versions, failed builds and first verification receipts are retained.

| Asset | Reused views | Original task units | Notes |
|---|---:|---:|---|
| public-standards-v1 |48|48|Original 24 dev/24 exposed test; recovery Regression/Safety projection |
| citeweave-public-telecom-eval-v1 |72|72|32 dev/24 regression/16 safety visible. Original 96 plan includes 24 absent Holdout capacity |
| v02a-development-v3 |12|6 conversation families|Full original prefixes, including signals/state metadata; original Owner approval separately bound |
| E4-A |0 additional|0 additional|9 Gold/revision lineages inventoried; overlapping topics not added to inflate the pool |
| New RFC9111 |10|10|Distinct caching conditions, priority, clocks, response identity and directive scope |
| New original fixtures |40|40|10 conversation, 12 Agent, 8 citation/safety, 10 deterministic engineering cases |
| Total |182 views|176 task/family units|132 reused +50 new views; 126 reused +50 new task units |

This reaches the requested 160–200 candidate target by task units. They are preparation
candidates, not independent blind samples or certified semantic successes. Shared sources,
evidence, related families and the five near/context variation leads are explicitly
reported. Original IDs and files are retained. The prior 96 plan is **72 present +24 absent**,
not 96 available questions. The separate historical public-protocols Holdout is not opened
or counted in this expansion.

Category counts are views: A76, B16, C22, D12, E12, F34, G10. Kinds: semantic138,
conversation22 views in16 families, Agent12 tasks, engineering10 cases. Source-based
semantic views use11 fixed official PDFs (130 views);52 views use10 original synthetic
source materials. These ten materials include seven legacy v3 sources and three new
mechanism sources. Synthetic material is not proof of real-domain generalization.
There are230 total current-question/prefix input events, including48 conversation prefix
turns;647 case-evidence occurrences resolve to443 unique ranges. These are separate from
176 task families and are not independent-question denominators. Difficulty is AI proposed:
86 intermediate /96 hard, without Human calibration.

All existing visible cases go to Regression/Safety in the new projection because they are
already development exposed. New cases go to Development/Safety. Current new split views:
Development38 / Regression100 / Safety44 / independent Test0. Core exports separate Safety34
from the10 provider-free engineering controls. Those controls contain triggers, expected
state and existing test references; their new fault executions remain NOT_RUN. Broker-loss
coverage is limited to the linked active-query independence check, not full broker/paid-outbox
recovery. Independent final Test
capacity70 is reserved without content; separate custody, unseen sources/tasks, authentic
review and candidate selection are required. Source-connected overlap also prevents
pretending a random subset is independent. Per-case historical execution/tuning usage is
not fully reconciled; this uncertainty is explicitly retained rather than inferred absent.

## Gold and evidence

Every candidate includes complete question/prefix, reference, necessary aspects and their
reasons, support groups (AND within an alternative / OR between alternatives), exact
source/version/page/codepoint spans, equivalent-answer policy, forbidden claims, refusal
boundary, difficulty basis, exposure and previous-case hash. Original Gold is untouched.
The wrappers export existing Core Dataset/Gold/NOT_RUN EvaluationInput contracts.

Three states are separate: AI candidate semantics, verified structure/literal source
identity, and real Human review. All182 projected views remain HUMAN_REVIEW_PENDING;
new Human approval0, Human answer assessments0, Judge0. The old v3 record approves12
original synthetic views only. It is retained as a legacy reference and does not upgrade
the new projection or E4/E5 actual-answer assessments.

Fixed raw PDF bytes and archived canonical blobs are hash checked; source snippets are
resolved literally at their declared page/block/offset. An auxiliary PDF occurrence check
uses NFKC/whitespace only for comparison, never to rewrite frozen offsets. A first pypdf
content-order check left59 spans unresolved (including bold normative words and links
emitted out of visual order; fontTools warning retained). Geometry-based page extraction
and selected renders resolved all59. Final result:417 unique PDF ranges on68 physical
pages across11 PDFs, plus26 original-text fixture ranges; unresolved0. Physical validity still
does not establish semantic support. FILE_ONLY and archived DV identities are not fresh
business READY/index authorization.

Historical expert leads were checked against the current named cases, not applied by
number to unrelated new questions:

| Historical item | Named case | Kept boundary |
|---|---|---|
|3|e2-combine-partials|Same representation, conditional MAY, shared strong validator and referenced client compliance. No extra Warning/blanket status mandatory aspects |
|5|e2-future-leap-absence|RFC3339 §5.7 is mechanism context; Appendix D is Leap Seconds, Appendix C Leap Years. General notice is not the requested event-specific deadline |
|6|e2-version-invalidation-boundary|Host versus origin and DoS are asked. Target-URI obligation is distinct from permission for other URIs; no blanket MUST/MAY conversion |
|8|e2-cloud-counts and cw-public-006|5 essential characteristics /3 service models /4 deployment models. Enumeration of every item is not required by “how many” |

Mediated expert identity/time/independence remain unattested. These source checks do not
invent expert approval or change frozen E4 candidates/results.

## Review operations and next real execution

Open the exact `review/owner-review.html` named above. Sixteen batches (15 of12 views and
one tail batch of2; no padding) keep each original conversation family
together. The same receipt has full Markdown, structured JSON, CSV/JSON blank templates,
schemas, source text, hash manifest and portable ZIP. Raw PDFs and credentials are excluded.
Gold is visibly labeled as candidate, while all actual new model outputs/contexts/traces
remain absent/NOT_RUN. No Gold or unseen context substitutes for an actual answer.

Approve, revise, reject or mark unsure. Fill real reviewer/class, timezone-bearing time,
reason and the actual local attestation file/hash; do not fill missing metadata by inference.
APPROVE needs all eight review checks. REVISE saves proposed text/aspects without overwriting
the source. Imports are idempotent; explicit supersession preserves previous decisions;
reviewer disagreements do not enter the approved set. The CLI writes immutable events,
attestation snapshots and an immutable result snapshot. Synthetic importer controls use
separate wholly synthetic datasets; no real candidate receives a fabricated decision.

From the repository root in PowerShell (replace BUILD with the final build directory):

```powershell
.venv\Scripts\python.exe scripts/evaluation_dataset_recovery.py validate --dataset BUILD/dataset.json
.venv\Scripts\python.exe scripts/evaluation_dataset_recovery.py import --dataset BUILD/dataset.json --decisions .runtime/evaluation/recovery-20261015/actual-decisions.json --output .runtime/evaluation/recovery-20261015/actual-human-events
.venv\Scripts\python.exe scripts/evaluation_dataset_recovery.py core --dataset BUILD/dataset.json --purpose development --output .runtime/evaluation/recovery-20261015/next-development-core
```

Real entry points remain the existing Conversation submission/readback runner,
`scripts/evaluation_e2.py`, read-only Agent `/v1/agent-runs`, and Core scoring/review/
comparison through `scripts/evaluation_core.py`. The new dataset is compatible with Core
file contracts; it is **not** automatically registered in the product's legacy dataset
allowlist. Historical E2 manifests and grants cannot be reused. Real batch integration
still needs a distinct manifest, source/DV/READY/index bindings, complete input history,
tool fixture-to-real binding, prompt/config/model identities and existing admission.

Baseline/candidate comparison must use exact same approved case/version/scope/history,
predeclare one changed factor, and retain all planned slots, repeats, failures, UNKNOWN,
missing scores and per-phase accounting. Human/Judge agreement uses existing
`human-agreement`, `calibrate`, `calibration-batch` commands; missing/unavailable/uncalibrated
labels never count PASS. No calibrated Judge or semantic quality winner is claimed.

Before a second execution prompt the Owner must decide: (1) actual Gold approvals and
revisions for the selected development/regression subset; (2) independent Test custodian,
unseen source/task components and explicit opening prerequisites; (3) exact baseline and
candidate/configs and fixed execution matrix; (4) fresh finite provider/Judge task/request/
input/reserved-output/per-call/CNY/deadline limits and UNKNOWN/retry policy. Old ceilings
are not authority. Local model and isolated resource startup also need a prospective,
owned-resource plan. Formal publication remains separate.

Actual preparation files are `next-core-{development,regression,safety,engineering}-v3/`
under this task's ignored root: Core dataset, separate Gold and whitelisted execution input.
The latter excludes Gold/reference answers/aspects from `model_input`; complete legacy
prefix seed metadata stays in fixture setup, while model history uses original user questions.
Engineering `model_input` is null. `execution-preparation-final.json` binds these files and records
all absent grants/model/index/approval identities explicitly; it dispatches nothing.

## Verification and limits

The full nine gates passed: backend lint/format, configured type checking, generated API
contracts, offline tests, and frontend lint/type/tests/build. Final broad backend run:
1386 PASS /494 DESELECTED (492 service integration +2 existing tests that read Holdout labels),
with2 existing Starlette/httpx/anyio deprecation warnings. After the input whitelist and
portable filename guard,21 focused tests plus lint/format/type checks passed. Frontend74
PASS; application/frontend/API source contracts unchanged. The21 tests include actual CLI
synthetic import twice, Core export, no false approval, evidence/version/page corruption,
protected custody, deterministic exports and portable source-name escape prevention.

Core file inputs are verified38 Development /100 Regression /34 Safety /10 engineering.
Final review has81 hashed files plus manifest/ZIP/external archive digest; deterministic
re-export compares all84 files. Original and extracted Chromium checks cover182 views,
16 batches,91 relative links, readable source/Gold and editable JSON download with0 external
requests. No synthetic browser download is imported as an actual Human decision.

The52 tracked eval/corpus/contracts/prompt assets match the baseline under Git text
attributes;38 also match Git blob bytes exactly, while14 have pre-existing checkout line
ending differences. Nine E4 packet hashes match their historical preparation receipt.
This is not a full historical runtime/volume audit. Docker inventory queries were unavailable;
no Docker mutation, DB/model startup or production migration was performed. Current live
PostgreSQL/Qdrant/model state and historical full recovery are not newly certified.

Failures retained: first duplicate-question projection failure, first invalid encoding alias,
initial pypdf content-order mismatch/fontTools warnings, seven initial new-module type errors
(repaired), and the first Git audit's quoted Unicode filename error plus unnormalized
line-ending comparison. Ordinary old Provider failures/UNKNOWN remain unchanged.

Recovery v3 changes exactly one v2 case: direct translation/no-tool use has task-based
expected text and no documentary aspect/citation requirement. Its prior v2 case hash is
retained; the other181 case identities are unchanged. This removes an extra requirement,
without changing original frozen data or claiming any measured model improvement.
Any permitted paraphrase must still satisfy the question's language, verbatim-quote and
format requirements; translation cannot replace a requested exact original quotation.
