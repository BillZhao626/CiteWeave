# E1-B real components, Gold quality and Benchmark readiness

Started2026-10-09; final verification2026-10-10 Asia/Shanghai. Owner's attached
E1-B request authorizes provider-free autonomous engineering and isolated real
components. Latest formal release/package/API stays0.2.0. No paid campaign or
publication authority. Final gates, resource checks and stopped-state restoration
are complete; exact outcomes belong to
[execution register](V03_E1B_EXECUTION_LOG.md) and HANDOFF.

## Executive summary and evidence levels

**E1B_IMPLEMENTATION_COMPLETE / REAL_COMPONENT_VERIFIED.** All independently
executable authorized engineering and required regressions are complete.

Actual **REAL_COMPONENT_VERIFIED** evidence now exists for frozen public PDFs
through existing ingestion and committed READY, E5/Dense/BM25/RRF/BGE/Pack,
PG binding/readback, external index verification and production serialization.
The final isolated run passed1 integration scenario in484.19s:4 PDFs,855 external
children,14 planned/completed Development tasks,14 exact observed/unobserved
candidate/rank/Pack pairs. These are diagnostic engineering executions, not
14 independent benchmark successes or a real-generator accuracy score.

**HUMAN_GOLD_PENDING / JUDGE_CALIBRATION_PENDING /
BENCHMARK_CERTIFICATION_PENDING.** No LLM received the serialized evidence;
semantic use remains NOT_ASSESSED. Source-range coverage is PROVISIONAL and
observed misses/losses are preserved. No product tuning was performed.

| Level | Exact delivered evidence |
| --- | --- |
| DESIGNED | Source/family independence and200/400 construction/workload plan, thirteen capabilities, source-disjoint E2/Judge protocol and finite authority prerequisites |
| IMPLEMENTED | Product-path real verification harness, delegating observations, separate certificate profile, provisional union/range/retention/loss diagnostics, new-version aspect proposals, positive/negative controls, blind Judge inputs/paired identity and null missing statistics |
| TESTED | Meaningful identity/denominator/parallel-union/partial-range/observation/error propagation tests and full provider-free gates; actual commands/results in register |
| LIVE_VERIFIED |4 real immutable PDFs, real model weights/tokenizers on CUDA, product ingestion/PG READY, exact Qdrant855 child identities/counts,14 query pairs,137 observed local-model calls and32 observed Qdrant branch calls, serialized generation input |
| HUMAN_REVIEWED | No new actual Human approval; historical DEV-v3 approval remains unchanged in its original scope |
| UNVERIFIED | New semantic Gold/support/absence/alternatives,9 semantic controls, Judge performance, representative source/family independence, actual Conversation interpretation/history and LLM quality, independent confirmation and Agent capability |

## Implementation and architecture

New foundation modules:
[e1b_preparation](../src/citeweave/evaluation/foundation/e1b_preparation.py) authors
explicit canonical-location/task/aspect proposals and new legacy Gold version2;
[e1b_reporting](../src/citeweave/evaluation/foundation/e1b_reporting.py) adds
PROVISIONAL finite interval/group/aspect/edge diagnostics;
[e1b_controls](../src/citeweave/evaluation/foundation/e1b_controls.py) validates
deletion/version and equivalent full-vs-split AND/OR geometry, plus measured dense
cosine outside declared ranges; [live_observation](../src/citeweave/evaluation/foundation/live_observation.py)
delegates once to existing model/Qdrant seams and retains safe local inputs/timing.
[Judge preparation](../src/citeweave/evaluation/foundation/judge_preparation.py)
supplements old counts with precise blind input and assessment-pair validation,
precision/recall/F1 and explicit unmeasured states. [Identity](../src/citeweave/evaluation/foundation/identity.py)
adds E1B_PROVIDER_FREE/real-components-v1; E0 admission still rejects it.

[Export script](../scripts/evaluation_e1b.py),
[unit contracts](../tests/test_evaluation_e1b_readiness.py) and
[real integration](../tests/test_evaluation_e1b_live.py) use current project code.
[ADR0035](adr/0035-provider-free-real-component-verification.md) records alternatives,
trust boundaries and zero migration impact. PostgreSQL remains authority; files
reference observed facts. No second runtime, ledger, infrastructure/framework,
business migration, API/frontend, product ranking/Prompt/Acceptance/ledger change.

## Actual real-component identity and receipts

HEAD9846007dc8fb77715f18ded05e5fd8357e22c108 on codex/final-public-handoff,
with inherited E0/E1-A and new E1-B uncommitted bytes. Final execution certificate:
`d266ece954ed259bbbad017f7aa74a6f0e8188e4c11ab0308af61248e94728ab`.
Recipe and execution certificates are separate: recipe freezes source/task/location/
configuration before ingestion; execution additionally binds actual Dataset/Gold/
groups/aspects and real DV/canonical/parser/index bindings before querying.
Full SHA manifests, actual Git tree and identities remain in ignored artifacts.
The final241-file certificate was reverified against current source after the
offline/PG gates and append-only review/coverage finalization.

| Component | Actual execution identity / boundary |
| --- | --- |
| E5 | intfloat/multilingual-e5-small revision614241f622f53c4eeff9890bdc4f31cfecc418b3;384 normalized dense dimensions; query/passsage prefixes and256 token bound; actual weights/tokenizer/config hashes checked before/after |
| BGE | BAAI/bge-reranker-v2-m3 revision953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e; max pair512; actual local rerank and candidate input/output ranks/scores/token accounting recorded |
| Environment | torch2.13.0+cu126, sentence-transformers5.6.0, NVIDIA RTX4060 Laptop GPU; resident gateway selects float16 CUDA, four CPU threads; explicit GPU/local observations only, no capacity claim |
| Qdrant | Existing project server1.16.3; named dense cosine/BM25 sparse vectors; new fenced attempt collections only; exact product child-payload/count verification after real indexing |
| BM25/RRF | Existing per-build vocabulary/IDF/hash, analyzer/k1=1.5/b=0.75; branch40, RRF k60, pool20; no ranking/config tuning |
| Canonical | Existing general-text-pdf-v1 ingestion, glyph-structure-v2 parser, immutable stored canonical/structure/child/Span membership; source hashes and authorized workspace/KB/DV/index fences verified |
| Pack/context | Existing selection/expansion/budgets/decisions and precise prompt_json; real production generation_messages invoked with explicitly local intent DTO; no Provider dispatch or semantic-use claim |

| Frozen source | READY product children = verified external points |
| --- | ---: |
| RFC2119 |77|
| RFC3339 |627|
| NIST SP800-145 |27|
| USGS Circular1301 (2006) |124|

Raw source SHA values, DV/workspace/KB UUIDs, canonical/tree/member hashes,
IndexRow/job/fence names, exact source ranges, collection configuration and model
file hashes are in `index-*.json`, `configuration-frozen.json`, certificates and
recipe. No synthetic PUBLISHED/READY row was inserted. Temporary PG data is
dropped after verification; exported readbacks are historical execution evidence,
not currently live application records. E2 must recreate/rebind/freeze its own run.

Final ignored receipt root:
`.runtime/evaluation/e1b/session-20261009/live-final/`.
Per-task snapshot identity, full candidates, branch ranks/payload hashes, BGE
input/output/token/timing, Pack selection/expansion/drop decisions, exact physical
Span/source identity, context hash and undispatched status are exported.
137 model calls/32 branch calls refer only to the observed query half; unobserved
queries, ingestion/tokenization and earlier runs are not added as independent data.
Four real-ingestion attempts committed READY; no worker/broker dispatch was tested.

## Provisional retrieval attribution

All14 tasks completed their chain and exact equivalence comparison. Thirteen have
nonempty declared support; the scoped unanswerable task has an undefined support
denominator. Nine of those13 retained all declared groups in Pack; this is finite
provisional coverage, not9 correct answers or semantic sufficiency.

| Task | Direct finite-range observation |
| --- | --- |
| e1b-must | Declared MUST group absent from Dense/BM25 union; broader/unlisted semantic alternatives may exist |
| e1b-hour | Declared RFC3339 hour group absent from branch union; semantic use unassessed |
| e1b-normative-years | Both groups in union; years lost at RRF top20, MUST lost at Pack; multiple distinct losses preserved |
| e1b-entity | Both source groups in candidates/BGE, lost from Pack; inspect actual budget/selection decisions rather than infer a generator cause |
| Other9 nonempty tasks | Declared groups retained, including supported part of partial request and USGS title/timeline; unsupported-part refusal still needs Human review |
| e1b-insufficient | No declared necessary support; generated answer/refusal NOT_ASSESSED, no vacuous PASS |

Dense and BM25 are parallel, their union can jointly cover an AND group neither
branch completes alone. Character coverage deduplicates overlapping intervals.
Retention reports upstream denominator, lost and added groups separately; empty/
unobserved denominators stay null. No final answer is generated and no causal
semantic generation blame is assigned. Completeness/sufficiency definitions of
the old scored metrics remain unchanged and MISSING for pending Gold.

## Gold, controls and Judge readiness

Eight E1-A packets are revised as new Gold version2 with exact previous-Gold
references. All old range lists/hashes are verified unchanged. They now contain
15 independently reviewable necessary aspects, including Essential5/Service3/
Deployment4. Correctness and completeness use independent generic review units;
the scorer is not hardcoded to the NIST question. Also export14 indexed Development
packets with28 aspects, partial/unsupported scope sidecar and corrected-history
effective-query limits. Total22 candidate packets/44 blind+proposal HTML views
are review versions/views, not22 independent reviewed families.

The final indexed sample has21 distinct exact new-parser SourceRanges and36
range references across tasks. Old22 legacy ranges are retained separately; a
new parser cannot inherit their canonical/offset identity by substring repair.
Blind source review contains no generated model answer or peer judgement. Full
authorized parsed sources and original PDFs support absence/alternatives review.
Actual reviewers, timestamps, rationale, disagreement and independent adjudication
must be supplied through existing [Gold import](../scripts/evaluation_gold_review.py).
Generated decision forms have null decisions/people, not APPROVE. Gold lifecycle
remains Candidate→Evidence→Aspect→Proposal→Human→Disagreement→Adjudication→Revision.
The ignored `session-20261009/delivery/human-review-index.html` links all22
blind/proposal pairs and empty decision forms. Fourteen new per-unit sidecars
include necessary-aspect decisions, full-scope alternatives/absence review and
the partial request's separate unsupported-request boundary. They are scaffolds,
not completed Human decisions. Actual declarations use the existing import CLI;
Owner attestation and independent people remain external prerequisites.

Preserved10 original control definitions:3 physical/rule controls,7 semantic
pairs pending. E1-B adds2 positive paraphrase/presentation pairs, yielding12
preparation controls,9 semantic pairs/9 blind Judge inputs pending. A further
three geometric templates (necessary-witness deletion, exact-text full OR split
AND representation/overlapping union, wrong edition) execute on each of13
nonempty real-source tasks:39 overlapping deterministic checks, not39 semantic
experiments or independent samples. Manipulated interval inputs are explicitly
distinct from product index writes. Legal alternatives retain exact text; their
underlying semantic necessity still needs Human review.

Each task also exports the highest dense-cosine observed candidate with zero
overlap with declared ranges. Values range0.80929494–0.92672324 in this run;
no threshold was preregistered for “highly similar” and Human semantic irrelevance
is unverified. Score/rank/index/candidate/span identities are available for review.
No membership-based context-relevance claim or automatic semantic PASS is made.

Judge inputs bind Task/Gold/Rubric, controlled output/input kind, full authorized
evidence, planned atomic candidate units, segmentation and prompt identity; expected
mutation labels stay in a separate control file. History/document overlays are
labelled control inputs, not observed LLM answers. Some segmentation proposals
still need atomic Human validation before calibration. Paired assessments must
have identical output/evidence/segmentation/rubric and membership. Precision/recall/
F1/confusion/critical miss reporting is implemented; actual pairs0, measurements
NOT_MEASURED. The9 prepared candidate units are not0 missing executions: their
per-unit calibration records explicitly remain pending, while0 describes actual
Human/Judge paired measurements. Human-human agreement also NOT_MEASURED.

## Benchmark/E2 limits and next decisions

[Coverage/construction](V03_E1B_BENCHMARK_READINESS.md) retains200/400 as a
reasoned authoring target with primary strata, source quotas, difficulty, real
people/work assumptions, pilot/expansion conditions, DEV/Regression/Confirmation/
Challenge separation and statistical limits. USGS adds one conservative source
component; metadata does not prove semantic independence. Historical156 views/
9 components, revised8 labels and new14 indexed records remain distinct exposure
and correlation entries. New14 indexed tasks form2 conservative components; all
new Gold is exposed/PROVISIONAL. No sealed source or content is opened.
The final combined export has178 catalogue records and10 conservative connected
components, including historical156, eight revised labels and14 indexed tasks.
It also exports an explicit thirteen-capability tag matrix, retaining the old
coverage-v1 aliases separately. Rows overlap; family independence remains unknown.
Conflict/noise/counterfactual candidates and measured noise do not become reviewed
semantic tasks; Agent/tool execution remains zero.

[E2 preregistration](V03_E1B_PREREGISTRATION.md) is ready for Owner decisions,
with exact provider/model/account/Prompt, Human Gold/rubric/Judge approvals,
arm/task/repeat plan, primary/secondary/hard metrics, all-plan missingness,
cluster uncertainty, finite calls/tokens/CNY/deadline and stop/recertification.
Fields requiring real people/authority stay null. No E2 dispatch, winning arm,
representative quality certificate or Agent runtime is implied.

## Validation, environment and Git safety

Final provider-free gate: **1025 backend PASS /459 integration DESELECTED /
0FAIL /0SKIP;72 frontend PASS**. Backend lint/format342 files, generated OpenAPI/
TypeScript, frontend lint/typecheck/build and document checks pass. Final isolated
E1-A/E0 PG regression: **5PASS /0FAIL /0SKIP**. Real E1-B integration:
**1PASS /0FAIL /0SKIP**, with14 completed query pairs. These counts overlap the
focused runs and are not added together. The offline gate does not test the459
integration scenarios; six distinct integration tests were selected separately,
leaving453 integration scenarios unexecuted in E1-B.

Two existing Python deprecation warnings and the existing Vite>500kB warning
remain. Synthetic unit labels validate contracts/geometry, not semantic Gold or
LLM quality. See [actual commands/register](V03_E1B_EXECUTION_LOG.md); all original
failed runs remain intact. Evaluation/harness defects were corrected narrowly:
Task revision reference, explicit synthetic split-span char map, actual runtime
configuration identity key and bounded license tag. No schema/ranking/Gold
weakening or product strategy change was needed. Real coverage losses remain
diagnostic findings, not test failures repaired by tuning.

Exact application19-table hashes/database list before/after,
original264 collection names and delayed metadata/count baseline comparison,
owned cleanup and stopped-service inventory are retained locally. Original point
contents were neither read nor snapshotted; no content-hash comparison is claimed.
Only four final owned collections were deleted after job/version/fence ownership
verification; earlier three-document run cleaned only its own three collections.
All original containers/volumes retained; RAGFlow stays stopped. Original PG/Qdrant
and the session's hidden gateway are restored to stopped state after regression.
All recorded comparisons match. The first gateway stop's immediate listener
check raced asynchronous process exit; its failed cleanup check is retained.
Independent readback proved both owned processes and listener gone, then recovery
stopped only the two project containers. Final running-container count is zero.

All E0/E1-A/E1-B source changes remain local/uncommitted at the original HEAD.
No commit/push/PR/merge/tag/Release, paid Provider/Judge, sealed/private opening,
training, model replacement, ranking/Prompt tuning or business semantic change.
Approved portfolio PNGs/PDF and all prior receipts/Gold remain untouched.
