# v0.3.0 frozen Development validation pair

Status: ACTIVE / RELEASE_NO_GO, 2026-10-18. No Human or independent Test score.

Both fresh fixed 33-task cohorts used product HEAD `3d6e092`, the same 420 source
file hashes, original questions, source versions, models and configuration.
Candidate identity is `03cf35fe986b5deb5564f1ae4efa637530a9c6d7ced2721373a0b351e1440372`.
No previously computed interpretation was reused. Review tooling changed only
after both cohorts and the current-output Judge batch finished; its hashes are
separate from the actual product manifests.

| Actual scope | First cohort | Second cohort |
|---|---:|---:|
| Legal terminal results | 28/33 | 32/33 |
| Single-turn | 21/24 | 23/24 |
| Multi-turn | 3/4 | 4/4 |
| Agent | 3/4 | 4/4 |
| Source-version governance | 1/1 | 1/1 |
| Product UNKNOWN | 4 | 1 |
| Agent FAILED | 1 | 0 |
| AI provisional PASS/PARTIAL/FAIL/UNSURE | 8/16/7/2 | 7/20/4/2 |

Gate A fails because the first cohort misses its 32/33 minimum and required
Agent/multi-turn completion. The second cohort meets its runtime threshold;
neither runtime acceptance nor AI provisional labels certify semantic quality.
Do not combine the best aspects from different actual executions.

The first process disappeared across a reconnect alongside Docker/model service
shutdown. Its original exit code is NOT_AVAILABLE and the cause is NOT_DETERMINED.
Twenty-two positions had already been dispatched. One accepted PostgreSQL result
was recovered read-only against its completed raw Provider output; its missing
in-memory observations remain explicit. Only the eleven previously undispatched
positions then ran. No prior request was resent. The resumed process exited zero.
The second cohort ran to process exit zero with all 420 frozen hashes unchanged.

Both actual-answer audits preserve every planned position. First/second audits
checked 437/492 citations and found zero raw-generation/display text substitutions.
The first has one unavailable observer record; the second has none. A separate
Agent check verifies 64/82 citations against the evidence actually present in the
corresponding final model requests. These checks establish identity and visibility,
not semantic entailment.

Confirmed development failures include Interpreter lexical hints exceeding their
120-character contract; a first-cohort history provenance rejection; a correctly
denied invented Agent Evidence ID; incomplete or wrongly routed documentary rules;
and final answers that lose conjunctions, predicates or exception branches. The
second RTT answer incorrectly permits sampling without the newly acknowledged
largest packet condition. The first QoS2 answer reverses the rule for a new
application message after PUBCOMP. The second corrects that rule but incorrectly
makes PUBCOMP the only Packet Identifier reuse condition despite its visible
error-PUBREC alternative. Original failures and the confirmed Owner decisions stay
independent. Formal severity and Human task scores remain HUMAN_PENDING.

The current-output Judge selected thirty actual second-cohort outputs by fixed
identity/class rules, excluding governance and D3's confirmed direction mismatch.
It produced 29 SCORED and one INVALID result: 29/30 structural validity (96.67%).
The invalid GOAWAY response remains retained; it was not retried or replaced.
Only each task's first partition was sent. Real Human calibration pairs are zero;
semantic certification and F1 remain unmeasured. Earlier historical Judge batches
are separately identified and do not certify this candidate.

The same persistent authority now records 103 logical tasks, 278 generation-related
and 90 Judge reservations, 338 COMPLETED and 30 historical KNOWN_NOT_SENT states.
There is no unresolved transport state, pilot reservations remain 39, and the
largest generation count per logical task is six. CNY 30.667344 is a conservative
reservation, not an invoice. Actual billed amount is unavailable. No old grant
or balance was reused.

Nine configured engineering gates passed: 1703 backend offline tests, 74 frontend
tests, backend lint/format/type, generated contracts and frontend lint/type/build.
There are 495 deselections, including the two explicit historical PUBLIC-label
readers, and two dependency deprecation warnings. The historical label-reading
incident remains recorded; this report does not claim it never occurred. Thirty-
three focused synthetic review contracts plus one complete-pack verifier regression
passed; they are not Human scores.

Both cohort read-only UI checks passed and owned databases/eight indexes were
removed after capture. Final root checks find zero owned UUID databases or
collections, no model listener on 18081, all 41 containers stopped and all 27
volumes retained. The 39 historical containers are unchanged. Docker Desktop is
left running. Historical database recovery remains PARTIALLY_VERIFIED.

The full 103-position HTML/Markdown/JSON/editable-CSV/hash/ZIP review is verified
under the ignored release-quality root at `review-dev-07`. Original and independently
extracted programmatic and actual browser checks passed: 6670 editable units,
5587 file hash members and 2886 relative links. Both browsers checked all 103
actual questions/answers/records and CSV draft round trips with zero external
requests. Additional final-pair/D3/UNKNOWN/Agent samples passed, and system Edge
opened physical PDF page 96 from both copies. AI visual inspection of desktop,
430px mobile and native PDF screenshots is engineering QA, not Human grading.
The initial checker variable-shadowing failure, repaired checker, regression test
and unavailable headless PDF attempts remain retained; no artifact output was
rewritten to pass. The delivery proof records original export and successful
checker hashes separately. D3's original three Gold aspects remain visible,
with two scorable and one explicitly unscorable; no automatic whole-task PASS or
denominator reduction is allowed. Human submissions remain zero. The Owner has
confirmed there is no authorized isolated independent Test entry or report path;
Test remains NOT_RUN and does not block further Development engineering.

The RTT causal witness further establishes that the actual first condition ending
in `and` and its colon introducer were rejected by the physical-unit punctuation
heuristic. A provider-free proposal replay on the original READY parent preserves
all original spans/order and joins the introducer and both conditions into five
atoms (269 characters). Seven synthetic grammar controls pass. This proposal is
not installed or activated; token measurement, reranking and generation remain
NOT_RUN, and no semantic answer improvement is claimed.

Next general repairs must use these actual failures as diagnostic evidence while
keeping Gold outside runtime selection. Evaluate bounded global recall alongside
advisory routes, complete conditional/list units, literal metadata/table units,
unique-anchor accounting and versioned Interpreter format handling. Keep old
outputs immutable, defaults off and every changed candidate separately frozen.
No publication, push, release/tag, production migration or default activation has
been authorized by these engineering results.
