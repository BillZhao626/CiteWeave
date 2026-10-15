# Human policy decisions and cross-domain Gold revision — 2026-10-15

Status: ENGINEERING_COMPLETE / AWAITING_HUMAN_GOLD_REVIEW / SCIENCE_PENDING.
Branch: `codex/v03-evaluation-dataset-recovery`; baseline `dfa5b0b`.
Engineering commit: `fa4a7c25eb18c8ea0381013eadc25ff7f5c4e4e0`; documentation commit
is recorded in the ignored completion receipt and local Git history. No publication.
Architecture: [ADR0053](adr/0053-versioned-gold-policy-and-phase-aware-diagnostics.md).
Policy provenance: [Owner decision record](EVALUATION_OWNER_POLICY_DECISIONS.md).
Machine state: [revision state](EVALUATION_POLICY_REVISION_STATE.json).

## Delivered scope and identities

All 182 current views have a case-specific AI source audit and all eleven policy
applicability entries. The 72 telecom members come from the visible original
`citeweave-public-telecom-eval-v1` manifest joined to the current dataset/source
catalog: 56 protocol questions and 16 safety cases. Membership is not inferred
from the telecom ID prefix. No Holdout content was opened.

New Dataset v4 keeps 176 task/family units, 182 views and 230 input events.
Development38 / Regression100 / Safety44 remain unchanged. Safety exports separate
34 semantic cases and 10 engineering controls. There are 138 semantic, 22 conversation,
12 Agent and 10 engineering views. Independent Test remains 0; capacity70 is not data.
The 21 fixed materials (11 PDFs and10 original synthetic materials), every question,
prefix and split are unchanged. Evidence selections now contain731 occurrences /
514 unique ranges. Newly selected ranges use existing immutable text and offsets.

Baseline dataset SHA256:
`75d861887334eb1fd321e4ba524112664eb85d3d80ee8b94829a8d40397c5707`.
New dataset SHA256:
`14bb13cc98ae1f4ccf84b7bf04d8eaf46d444ed5b38a52c19b0331c4a607cc87`.

| Change measure | Actual count | Meaning |
|---|---:|---|
| CONFIRMED_REVISION |82|78 changed case records plus4 phase-only contract corrections |
| NO_CHANGE |99|Case data needs no correction; new common policy still applies |
| NEEDS_HUMAN_REVIEW status |1|Unchanged conditional_migration with a semantic dispute |
| Cases with semantic disputes |2|Includes revised two_source_dependencies; overlaps status counts |
| Changed Gold |74|New reference/required-aspect version; no old Gold overwritten |
| Changed required-aspect definitions |62|Question-scoped obligations, not blanket easier scoring |
| Changed evidence selections |21|Complete subject/condition/version spans and grouping |
| Changed classification |14|10 telecom and4 public independent-fact combinations |
| Agent execution contracts |12|Phase-aware necessity/retry distinct from final-answer text |
| Telecom case-data changes |31|Other41 telecom cases unchanged after review |
| New policy sidecars / rubric / RULE metrics |182 /1 /2|Rubric cross-domain-gold-policy@1 |
| Actual new Human approvals / Judge / model executions |0 /0 /0|No quality or accuracy result |

Capability counts are76 fact extraction,14 multiple-document extraction,4 joint
reasoning,22 conversation state,11 Agent-task classification,11 evidence validity,
34 safety and10 engineering. One of the12 Agent tasks is classified joint reasoning;
these capability and case-kind denominators must not be added together.

## Concrete corrections

The complete 182-row matrix and72-row Telecom Gold Audit Matrix are in the review
pack. Every row records original/new case hashes, exact changed fields, fixed source
versions/locators, required-aspect/evidence/category flags, rule applicability,
subject/modality/state checks, shared-source peers, Judge impact and pending review.
These are AI audit records, not72 Human approvals or model successes.

| Priority case | Source-grounded disposition |
|---|---|
| telecom005,016 |Independent MQTT/HTTP3 and IPv6/TLS facts become multi-document extraction |
| telecom020 |Fixed RFC9846 §4.6 retained; early_data present MUST send after server Finished, absent MUST NOT, separate obligations |
| telecom025 |SETTINGS first on control stream required; unasked error code optional; DTLS timeliness is an independent fact |
| telecom026 |Finite-network assumption and Internet drop context added; gateway/proxy role retained; independent combination |
| telecom031 |Both MQTT requirements retained: Topic Alias Maximum default0 and Remaining Length excludes its own encoding |
| telecom049 |IPv6 header position and TLS shared-PSK prerequisite are independent facts |
| telecom050 |TCP half-close direction and permitted behavior retained; no forced change |

Other telecom repairs preserve client/server responsibility, MQTT field scope,
SHOULD/MAY strength, CoAP unreliable-transport reasons, and TLS usage-limit MUST
with the early-data KeyUpdate exception. Optional examples/narration are removed
from mandatory aspects without dropping requested section numbers or real conditions.
Public NIST repairs restore headings/subjects and split requested counts. RFC9111
Authorization now separates default restriction, explicit directive permission,
directive-specific constraints and later reuse; optional multi-response handling
is not a mandatory answer branch.

Versioned synthetic manuals retain old checks and inheritance evidence. The unasked
new permit is optional for joint_support, but required where the question asks about
the complete Revision2 release conditions. Stop/zero/record/new-permit aspects are
separate. Whether "retains both checks" also inherits the recording action remains
explicitly disputed in conditional_migration and two_source_dependencies.

## Reusable implementation and limits

`gold_policy.py` implements A–G policy sidecars, exact evidence AND/OR membership,
phase/retry metrics and a provisional diagnostic over Core ReviewPlan/StructuredGrade.
It reuses Core semantic_vector and the replay-checked Agent evaluator. The existing
`evaluation_core.py policy-diagnostic` command accepts the preparation, bound policy,
review plan/labels and optional matching synthetic scenario/trace. Missing labels,
missing tool dimensions, wrong evidence identity or history-only evidence cannot
become a positive semantic result. No case-ID or protocol keyword scoring exists.

The input contract keeps planned tools, supplied observations and actual traces
distinct. REQUIRED before a call is not changed to FORBIDDEN after an error. DENIED
does not prove absence of a fact. A no-tool translation need not explain tool avoidance.
Successful tools cannot conceal an incorrect answer, nor can a correct answer hide
invalid or unauthorized calls. This adapter currently accepts Core synthetic traces;
it does not establish a live native Agent execution result.

The rubric preserves six existing semantic dimensions and adds the two phase RULE
metrics. Previous rubric definitions and scores are untouched. Changed Gold/rubric
scores are not directly comparable with old scores. Human import governance remains
the existing attestation-bound workflow. Policy approval is never a per-case approval.

Tests supply explicit semantic labels for MUST/MAY, role, version, entailment and
Chinese/English paraphrases. They prove contract propagation and fail-closed binding,
not a deterministic language-understanding oracle or Judge accuracy. Question anchors
prove textual membership only; relevance still needs Human review. Shared-source
or related-family variants are not independent samples.

## Validation and retained failures

The nine required gates passed: backend lint/format,13-file mypy, generated API
contracts, offline tests and frontend lint/type/tests/build. Broad backend run:
1429 passed /494 deselected /0 failed /0 skipped, with2 dependency deprecation warnings.
The494 are492 integration tests plus2 deliberately deselected protected-label readers.
Frontend:74 passed. Subsequent final focused tests:70 passed /0 failed /0 skipped,
including44 policy,21 preparation and5 PDF-marker controls. These overlap the broad
suite and must not be added as unique tests. Final lint/format/13-file mypy pass.
No database/runtime integration was executed in this file-contract task.

Physical verification covers488 PDF ranges across70 pages in11 fixed PDFs and26
original fixture ranges:408 direct text,78 layout fallback,2 isolated superscript
fallback,0 unresolved. The two NIST ranges were visually inspected on rendered fixed
pages6/7; the verifier checks a preceding canonical marker and smaller raised glyph,
records coordinates and leaves source bytes/offsets unchanged. Tests reject ordinary
body digits, an absent/wrong marker and changed claim text. pypdf fontTools warnings
and Poppler missing-font warnings are retained; this is occurrence verification,
not semantic approval. The initial2 unresolved occurrences remain in the prior receipt.

The review has HTML, full readable Markdown, structured JSON,85-member hash manifest
and portable ZIP beside one another. Browser tests cover182 views/16batches/276
relative links, changed/telecom/all filters, blank forms, synthetic download only,
mobile layout and zero external requests on original and extracted copies. Actual
outputs/contexts/traces remain absent and NOT_RUN; Gold is never substituted for them.
Fresh construction versus canonical reload is checked byte-for-byte for88 files including ZIP.

Retained ordinary failures include the initial NIST heading lookup, reverse-diff
missing-key handling, a misplaced test assertion, and a rendering test fixture missing
its contracts list. The first deterministic reload exposed unsorted HTML JSON;
sorted rendering and a regression test repair it. Earlier candidate directories,
PDF failures, browser receipts and failed logs remain available under the ignored root.
An extra `ruff format --check .` outside the configured gate found pre-existing
unformatted code fences in `docs/M1_API_USAGE.md`; that unrelated document is unchanged.
The configured src/tests/scripts/migrations format gate passes.
The extra-format and initial render-fixture failures were captured in conversation
tool output, not separate local raw logs; `additional-failures.json` states that limit.

Preservation check:49 allowlisted original tracked file byte hashes match the prior
receipt;3 protected-path entries were excluded before reading. The original v3 dataset
hash and81 original review manifest members match. This is an explicit subset check,
not a full historical/runtime/volume audit. No Docker mutation or resource startup,
provider call, migration, runtime/default change or publication occurred. Current Docker
inventory was not refreshed; the previous UNAVAILABLE observation is not a new inventory.
Historical database recovery remains PARTIALLY_VERIFIED.

## Review operation and next gates

Final root:
`.runtime/evaluation/recovery-20261015/policy-revision-20261015/final-candidate-v4-r2/`.
Open `review/owner-review.html`. Full content is `review/OWNER_REVIEW_FULL_TEXT.md`;
matrices are `review/CROSS_DOMAIN_IMPACT.md` and `review/TELECOM_AUDIT.md`;
structured policy is `review/policy-review.json`; portable package is
`review/owner-review-package.zip`. All are local ignored artifacts. The original
attachment is archived outside the portable review as provenance, not published.

Prioritize changed Development and the two disputes, then telecom high-risk changes,
semantic Safety and exposed Regression. The99 unchanged cases remain accessible;
the UI does not force rereading them. All172 semantic/task Golds still need real
case-bound decisions. Ten engineering controls remain code/fixture contracts; this
task did not rerun all service fault scenarios or turn them into semantic Gold.

Next real evaluation requires actual Human decisions as applicable, independent
Test custody/unseen-source/freeze/opening governance, exact candidate/rubric/matrix
and READY source bindings, and distinct finite Provider/Judge authority. No old paid
balance authorizes continuation. Judge calibration requires real answer labels and
cannot be inferred from this synthetic suite. Release remains unauthorized.

The13-message history case verifies scope/version/state semantics only. A separate
future performance plan must freeze history lengths/token sizes (including hundreds
of turns), fixtures and baseline/candidate; measure React virtualization/render/heap,
model input/output/latency/resource use and multi-turn state correctness separately,
with repeats, timeouts and limits. All such capacity/throughput/real-model performance
results are NOT_RUN/NOT_MEASURED in this delivery.
