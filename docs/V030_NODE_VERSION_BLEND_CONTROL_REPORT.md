# Node and same-version retrieval: actual bounded controls

Status: EXPERIMENTAL / NOT_READY_FOR_PAID_VALIDATION / RELEASE_NO_GO, 2026-10-19.

The fixed-query study contains36 actual navigation turns from two separately identified exposed Development cohorts:32 captured final-validation02 turns and4 develop12 targets. It covers101 exact English queries and202 actual recall arms. Only the node child-ID filter varies; query vectors, source version/index and other scope predicates are identical. All202 arms complete. Node hit sets reproduce the historical sets;95/101 orders reproduce exactly. Six changed orders have identical vectors and hit sets; cause not established. This is not a fresh Interpreter or an answer-quality run.

Raw target reference ranges improve62/93 to81/93 on27 historical targets. Broader RRF20 loses part of that gain (72/93). A derived node-first interleave retains81/93 in aggregate, but loses one prior RTT cap range. Recent4 targets improve13/14 to14/14 in that derived pool. These are exposed provisional reference counts, not semantic support, generated answers or Human grades. Prefixes and D3 original-question/sender-Gold mismatch are explicitly excluded only from these target reference counts; all actual execution positions remain.

The experimental navigation-v5 implementation keeps separate node/version branches and RRF, then interleaves child IDs under the existing20-child/query and60-BGE-pair total limits. Source binding, exact quote, six real anchors, twelve derived units and all byte/atom/token limits remain. Defaults are false and earlier profiles remain unchanged. See ADR0074.

Actual controls discovered and repaired three engineering problems:

- Attempt08 supplied all8 bindings to an exact-snapshot observer, which correctly rejected it. Some broader retrievals also expanded full parents of every raw hit and exceeded the existing2000-atom bound. The candidate now reads full geometry only for admitted pooled children, retaining the same bound. All72 failed08 records remain; missing raw Packs are explicitly NOT_AVAILABLE, not reconstructed.
- Attempt09 completed all36 baseline retrievals and18 candidate retrievals;18 candidate observer failures expose different route discovery anchors for the same immutable unit. The blend now binds the first eligible real occurrence as canonical and preserves each route discovery separately. Exact parent/span/text and anchor intersections remain checked. All72 raw retrieval records and original18 failures stay unchanged.
- Attempt10 uses the corrected product source: baseline36/36 retrievals complete; candidate28/36 complete,8 timeouts. Attempt11 uses the same424 source files with lower-memory exact binding hydration and explicit timing: baseline36/36 complete; candidate31/36 complete,5 timeouts. These experiments are not combined into an all-success result. Helper memory/instrumentation and wall-clock conditions differ, so8to5 is not a clean causal memory estimate.

Neither actual control10 nor11 invokes the Generator or paid Provider/Judge. Actual retrieved Packs are NOT_SENT generation proposals. Local BGE sees only its recorded actual query/unit input. No retrieved Gold or later context is called an actual LLM answer.

## Complete position status table

Every row below is planned in each experiment. COMPLETE means local retrieval plus strict component observation completed; it does not mean task-quality PASS. FAILED states retain their actual failure traces and partial observations.

| Position | Source cohort | Case / actual turn | Control10 baseline / candidate | Control11 baseline / candidate |
|---:|---|---|---|---|
| 1 | final-validation-02 | cw-primary-tcp-version-source-identity | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 2 | final-validation-02 | cw-primary-h3-goaway-retry | COMPLETE / FAILED:TimeoutError | COMPLETE / FAILED:TimeoutError |
| 3 | final-validation-02 | cw-primary-h3-early-response | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 4 | final-validation-02 | cw-primary-h3-content-length-exception | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 5 | final-validation-02 | cw-primary-h3-control-stream | COMPLETE / FAILED:TimeoutError | COMPLETE / FAILED:TimeoutError |
| 6 | final-validation-02 | cw-primary-h3-push-credit-safety | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 7 | final-validation-02 | cw-primary-h3-0rtt-settings | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 8 | final-validation-02 | cw-primary-h3-settings-unknown-reserved__T2 | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 9 | final-validation-02 | cw-primary-h3-settings-unknown-reserved | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 10 | final-validation-02 | cw-primary-quic-amplification-pto | COMPLETE / FAILED:TimeoutError | COMPLETE / COMPLETE |
| 11 | final-validation-02 | cw-primary-quic-reset-directions | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 12 | final-validation-02 | cw-primary-quic-final-size | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 13 | final-validation-02 | cw-primary-quic-stream-limit__T1 | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 14 | final-validation-02 | cw-primary-quic-stream-limit__T2 | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 15 | final-validation-02 | cw-primary-quic-stream-limit | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 16 | final-validation-02 | cw-primary-quic-migration-confirmation | COMPLETE / FAILED:TimeoutError | COMPLETE / FAILED:TimeoutError |
| 17 | final-validation-02 | cw-primary-quic-stream-order | COMPLETE / FAILED:TimeoutError | COMPLETE / COMPLETE |
| 18 | final-validation-02 | cw-primary-quic-latency-guarantee | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 19 | final-validation-02 | cw-primary-quic-rtt-sample | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 20 | final-validation-02 | cw-primary-quic-pto-calculation | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 21 | final-validation-02 | cw-primary-quic-probe-window | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 22 | final-validation-02 | cw-primary-quic-0rtt-replay-business | COMPLETE / FAILED:TimeoutError | COMPLETE / COMPLETE |
| 23 | final-validation-02 | cw-primary-quic-post-handshake-auth | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 24 | final-validation-02 | cw-primary-tcp-zero-window__T2 | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 25 | final-validation-02 | cw-primary-tcp-zero-window | COMPLETE / FAILED:TimeoutError | COMPLETE / COMPLETE |
| 26 | final-validation-02 | cw-primary-tcp-simultaneous-open | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 27 | final-validation-02 | cw-primary-tcp-effective-mss | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 28 | final-validation-02 | cw-primary-cache-auth-stale | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 29 | final-validation-02 | cw-primary-cache-must-understand | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 30 | final-validation-02 | cw-primary-cache-qualified-no-cache | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 31 | final-validation-02 | cw-primary-mqtt-receive-quota | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 32 | final-validation-02 | cw-primary-mqtt-expiry-separation | COMPLETE / FAILED:TimeoutError | COMPLETE / COMPLETE |
| 33 | develop-12 | cw-primary-h3-control-stream | COMPLETE / COMPLETE | COMPLETE / FAILED:TimeoutError |
| 34 | develop-12 | cw-primary-quic-rtt-sample | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 35 | develop-12 | cw-primary-quic-key-discard-recovery | COMPLETE / COMPLETE | COMPLETE / COMPLETE |
| 36 | develop-12 | cw-primary-tcp-zero-window | COMPLETE / COMPLETE | COMPLETE / FAILED:TimeoutError |

## Reference counting with explicit missing denominators

Only fully paired, scorable target positions contribute to each matched comparison below. Failed positions remain missing and cannot be dropped from runtime success. The denominators differ between experiments, so do not compare their aggregate totals as the same task set.

| Experiment / cohort | Planned target pairs | Complete matched pairs | Baseline exact ranges / aspects | Candidate exact ranges / aspects | Missing positions |
|---|---:|---:|---|---|---|
| 10 / develop-12 | 4 | 4 | 13/14 / 11/12 | 12/14 / 10/12 | [] |
| 10 / final-validation-02 | 27 | 19 | 33/63 / 30/53 | 36/63 / 29/53 | [2, 5, 10, 16, 17, 22, 25, 32] |
| 11 / develop-12 | 4 | 2 | 5/6 / 4/5 | 5/6 / 4/5 | [33, 36] |
| 11 / final-validation-02 | 27 | 24 | 43/82 / 37/68 | 49/82 / 38/68 | [2, 5, 16] |

Control10 recent4 illustrates the quality tradeoff: control stream gains the independent DATA/H3_FRAME_UNEXPECTED rule but loses flow-control SHOULD; RTT gains the complete cap/min_rtt-floor conjunction but loses local min_rtt measurement text. Key-discard/recovery stays complete in both actual sources. Zero-window retains its source mechanism/timing/boundary. This is AI_PROVISIONAL source reading only, with no generated answer or Human PASS. Control11 recent control/zero positions time out, so their later Packs are NOT_AVAILABLE and are not filled with control10 output.

## Actual retrieved source examples, Generator NOT_SENT

The locators below identify actual control10 Pack rows; exact text remains in the ignored complete source-notes receipt and actual raw retrieval files. Evidence IDs and physical PDF pages come from their actual unit membership. Separate original lines are not merged into one new quote.

Actual retrieved Pack: `cw-primary-h3-control-stream`, control10 position33; no answer generated.

- E23; version `b4e3d960-40a9-4db3-9d5f-d29f26b19c29`; Evidence `983cff13-89b7-563a-ad25-c8073cba153b`; physical PDF pages [27]; unchanged original quote retained in the ignored source-notes receipt.
- E24; version `b4e3d960-40a9-4db3-9d5f-d29f26b19c29`; Evidence `2420761d-d657-5810-b2c4-98dcea2abcf4`; physical PDF pages [27]; unchanged original quote retained in the ignored source-notes receipt.
- E25; version `b4e3d960-40a9-4db3-9d5f-d29f26b19c29`; Evidence `69f73e6e-81e9-5c72-a3bf-1c52387ea953`; physical PDF pages [27]; unchanged original quote retained in the ignored source-notes receipt.

Actual retrieved Pack: `cw-primary-quic-rtt-sample`, control10 position34; no answer generated.

- E32; version `e3b262c5-166c-4093-8e4a-c2c96a1efe0a`; Evidence `3f88d6e2-a13c-5523-b2f6-d8405119b792`; physical PDF pages [10]; unchanged original quote retained in the ignored source-notes receipt.
- E33; version `e3b262c5-166c-4093-8e4a-c2c96a1efe0a`; Evidence `adfa72df-5821-52e3-a0ed-ec1976d67de6`; physical PDF pages [10]; unchanged original quote retained in the ignored source-notes receipt.
- E34; version `e3b262c5-166c-4093-8e4a-c2c96a1efe0a`; Evidence `9d7a4b59-32d3-544b-be84-0ca0406792d4`; physical PDF pages [10]; unchanged original quote retained in the ignored source-notes receipt.
- E35; version `e3b262c5-166c-4093-8e4a-c2c96a1efe0a`; Evidence `d0e7c910-965c-5445-a9b2-2e1da61f9c68`; physical PDF pages [10]; unchanged original quote retained in the ignored source-notes receipt.
- E36; version `e3b262c5-166c-4093-8e4a-c2c96a1efe0a`; Evidence `1de89144-9c64-55f3-b274-88acd5edb652`; physical PDF pages [10]; unchanged original quote retained in the ignored source-notes receipt.

## Measured remaining budget and next bounded repair

Control11 keeps the existing2-second binding/selection budget. Baseline median remaining time at selection entry is1.844seconds; candidate1.063seconds. Median selection time is461.5ms and485ms respectively. These stage samples are not end-to-end product latency or a performance certification. Five candidate timeouts enter selection with only about94to578ms remaining. GOAWAY spends1.656seconds in binding, leaving344ms;8 subsequent token checks reach the deadline. Both geometry/binding cost and repeated counted network operations matter. The exact deeper split still needs the existing detailed stage observer; memory alone is not established as root cause.

A private batch-count proposal explores possible seed prefixes without publishing a Pack, fetches their real exact counts in bounded batches, and then runs the unchanged greedy selector using only verified exact-text counts. A rejection that changes the path uses additional real counts; failures propagate. It requires complete seed-only material, at most128 speculative strings/512KiB. It never publishes its zero-cost internal plan or raises a token/context/deadline limit. It is NOT INSTALLED.

Authored controls are24 paired comparisons producing48 completed exact Pack outputs, including forced token rejections; internal planning passes stop before Pack construction. A separate failure-propagation control returns no Pack. The first status label incorrectly called these48controls; the actual24-row receipt is preserved and a hash-bound correction records the proper denominator. Actual pinned local BGE Tokenizer checks cover9 authored pairs, preserving complete Pack bytes/fields and candidate states while reducing actual local token-count HTTP requests in total64to14. This is count/selection equivalence, not semantic accuracy or product-latency evidence: its direct local transport does not test the product Circuit. No source-based quality score or actual generated answer is inferred.

Next: install only an explicit reviewed batching candidate, preserve source/default/deadline guards, test actual failure paths, and repeat bounded whole retrieval controls before paid dispatch. Evidence-selection tradeoffs, fragment/literal metadata handling, Agent behavior and all release quality gates remain unresolved. Do not start a new full33 candidate on the strength of these raw reference counts.

## Reproduction and remaining release boundaries

The ignored root `.runtime/evaluation/release-quality-20261017` retains the complete control07 manifests/raw branch vectors/results, control08/09 failures, all72 states for each control10/11, raw Packs before observation, exact source-file manifests, source reference diagnostics and timing profiles. Relevant terminal receipts are `node-version-blend-control10-terminal.json` and `node-version-blend-control11-terminal.json`. Actual tokenizer requests/responses are in `seed-count-batching-real-tokenizer-01/actual-tokenizer-calls.json`; authored count correction is `seed-count-batching-prototype-controls-02-count-correction.json`. Prototype source remains private and unapplied.

Same grant and paid journal remain110 logical tasks,294 generation-related and90 Judge reservations;354 COMPLETED and30 historical KNOWN_NOT_SENT;39 pilot reservations; reservedCNY31.611830/invoice unavailable. No paid request or Judge was added. Original full33 pair28/33then32/33 remains GateAFAIL. Formal Human0/HUMAN_PENDING; current-output Judge29SCORED1INVALID without Human calibration; independent Test NOT_RUN/no authorized entry per Owner. No new personnel request, Test data opening, business schema, default activation or publication.

Resource final05 verifies no owned UUID database/collection/model listener, exact model-owner08 processes stopped, all41 containers stopped/all27 volumes retained/historical39 unchanged. Docker Desktop stays running. Prior verified review07(103 positions),08(3) and09(4) remain the actual-answer review delivery; this diagnostic report does not replace or rescore them.

Final gate21 passes all nine configured checks:1754 offline backend tests,
495 deselected (including two protected-content readers),74 frontend tests and
two existing dependency warnings. The78 focused navigation/selection contracts
are covered by that run. These engineering checks do not change any actual
control failure, semantic assessment, Human or release gate.
