# E5-B RAG Quality Closure / A0 Read-Only Agent — delivery

2026-10-11, Asia/Shanghai. **ENGINEERING_EXECUTION_COMPLETE / RAG_QUALITY_PARTIAL /
A0_REAL_E2E_PARTIAL / SCIENCE_PENDING.** All independently executable work under
this task's finite authorization is delivered. The original six Agent tasks include
five failures; a repaired, fully native multi-decision final answer has not been
verified. Neither quality closure nor Gate B's full real end-to-end acceptance is
claimed. Scientific pending fields do not stand in for engineering results.

## Identity and authority

Verified clean baseline `b03cdf5c1b2d3518608395e6b140fbdd7fcdcabc`; local branch
`codex/v03-e5b-a0`. Engineering delivery source
`ec9de22e48f5ec7257d4cff3f2f37c0e79ba5357`; this report is committed separately.
Actual paid sources are deliberately separate:

| Execution | Immutable source | What actually ran |
| --- | --- | --- |
| `attempt-01` | `d3af367afc032d727613cc29e61a052877284f3d` | Eight RAG turns, fourteen requests |
| `continuation-02` | `d2a8e3791278cb2fe0d477fd2d0b67fe6f4d3622` | Six Agent tasks, one organization Judge |
| `finish-01` | `5da088d824d4e9c8ad5403bcb58c5c65cb52fd70` | One never-sent held-out Judge; provider-free native proposal replay |

All receipts live under ignored `.runtime/evaluation/e5b/session-20261011/`.
Preregistered manifests, source certificates, actual request bodies, exact Provider
responses, execution identities and conservative reservations are preserved.
Continuation grants deduct completed parent reservations and cannot dispatch RAG
again. Original failure and NOT_RUN receipts remain alongside later distinct
continuations. Local commits only: no push, PR, merge, tag, Release or publication.
No private audit/old RAGFlow source, prompts, credentials or data were used.

The authorized 8 RAG turns and 6 Agent tasks are exhausted. Four Judge slots were
planned; two have no actual SHOULD answer and remain NOT_RUN. These slots are not
authority to substitute new answers, retry completed calls or restart a campaign.
The unused monetary ceiling does not override task limits. No further paid action
or automatic restart is authorized by this delivery.

## RAG: actual outcomes and comparison limits

The baseline arm uses paragraph60; the candidate arm uses the new bounded group60
ordering. Both use opt-in Interpretation v3, the same source snapshot, question
scenario, model alias and frozen rubric/limits. The dependent follow-up consumes
each arm's own actual predecessor. Consequently, the actual histories differ and
are not an identical-state causal comparison. Provider stochasticity and an
unpinnable model alias further limit causal inference. Production defaults remain
unchanged; no semantic winner or candidate default promotion is recommended.

| Task, in each arm | Baseline | Candidate | Actual semantic observation, AI provisional |
| --- | --- | --- | --- |
| RFC2119 MUST / REQUIRED / SHALL | ACCEPTED | ACCEPTED | Both state the absolute requirement with supporting citations; candidate also mentions supported requirement-level qualification |
| Correction to SHOULD / RECOMMENDED | UNKNOWN | UNKNOWN | `interpretation_incomplete_provenance`; no Generation, no user answer, no semantic pair |
| NIST / IETF organization and GPU scope | ACCEPTED | ACCEPTED | NIST supported, IETF attribution omitted in both; GPU absence is scoped to provided evidence |
| RFC9111 invalidation / historical boundary | ACCEPTED | ACCEPTED | Baseline answers current rule; candidate returns exact `证据不足，无法回答。` despite identical evidence text |

Total: **8 attempted / 6 ACCEPTED / 2 UNKNOWN / 0 FAILED / 0 NOT_RUN / 0 SKIPPED**.
ACCEPTED is a durable workflow result, not semantic correctness. The candidate
version answer is a refusal subset of the six Accepted results.

The baseline version answer includes the current unsafe/non-error/target-URI rule,
optional other-URI invalidation and origin restriction, supported by RFC9111. Its
historical paragraph cites Appendix B, whose actual source heading is **Changes
from RFC7234**. This is insufficient for a certified RFC2616-to-RFC9111 comparison.
The candidate's refusal leaves supported current-rule content unanswered. Identical
organization/version evidence text allows direct inspection of answer variability,
but one outcome per arm does not prove a causal regression from retrieval policy.
MUST contexts differ; their paired comparison is narrower still.

`ai-provisional-rag-review.json` contains **24 AI-authored atomic claim proposals
across all eight tasks**, with exact answer substrings/offsets/output hashes,
context citations and immutable version references. They are not human labels or
Provider Judge results. Each task's raw output, user-visible answer, actual sent
Generation context, claim/aspect assessment, before/after binding and limits appear
in all five review formats. Missing answers are explicit null values and retain
their planned positions. Human/Owner/calibrated assessments remain PENDING.

## Interpretation root cause and regressions

The existing contextual task fact cannot simultaneously represent a follow-up's
new instruction without conflicting with the existing topic/task transition rule.
Opt-in v3 adds provenance-bound current `turn_task`, leaving legacy DTOs/default
serialization and contextual invariants intact. Current instruction evidence must
cover the literal current question, never a UUID substituted as text.

Both actual SHOULD drafts now identify the current task, but promote the previous
question into a historical topic although the persisted topic is null. Baseline's
MUST predecessor retained typed MUST/REQUIRED/SHALL entities and RFC2119 constraint;
candidate's predecessor retained no typed facts. The provenance guard correctly
rejects both forged historical topics; no fact is silently invented or dropped.

Provider-free v4 enumerates only exact typed historical/state choices in prompt and
JSON Schema. `v4-provider-free-replay.json` binds byte-exact original histories and
invalid drafts: both remain rejected, and prior Acceptance is unchanged. A separately
authored baseline proposal can legally inherit its actual RFC2119 constraint;
the factless candidate can only safely CLARIFY. This proves legal/illegal guard
behavior, not model v4 reliability or a generated SHOULD answer. No paid v4 send
or historical UNKNOWN retry occurred.

Regressions cover legal correction/shift, distinct current/contextual task roles,
forged historical origins/UUID misuse, null typed history, topic/task conflicts,
unchanged legacy DTO serialization and immutable failed receipts.

## Evidence groups, polarity and stage loss

The new default-off candidate retains ranked seeds and orders physical complete
groups by decreasing represented fraction, then incremental union-character cost
and seed-rank ties. It receives no Gold, task keyword or desired polarity. Groups
remain within the same Parent/artifact/version; offsets, membership and scope are
unchanged. Pack ceilings remain 6400 characters, 2048 BGE tokens and 96 atoms;
addition is bounded by `min(seed_chars, 3200)`. Query-specific polarity heuristics,
unbounded neighbors and default rank changes were rejected; see ADR0044.

Three provider-free probe attempts are retained. Probe01 stops after a local model
timeout; probe02 completes 65/65 observations but exposes reverse-polarity loss
under the earlier cost ordering. Probe03 tests revised density ordering on five
policies × thirteen queries: **64 successful / 1 FAILED** (paragraph60/http-host
local TimeoutError). The failed cell remains in the 65-cell denominator.

| Boundary | Observed evidence result | Remaining limit |
| --- | --- | --- |
| SHOULD necessary ranges | 260/260 under paragraph60 and group60 | Opposite-rule seed retained; no actual SHOULD Generation |
| SHOULD NOT reverse control | Paragraph132/333 → group333/333; full group0→1 | Provider-free retrieval improvement only |
| MUST NOT reverse control | 67/129 under all five policies | Heading/body cross Parent IDs; do not guess an unauthorized group |
| MUST definition | Complete in both; Pack842→707 characters | Both actual answers supported; no controlled semantic winner |
| NIST/IETF ownership | Dense and BM25 full-group recall each0.5; union/RRF1.0; pool60/BGE/Pack0.5 | IETF lost at pool truncation before BGE |
| Version comparison | Full historical group recall0 at recorded stages | Current RFC9111 predicates are present; whole-group0 is not absence of all relevant evidence |

The original nine questions × five policies have 45 explicit stage/range rows in
`probe-03/range-diagnostics-v2.json`. The original diagnostic incorrectly reports
BGE pair counts as zero by matching the wrong route name; v2 explicitly records
that derivative repair (`rerank` route), preserving original observations and
`range-diagnostics.json`. Twenty before/after reverse-control rows, exact original
control source quotations and missing ranges are in
`reverse-control-range-diagnostics.json`. These are AI-authored development controls,
not a representative or human-certified benchmark.

Finite probe03 BGE workload: pool20 mean20 pairs/median0.596s (13 observations);
pool60 mean51.692 pairs/median0.897s (13); line60 median0.875s (13);
paragraph60 mean51/median0.813s (12 successful); group60 mean51.692/median0.884s
(13). These finite, order-sensitive observations are not performance guarantees.

Actual end-to-end RAG times (baseline/candidate): MUST20.905/18.572s;
ownership22.685/21.356s; version23.866/22.478s; rejected SHOULD13.687/11.901s.
MUST uses52 BGE pairs each (1.282/1.014s); ownership60 (3.150/2.549s);
version60 (3.562/3.539s). SHOULD never reaches BGE/Generation. Full operational
phase and cost breakdown is in `actual-rag-metrics.json`; setup/rebinding overhead
is separate from runtime. No latency or cost optimum is claimed.

## A0 architecture and durable boundaries

Native DeepSeek Function Calling was selected so actual model decisions, function
arguments and tool observations remain visible without introducing an orchestration
framework. The finite application-owned loop permits **4 decisions / 6 tool calls**,
strict tool/argument schemas, ≤4096 argument bytes, 90s task deadline, 25s transport,
8s tool limit, 65536-byte response ceiling and conservative 0.35CNY/task reservation.
Agent requests reserve ≤32000 input tokens and 1024 output tokens per decision.
Document observations are untrusted data. Documentary finals require authorized
immutable citations; physical quote validity alone does not prove semantic support.
The no-tool exceptions are the fixed capability statement or scoped canonical refusal.

The registry has exactly three read-only tools: structural document search,
authorized immutable document metadata, and exact evidence-span reading. JSON
Schemas are generated from API/domain types. Scope is checked before model and
database access; READY source versions, exact offsets, span text/hash and citation
identity are revalidated. Unknown names, extra fields, malformed arguments, denied
scope, timeout and injected errors produce bounded structured results. Repeated
effective tool arguments are memoized as REPLAY. Model proposals grant no authority.

PostgreSQL owns run status, immutable configuration, Trace and Provider phases.
Alembic0015 adds `cw6_agent_runs` and exclusive Agent ownership to the existing
`cw4_provider_phases`; old rows/semantics stay unchanged. Reservation identities,
terminal results and phase ownership are protected by constraints/triggers.
Downgrade refuses receipt deletion. Only UUID/OID/marker-owned isolated databases
were migrated; no business migration was applied.

Admission persists a stable key before sending; durable claims and PREPARED →
DISPATCHED precede external I/O. A claimed execution cannot dispatch twice. Lost
dispatched work becomes UNKNOWN, never automatically retried. An expired task can
terminate safely without reissuing its model decision. The campaign journal is a
shared finite ceiling, not a replacement business ledger. Provider error bodies,
credentials and full DSNs are never product output.

FastAPI exposes explicit-injection POST/GET/expired-terminate routes, auth and Origin
checks. Default public runtime remains unavailable (503). Existing React Ask supports
`?ask=agent`, persists request/key before POST, reloads exact readback, shows status,
tools, citations/PDF links and Trace, and requires a new explicit task after terminal
completion. No automatic POST retry. BackgroundTasks is bounded local A0 execution,
not a production durable scheduler or HA claim. Celery remains the future durable
execution option under a separately specified outbox/claim contract.

LangGraph is deferred until branching/checkpoint semantics require it and every
node's replay safety is specified. MCP needs remote tool identity/trust/capability
and side-effect contracts. Long-term Memory needs explicit accepted-fact and scope
governance. LangChain wrappers, multi-agent and unrelated infrastructure add no
necessary A0 capability here. See ADR0044 for alternatives and migration impact.

## A0 actual results, defect and provider-free repair

All six tasks were admitted once and made one completed native Provider request:

| Planned task | Original terminal result | Actual original tool execution |
| --- | --- | --- |
| Single evidence lookup | FAILED, `agent_call_identity_invalid` | 0 |
| Multi-source lookup | FAILED, same reason | 0 |
| Direct capability question | COMPLETED | 0, fixed capability answer |
| Missing evidence | FAILED, same reason | 0 |
| Unauthorized document request | FAILED, same reason | 0 |
| Tool failure scenario | FAILED, same reason | 0 |

Five native responses propose seven tools but include optional positional `index`
metadata even in non-streaming responses. The original strict call-envelope check
rejects that field before tool execution. Raw model proposals are retained. The
repair accepts an integer index only if equal to its array position, rejects unknown
fields/invalid indices, preserves raw response bytes and strips response metadata
only from the next assistant request. Positive and negative regressions, including
owned-PG native wire-mock persistence, pass. Original FAILED results stay immutable.

`finish-01/provider-free-native-proposal-*.json` replays each exact completed first
response after proving its request body equals the original task's first request.
Under unchanged real PG/Qdrant/E5/BGE scope, the seven native proposals yield
**5 OK / 1 DENIED / 1 ERROR**. Multi-source supplemental metadata and exact-span
reads are separately marked **AI-authored provider-free proposals**, both OK.
The original tool preflight also executes real search/metadata/span tools (3 OK).
Next model messages contain real observations but are captured **NOT_SENT**.
There is no manufactured second model response or final answer and no upgraded
original task result. This verifies the repaired adapter/tool boundary only.

Thus actual Function Calling responses and actual tools are both observed, but a
single live native task that consumes the repaired tool observation and produces a
grounded final is **NOT_VERIFIED**. Gate B's full end-to-end requirement is PARTIAL.
The six-task cap forbids retrying failed tasks to manufacture that acceptance.

Original browser admission reached POST202 and terminal PG readback, then its
locator matched textarea and answer bubble twice and failed before reload assertion.
The failed trace is retained. After repair, six read-only Chromium cases run against
actual frozen views and real restored authorization, with exact reload/readback,
terminal error/capability UI and no JavaScript errors. A second six-case run verifies
the final layout. Those runs send no new admission/Provider calls and do not count
as native final-answer success.

The frozen Evaluation Core A1–A5 receives six receipt-bound Agent evaluations via
`agent_live.py`; native phases, proposals, durable tool projections and subsequent
observations have distinct bindings. CONTROLLED_PRODUCT identifies the controlled
environment, not external independent verification. Lifecycle completion is not A4
task success. Without actual human labels, support/task-success fields stay MISSING;
failures retain A5 errors and costs. No synthetic trace is substituted for actual
results, and no Core taxonomy, Acceptance or metric denominator was redefined.

## Exploratory Judge and feedback

Four planned v4 Judge positions: **1 SCORED / 1 INVALID / 2 NOT_RUN**, all
UNCALIBRATED. Organization Judge returns an IETF aspect-completeness false PASS,
although its context-sufficiency FAIL identifies missing IETF evidence. The held-out
version negative contains deliberately false any-host and invented-history claims;
it is a **SYNTHETIC_CONTROL**, not the candidate's actual refusal. Its transport
completes but response omits required `context_sufficiency` and adds nineteen
unplanned rule metrics, so validation yields INVALID. Raw negative FAIL labels are
preserved for inspection and never imported as SCORED assessments. Exact plan
hashes are checked. No Judge retry or post-result prompt v5 experiment occurred.

The first held-out plan construction failed before dispatch because segmentation
identity omitted aspects. The corrected never-sent slot uses a distinct source,
offline preflight and one-request residual grant. Two SHOULD positions remain
NOT_RUN because actual Generation never occurred. Historic Judge/E2/E5 receipts
and all previous UNKNOWN results are unchanged.

Human Development Review = **0**; formal accuracy, precision, Recall, F1 and Judge
calibration = **NOT_MEASURED**. Owner labels are blank, nonblind development inputs
when supplied, not invented independence/adjudication. Candidate answers, controls,
AI claim proposals and exploratory Judge opinions are visibly separate.

## Accounting

| Actual completed requests | Count |
| --- | ---: |
| Interpretation | 8 |
| Generation | 6 |
| Agent decisions | 6 |
| Judge | 2 |
| Total | **22** |

Actual usage: **59822 input / 9066 output tokens**. Shared conservative reservations:
**86183 input / 55296 output tokens**. Price-based estimate **0.08391832CNY**;
conservative risk reservation **0.614734CNY**; actual bill **UNAVAILABLE**. Ceiling
5CNY; reserved/actual requests remain below the preregistered physical44 ceiling.
No unknown transport, automatic retry, historical redispatch or replacement RAG/
Agent task. Per-source actual accounting is preserved in each root's `budget-final`
and the combined `cost-summary.json`; estimates are not invoices.

## Full review package and verification

Final entry `.runtime/evaluation/e5b/session-20261011/view-03/` has all **18 planned
positions:8 RAG+6 Agent+4 Judge**, including UNKNOWN/FAILED/INVALID/NOT_RUN.
One canonical receipt-bound model generates these five synchronized files:

- `owner-review.html`
- `OWNER_REVIEW_FULL_TEXT.md`
- `review-data.json`
- `review-manifest.json`
- `owner-review-package.zip`

The Markdown contains complete task identity, current input/history, raw model and
actual user answers, actual sent context, claims/aspects, tool trace, before/after
comparison and limitations. HTML embeds the same JSON, shows raw answers directly
and keeps complete context/trace in expandable sections; it requires no child-page
navigation. JSON preserves exact raw data. Manifest binds107 files, byte sizes,
SHA256 and relative receipt paths; deterministic ZIP preserves attribution and
excludes credentials. ZIP self-hash is external to avoid circularity:
`1e660cec7e1a4245ff83a2b4a855e6068a9ae40267ad5f25edabd2c9d0f28e27`.

Exporter verification passes task/execution/arm/output/context/version/claim-offset
and tool-observation bindings, all107 file hashes and byte-identical repeated
generation. Tampered arm/execution/output/observation regressions reject. Exact ZIP
extraction verifies107 hashes. Chromium verifies both original and independently
unpacked directories:18 task cards,18 anchors, embedded JSON equality, three
download byte comparisons, full visible actual outputs and zero JavaScript errors.
`portable-browser-verification.json` and screenshots retain evidence. No Provider
calls are used for export or browsing. Earlier view01/view02 and failed setups are
retained. AGENTS.md permanently requires the five-format delivery for Owner HTML.

## Engineering verification and retained failures

Final gate receipts `.runtime/evaluation/e3/e5b-final-gates-02/`: **9/9 PASS**:
backend Ruff lint/format, configured mypy, generated API types, offline pytest,
frontend lint/typecheck/tests/build. **1286 offline PASS / 469 integration deselected /
74 frontend PASS**; configured mypy9 source files. Focused A0/review tests43 PASS.
Owned PostgreSQL final tests **52 PASS**, including migration0008→0015, old ledger
rows, scope, immutable state, native index envelope, idempotent effective results,
expired/unknown no-redispatch and API lifecycle. Wire mocks here are not real native
Provider completion. Six read-only UI workflows pass twice; two portable browser
workflows pass. Integration deselection is reported rather than called a full-suite
pass. Final1286 count is not the sum of overlapping focused runs.

Retained failures include initial DTO/reservation assertions and formatting/marker
setup; export variable lint errors; the original missing model-adapter constructor
after RAG completion; continuation01 restore transport failure before sends; local
probe timeouts; first held-out construction error; original browser locator error;
two mistyped focused test filenames (no tests ran); and owned-PG03's missing
integration environment leading to skip/JUnit serialization failure. Corrected
commands/results have new receipt directories. Final audit01 hit Windows subprocess
decoding before cleanup; explicit UTF-8 audit02 passed. Existing two Starlette/anyio
deprecation warnings, tokenizer length warning and Vite >500kB chunk warning remain.
No failures are erased or counted as successes.

Frozen `foundation/contracts.py`, Core definitions and product `hybrid.py` are
unchanged from baseline; opt-in adapters/subtypes preserve old serialization and
default behavior. No default ranking/Prompt/Acceptance or evidence-offset change.
No unconfigured broad mypy result is substituted for configured gates.

## Resources, custody and limits

The prior exact snapshot is restored and fully verified seven times in fresh
UUID/OID/marker-owned databases: attempt01, continuation02, finish01, probes01/02/03,
and final UI readback02. Each validates READY/PUBLISHED bindings, immutable blobs
and all7796 external children against the snapshot. One separate continuation01
restore fails before callback/send, with owned cleanup retained. Restore-specific
transport timeout is bounded separately; product query timeouts/retries are unchanged.

Final owned UUID databases **0**, owned Qdrant collections **0**, model processes
stopped after executable/parent identity verification. Both reused test containers
were identified by full ID, owner label, pinned image and loopback mapping before
stop. **All35 original container identities/final stopped states and21 volume names
match the captured start exactly**; old RAGFlow resources remain stopped and retained.
No global prune/reset. No business database was started, queried or migrated here.

Historical1690 small receipt/review files rehash exactly; this is a captured subset,
not a full old-data untouched claim.874 explicit nonprivate text files (tracked
allowed text plus final review export text) contain no configured secret values.
No private paths or raw admin config are in the package; no binary dump or unknown
secret certification is claimed. Raw runtime assets remain ignored. Historical
database recovery stays **PARTIALLY_VERIFIED**; this task does not cure missing
preincident evidence. Secret-scan/resource/custody receipts remain under the run root.

## Next bounded work

1. Obtain actual Owner development labels from these exact answer/context versions;
   independently adjudicate formal Human Gold before any Judge calibration claim.
2. Under new precise paid authority, test v4 on both actual predecessor states and
   the repaired native tool-observation→second-decision→cited-final path. Preserve
   original failures and use new task identities; do not retry historical UNKNOWN.
3. Diagnose IETF loss before rerank and RFC2616 version-specific evidence admission;
   test source-balanced finite candidate selection without Gold/polarity heuristics.
4. Specify safe treatment of cross-Parent MUST NOT heading/body and residual opposite
   seeds; measure complete answers, not just range coverage, before default promotion.
5. Keep strict Judge predicate controls and schema compliance; the new false PASS
   and INVALID results rule out a reliability/calibration claim.

No further paid work, production migration, Agent default activation or publication
follows automatically. The [state](EVALUATION_E5B_A0_STATE.json),
[plan](EVALUATION_E5B_A0_PLAN.md), [ADR0044](adr/0044-a0-read-only-agent-and-e5b-quality-controls.md)
and HANDOFF record the same bounded result.
