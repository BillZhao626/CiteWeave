# CiteWeave Memory closure & end-to-end retrieval quality

2026-12-11 historical batch; **active development continues. Product Goal remains PARTIAL. Keep the old defaults.**
Parent `875fb7b`; development branch `codex/memory-retrieval-20261211`.
No main merge, release, schema migration, frontend source redesign or private-corpus publication.

**2026-12-12 correction and continuation:** the Owner rejected closure; see
[the active follow-through](EVIDENCE_CONTINUATION_20261212.md). The old driver
passed recall policy only for literal `candidate`/`guidance`, so B/D letter arms
enabled the new lifecycle contract but still used `current-v1` recall. Actual
answers and scores below remain; they do not prove a complete lexical-v1 Memory
comparison. The new independent Evidence study records effective RuntimePolicy
and holds old Memory constant. The regressing combination is paused.

Independent Evidence continuation,24 actual completed requests: I02 now has
old-Memory A/E evidence for wrongYes→qualifiedNo. On four frozen first-use
confirmation parents, Strict1/4→2/4, necessary3/11→6/11, published4/4→3/4.
TaskGroup's special KeyboardInterrupt/SystemExit rule is a real untuned content
gain; one invalid-citation publication failure has an identical Writer input
across arms and remains in the full denominator. This is narrow support for
retaining the successor option, not a broad product/default adoption decision.
The second source-interval prototype subsequently completed its approved16-call
follow-through. It has real ASY03 development and ASY04 first-use autonomous
Strict gains, while ASY01 loses publication; three autonomous parents are
Strict0/3→2/3, necessary1/9→6/9, published3/3→2/3. ASY05 is a separate
fixed-actual-Interpreter control, not an autonomous baseline; necessary1/3→2/3,
Strict still partial. [Actual evidence and independent opt-in decision](EVIDENCE_SOURCE_CORRIDOR_RESULT.md).

## Actual user outcomes and adoption

| Comparison | A: original Memory / Retrieval | D: lifecycle candidate / five seeds |
| --- | ---: | ---: |
| Scheduled primary parents | 11 | 11 |
| Published / full denominator | 10/11 | 7/11 |
| Strict / full denominator | 6/11 (54.5%) | 4/11 (36.4%) |
| Necessary answer aspects | 17/24 | 11/24 |
| New-question confirmation only | 6/8 Strict | 4/8 Strict |
| Both-published subset | 3/7 Strict, 11/16 aspects | 4/7 Strict, 11/16 aspects |
| Empty-session 20-turn live chain | 18/20 published; 13/20 strict turns | 17/20 published; 14/20 strict turns |
| Live necessary aspects / complete parent | 17/26; 0/1 whole-chain pass | 17/26; 0/1 whole-chain pass |

Primary paired Strict outcomes: **one win, seven ties, three losses**. The losses
P01/F02/F06 are publication failures, not measured regressions in published answer
content. The R02 win removes an unsupported Windows restore exception; necessary
aspects were already present in both answers. This is not evidence that recall improved.
The seven both-published pairs must not replace the eleven-parent denominator.

B (Memory only): 0/2 Strict, 1/2 published, 0/4 aspects. C (five seeds only):
0/1 Strict, 1/1 published, 0/2 aspects. These small diagnostic arms are D01/I02
subsets, not comparable full-cohort scores. On I02, **all four arms publish the
wrong Yes**. D01 B stops at `topic_return_provenance_required`.

**Decision:** reject default adoption of the combined/five-seed candidate. Retain
`current-v1`, the inherited opt-in `lexical-v1`, and the negative
`lexical-guidance-v2` result. New lifecycle and retrieval switches remain off by
default. Keep the final boundary candidate opt-in for further development; its
one repaired development parent and one passing confirmation parent do not
establish a broad quality gain. No new version was published.

## Memory: real write succeeds; lifecycle closure does not

Two independent L01 sessions start empty and submit the same twenty questions
through normal authenticated conversation endpoints. Neither has prewritten
future state. They cover explicit configuration, follow-ups, independent topics,
distant return, correction, withdrawal and continuation. Their twenty correlated
turns are **one parent per arm**, not forty independent samples. Source UUIDs
differ across the initial independent databases; authorized manual versions and
bytes are identical and recorded. Historical diagnostic prefixes are separately
labelled authored fixtures.

The baseline first answer correctly explains strict XPASS but publishes no state.
The candidate first turn writes active scoped `release_gate.pytest_xfail_strict`
with its actual introducing Turn and Acceptance. S03, S04 and S05 independently
show current exact-source writes. Hypothetical/no-retain and unresolved alternatives
leave `put=[]` and no active configuration; S03's explicit later choice writes.
S04's second empty conversation asks for clarification instead of importing the
first conversation's setting; its later documentary check times out.

The bounded mechanism in [memory_lifecycle.py](../src/citeweave/memory_lifecycle.py)
adds the existing key catalogue and typed fact/write contract to the Interpreter.
It does not classify intent by keywords or synthesize a missing fact/put. Its
second iteration permits an identity-only correction dependency only after the
unchanged interpreter proves `rewrite_required`, proves the effective current-only
correction, and records a hash-bound operation. The normal validation stays authoritative.

**Unfixed:** L01 candidate distant return ignores the old true setting; topic
shifts already deactivate it. At turn12, the answer uses false and a new active
item is created under a *different* key; `replaces=[]`, and the old true item was
already inactive. Turn13 uses false correctly. This is not active same-key
supersession. At turn17 both remembered items were already inactive and
`deactivate=[]`; the correct default answer does not demonstrate an active
withdrawal. The standalone S05 correction is unpublished at
`interpretation_state_actions_legacy_correction_conflict`: its correction and
withdraw mentions disagree, with an invented quote fragment also visible. Its
next answer uses stale true. Chinese/English v1 corrections likewise failed at
`rewrite_required`. No reliable complete active-write → correction → use →
withdrawal chain passed. **Memory acceptance is PARTIAL.**

Candidate long-chain missing turns: 10 retrieval deadline, 16
`inactive_topic_requires_return`, 20 `interpretation_relevance_origin_conflict`.
Baseline missing turns: 2 relevance-origin conflict, 12 rewrite-required. A
successful explanation alone is never counted as a durable state write.

## Retrieval: locate the first loss before changing machinery

The existing E5, identifier-aware BM25, RRF, BGE, Parent expansion and EvidencePack
were reused. [Research and source limits](RETRIEVAL_RESEARCH_SOURCES.md) record the
actual papers, official guides and job/interview samples consulted.

I02 asks whether restic files outside an included subtree may be deleted.
The original source's missing qualification is on **restic.pdf physical page3**:
when include/exclude filters are specified, only matched objects are deleted.

| Controlled path | Earliest relevant observation | Actual consequence |
| --- | --- | --- |
| Historical selected-query diagnostic | Required clause BM25 1 / Dense17 / RRF8 / BGE5; four-seed cap omits it | Five-seed local Pack includes it, 2047→1958 proxy tokens. Provider-free component evidence only. |
| New actual I02 A/B/C/D | All Interpreter outputs select the original question without old flags; necessary clause BM25 26 / RRF42 / BGE32, absent from initial dense branch | Four/five seeds both omit it. A/B Pack1719 vs C/D2032 tokens; every actual answer wrongly says Yes. |
| Final second iteration, actual D | Top BGE child ends mid-sentence; its already indexed immediate successor contains the qualification | Physical successor admitted under original four-seed limits; Pack2038 tokens; normal Writer says No with E15/E16 and warning. |

The early Memory/intent loss and the later Pack loss coexist. The first local
query pin is an Oracle-intent diagnostic; it did not show an end-to-end gain.
The final normal-path evidence intervention keeps the original selected query,
source versions and ranked pool. It changes source admission, not the answer
prompt or Gold. There was no new paid Oracle Writer or paid Judge. Full semantic
causality beyond these minimal observed controls remains unverified.

[ranked_boundary.py](../src/citeweave/ranked_boundary.py) accepts only an offered,
already indexed successor of the highest-ranked open-ended fallback child. It
reuses exact artifact/version/parent membership, ordinal order and contiguous
PDF geometry. English lowercase continuation is a deliberately narrow rule.
It adds no restic/flag-specific keyword, new text, new index, retriever or larger
budget; BGE ranks remain intact. Acceptance rechecks the physical relation.
Original four seeds and all character/atom/token caps remain. A seed may be
displaced, so default adoption requires broader protection evidence.

Second-iteration schedule was frozen before its outputs: I02 D development and
new R01 A/D confirmation, six external requests maximum, no third iteration.
I02 D changes from wrong Yes to qualified No, 0/2→2/2 necessary aspects and a
published Strict pass. R01, asking about `--overwrite if-changed`, publishes
3/3 aspects and Strict in both arms. This is **one repair plus one tie**, not a
re-evaluation of the eleven-parent final profile. R01 is now exposed; do not tune
against it and reuse it as an unseen test.

Another genuine Writer failure is R02 A: correct mtime reasoning is followed by
a Windows backup-change-detection rule presented as a restore exception. The
source sentence is real, but its scope is wrong. D omits the false extra claim.
This demonstrates why retrieval identity and semantic support are different.

## Retrieval, citation and reliability measurements

Across the eleven scheduled primary positions per main arm, the actual upstream
rank metrics are equal. Macro Recall@10 is Dense .8182, BM25/RRF/BGE .9091;
full necessary-group recall is .9091/1.0/1.0/1.0. MRR is
.3644/.4959/.5779/.5938, and scoped group-deduplicated binary-unit nDCG@10 is
.4060/.5188/.5683/.5916. These use frozen source needle groups, not a universal
graded relevance benchmark. MRR measures first relevant evidence, not all facets.

Actual Pack coverage over the full recorded thirteen groups is A11/13 vs D7/13;
missing Packs after timeouts remain uncovered. **On the same seven both-published
parents, both are 6/8**. The full difference therefore must not be described as
an isolated selection-quality effect. D's three ordinary retrieval deadlines and
P01 citation validation failure materially reduce product reliability. P02
times out in both arms. Timeout observations were serial but not repeated load
experiments and do not prove that five seeds caused GPU/service variance.

Fresh provider-free extraction of all three licensed PDFs checks **543/543 cited
occurrences** across the77 assessed positions: immutable source hash, canonical
text hash, quote hash, exact offsets, version identity, normalizer and every
character box match. Zero observed citation scope mismatches. The actual browser
opens I02 E15 at physical page3 with the corresponding highlight, Context
Inspector's original selected query, and Acceptance `93ac6f97…` containing the
same answer and next-state publication. All-claim semantic citation precision
and recall remain **UNASSESSED**; no physical-validity score is relabelled semantic
support. The I02 necessary rule and the R02 scope error were manually reviewed.

## Cost and scoring limits

The Owner grant was 300 requests / CNY10 conservative reservations, either first.
Actual: **150 requests, all external COMPLETED; CNY9.936726 reserved**, leaving
CNY0.063274. Peak/cache-miss known-usage cost bound is **CNY2.019970**; this is not
an invoice or actual billed charge. No paid Judge, no new sends for UNKNOWN
product results, and no retry of an uncertain external dispatch. Product UNKNOWN
is distinct from external UNKNOWN. The83 performed focal/live/lifecycle positions
include six development turns;77 scheduled/iteration positions have frozen-rubric
assessments. Authored history fixture turns are not independent model answers.

Seven paired parents with both full two-phase published answers have median
actual input6576→7814, output1522→1048 tokens, client elapsed25.60→20.90 seconds.
These conditional medians do not establish a production speed or cost win.
Across the primary full arm, actual input totals72046→82767 and output15309→9598;
the missing answers and shorter partial replies affect these totals. The live
chains use133524/20619 vs168210/25357 input/output tokens. E5/BGE proxy counts are
not provider billing tokens; local observation overhead is retained in traces.

Questions, necessary aspects, source groups, scope, exposure and narrowed schedule
were frozen before confirmation inspection. Twenty-four new questions plus
twelve inherited diagnoses form a36-parent blueprint; eleven are the primary
comparison, R01 is R2-only, and24 were never executed. No score is imputed to
unexecuted parents. Manuals were already exposed; new questions are not unseen
document transfer. The implementing assistant read random-masked full answers
and verified state readbacks for state-dependent criteria. This is not independent
double-blind Human/Judge assessment; no significance or broad generalization claim.

## Runnable product, reproducibility and protection

The actual local product is available at **http://127.0.0.1:18743** while its
dedicated processes run. The delivered viewer restores the real accepted
database snapshot with an identical Acceptance-row hash, then denies new model
dispatch. It supports normal existing-conversation readback, answer/citation/PDF
highlight, Context Inspector and atomic publication inspection. This is an
explicit **read-only real-product experience**, not unrestricted new paid chat.
It does not replay old wires as new model runs. The remaining reservation cannot
fund another normal full turn. Original visual sources are unchanged.

The original empty-session baseline is also restored at **http://localhost:18744**.
Using a different hostname keeps its login cookie separate from the candidate.
Its sealed dump hash and22/22 original accepted-state readbacks were checked
before deriving its restore hash; the candidate restores94 actual acceptances.
Normal authenticated GET results match archived result JSON exactly, and new
POSTs return409 with unchanged head and no provider journal in both viewers.
The baseline's final answer correctly refuses to infer CI approval from a manual;
the candidate's corresponding turn is unpublished. Both outcomes are visible.

If a viewer is stopped, the same checkpoint can be restored with a new empty
output directory using `benchmarks.system_quality --read-only --resume-from`.
The current local private configuration, original licensed corpus and pinned
tokenizer paths are required; no provider API key is needed in read-only mode.
The owned PG/Qdrant/Redis services intentionally remain running for this
experience. After stopping the viewers, `python scripts/ci_owned_services.py finish --root .runtime/quality-services`
removes only the verified owned service containers and model process, preserving
the local snapshot files. It does not prune or reset original containers/volumes.

The review package includes the full two20-turn records, actual state readbacks,
raw model requests/responses, history candidates, selected sources, selected
queries, current ranks/Packs, publication identities, explicit missing results,
scores and screenshots. `REPORT.md`, `FULL_RECEIPTS.md`, `records.json`, HTML,
SHA manifest and portable ZIP are verified together. Only the three licensed
manual projections are copied, with source attribution. Local configs, database
dumps, raw credentials and private audits remain Git-ignored.

Provider-free re-score and audit from this worktree:

```powershell
$env:PYTHONPATH="$PWD\src"
python -m benchmarks.system_quality_metrics --roots .runtime/system-quality .runtime/system-quality-final .runtime/system-quality-verified .runtime/system-quality-boundary --out .runtime/quality-assessment --assessment .runtime/quality-assessment/assessments.json
python -m benchmarks.system_quality_audit --metrics .runtime/quality-assessment/metrics.json --corpus D:/Projects/CiteWeave-RAG_个人开源重建/.runtime/memory-20261209/corpus --out .runtime/quality-assessment/supplemental-metrics.json
python scripts/check_release.py
python -m mypy
```

Use the project's existing virtual environment; the base interpreter alone does
not supply the pinned dependencies. See [the benchmark entry points](../benchmarks/system_quality.py),
[execution schedule](../benchmarks/system_quality_schedule.json) and
[ADR0144](adr/0144-system-quality-lifecycle-and-seed-budget.md) for grant-controlled
new execution. Never reuse a nonempty output directory or resend an old UNKNOWN.

Engineering verification on the final mechanism: Ruff/format,2991 backend passes,
145 explained skips and558 integration deselections; configured mypy14 files;
matching generated API contracts; frontend typecheck/lint,104 tests and build;
80 real owned-PG tests. Existing build chunk warning remains. These engineering
checks do not change the quality adoption decision. The original dirty eleven
assets, inherited commits, visual sources and Docker resources are protected.

Next priorities are semantic-key identity and active-state correction/return,
Interpreter selection of declared historical facts, then Writer scope/exception
use and measured local retrieval deadline variance. The final structural
successor profile needs a separately frozen protection cohort and independent
semantic review before any default adoption. This batch stops with those gaps;
it does not declare the full product Goal achieved.

Updated interview assets: [Memory](MEMORY_INTERVIEW_GUIDE.md),
[Retrieval24 core questions and three real project stories](RETRIEVAL_INTERVIEW_GUIDE.md),
[primary sources and deduplicated job/interview provenance](RETRIEVAL_RESEARCH_SOURCES.md).
