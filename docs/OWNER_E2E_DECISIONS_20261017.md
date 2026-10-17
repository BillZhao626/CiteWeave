# Owner E2E Quality Decisions & Final Closure Scope

Decision date: 2026-10-17 (Asia/Shanghai).
Source: Owner message in this chat, titled “CiteWeave v0.3.0 — Owner E2E
Quality Decisions & Final Closure Scope”. This file is an implementation
transcription, not a hash of the raw chat transport and not a Human approval
receipt. Product package/API/UI versions remain the local bounded RC versions.

Status: OWNER_REVIEW_DECISIONS_CONFIRMED / HUMAN_GOLD_APPROVAL_PENDING /
V030_RELEASE_NO_GO. Basis: original33 Pilot, latest complete33 regression,
120 execution records, 15 representative reviews, prior D1–D5 and current R1–R5.
These authorize case semantics and scoring rules, not certification of all33
Gold, answers or Judge accuracy.

| ID | Case | Confirmed instruction |
| --- | --- | --- |
| D1 | cw-primary-h3-content-length-exception | Separate correct HEAD main answer from volunteered Content-Length assertions; separately review their correctness and severity. |
| D2 | cw-primary-h3-control-stream | Retain fixed source rules; apply R3, without inventing unique precedence. |
| D3 | cw-primary-quic-reset-directions | Original received/sent direction mismatch remains GOLD_QUESTION_MISMATCH. Original and new sender-v2 task stay separate; sender task NOT_RUN. |
| D4 | cw-primary-mqtt-qos2-transaction-boundary | Original FAILED stays FAILED; latest R5 semantic decision cannot retroactively accept it. |
| D5 | cw-primary-mqtt-receive-quota | QoS>0 supplementary explanation is not an independent required answer. Candidate PASS still needs actual cited support review. |
| R1 | cw-primary-h3-0rtt-settings | Current task semantic FAIL: opening/closing contradict the body's core conclusion. Retain correct necessary-aspect credit. Historical Run remains ACCEPTED. Valid Citation cannot imply task success. Add a general contradiction check. |
| R2 | cw-primary-cache-qualified-no-cache | Current answer PARTIAL. Qualified and bare no-cache differ; implementation limitations remain necessary. Field-specific handling is not widely implemented and may be treated as bare no-cache. General rules cannot unconditionally override the special case. |
| R3 | cw-primary-h3-control-stream | Check first-frame non-SETTINGS and control-stream DATA rules, conditions and error codes separately. Where no unique precedence is explicit, stating both accurately can pass the first-frame aspect. Other necessary aspects remain independent. Versioned Gold candidate with fixed source basis; no historical Gold edit. |
| R4 | cw-primary-quic-persistent-congestion | User explicitly supplies threshold3. 255ms calculation and comparison to300ms can PASS the main task without proving3 universal. Separately assess claims that a normative example proves a general parameter. Task-level severity depends on actual misleading effect. |
| R5 | cw-primary-mqtt-qos2-transaction-boundary | Latest actual Agent answer earns development semantic PASS: protocol acknowledgment differs from database commit, with business idempotency/log/correlation evidence needed. Original FAILED remains FAILED. COMPLETED alone does not imply semantic PASS. Formal Gold approval needs a separate review contract. |

Every decision must bind Case, Gold, Run, evaluation version and sources.
Additional evidence review must use fixed source text, retain disputes and must
not invent further Owner adjudications. Confirmed principles need no repeat
Owner consultation.

Preserve original33=20 legal terminal states and full repair rounds31/28/31.
Latest round reused20 validated single-turn Interpreter intents; retain that
execution mode, all four actual Agent statuses and the independent citation probe.
Retain original FAILED/UNKNOWN/BLOCKED, provider requests/responses/citations,
Tool Trace/EvidencePack/DocumentVersion, Judge labels/INVALID and Gold/Rubric/SHA.
Never combine best answers from different rounds. Reassessment is a separate
POST_HOC_RESCORING version and never changes Runtime state.

Next phase name: **CiteWeave v0.3.0 — Semantic Quality Closure & Final E2E
Validation** (milestone name, not a published version).

Authorized scope A: version D1–D5/R1–R5, candidate Gold/Rubric and independent
diffs, preserving old versions and scores.
Scope B: general fixes for conclusion contradictions, refusal despite evidence,
party/direction errors, necessary-aspect omissions and example/constant confusion.
Existing Prompt/Formatter/evidence organization/necessary validation may change.
No new retrieval framework or unbounded RRF search; no case-ID answer hardcoding.
Scope C: constrain Judge metric/unit identities, retain strict Schema/failures,
deterministic tests and no-Provider replay first. Real Judge needs new independent
authorization; no accuracy claim before Human paired calibration.
Scope D: after freezing the candidate, one complete33 with fixed model/Prompt/
Gold/source identities, preferably all actual Interpreter paths, separating
execution/semantics and retaining failures/cost/performance denominators.
New paid calls need new independent explicit authority.
Scope E: deliver actual execution/evaluation/Human scope/Judge status/limitations,
GO/CONDITIONAL GO/NO-GO recommendation and independent v0.4 development boundary.
Development gains are not independent Test certification.

Stop engineering closure when all ten decisions are versioned, confirmed severe
defects have general regressions, authorization/source/citation/history invariants
are preserved, Judge engineering has a verifiable conclusion, fixed actual E2E is
run or explicitly blocked by new authority, and true quality/release results are
reported. A remaining NO-GO can freeze this phase; no endless score optimization.

No Push/Merge/Tag/Release, independent Test unsealing, formal Human approval import
or new paid Provider calls without formal authorization. Final status axes:
OWNER_CASE_DECISIONS_CONFIRMED; DEVELOPMENT_QUALITY_EVALUATED;
HUMAN_GOLD_APPROVAL_PENDING; INDEPENDENT_TEST_NOT_RUN; RELEASE_NOT_AUTHORIZED.
