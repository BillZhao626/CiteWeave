# ADR 0114: Separately authorized final-answer review

Status: Experimental implementation; real qualification failed, rejected for promotion.

## Problem and decision

Matched real Development runs still passed only two of six complete tasks. One
Agent answer denied a condition explicitly present in its current question even
though the necessary source was visible. A normal MSS answer omitted the formula,
but its saved context did not contain the complete formula: that failure requires
source acquisition, not a reviewer filling in outside knowledge. Provider
completion and valid quote identities did not establish answer
correctness. Other failures still require acquiring missing source material;
review cannot repair missing evidence by inventing it.

Add an optional, separately authorized final-answer review after the unchanged
generation request. Supply the complete current question, the exact visible
generation context, and its actual draft. Do not supply Gold, assessment answers,
new retrieval, extra tools or hidden context. Use one fixed review workflow with
KEEP, REVISE and BLOCK. KEEP preserves the draft bytes and may disclose honest
partial coverage; it is not an evaluation PASS. REVISE must bind each finding to
exact current-question, draft and visible-source excerpts. Revalidate final
citations and require bound evidence for newly introduced labels. These checks
prove identities, not the semantics of a model's correction.

## Authority and durable behavior

Normal Conversation execution requires an explicit generation_review PhasePlan
and dedicated campaign reservation capability. Default execution still has only
interpretation and generation. Agent review requires a request/workspace-bound,
expiring server authorization and a separate reserve_agent_review capability.
The original Agent loop remains at most four decisions and six tools; the extra
review is a distinct, single-send phase with no tools, at most 32,000 input and
4,096 output tokens. It cannot be a fifth native decision or reset the pilot.
Existing grants do not authorize this additional paid work.

Alembic0018 adds the recognized phases, a review guard and unique Agent review
identities. It retains the previous Dev campaign aggregate/slot guards, immutable
phase identity, dispatch fencing and accounting. A completed generation must
precede normal review. Agent review requires completed native predecessors and
its separately stored authorization. No historical rows, grants or scores are
rewritten. Durable review receipts require fix-forward migration; downgrade
refuses rather than deleting outcomes.

Preserve native draft/request and additional request/response/validation receipts
separately. Unknown transport outcomes remain uncertain and cannot be resent.
BLOCK, malformed findings, unbound quotes, missing authority, expired authority
and failed review prevent an unverified draft from becoming a final answer.
Source authorization is checked again before external dispatch, so local-only
sources remain blocked. Review receipts are private and retain no credentials.

## Alternatives and validation limits

Changing the original answer prompt, increasing native Agent loops or injecting
authored corrections would blur the existing comparisons and authority. A formal
Evaluation Judge is a different role: this reviewer participates in producing
the answer and cannot certify its own output. Human and independent Test remain
separate, with their existing missing/not-run states.

Local controls cover exact KEEP bytes, invalid and unsupported label bindings,
extra-phase authority, expiry, scope, original loop bounds, blocked/unknown
publication, durable PostgreSQL predecessor guards, old two-call denial and
native/review trace identities. Real PostgreSQL tests use authored models and
mock HTTP, so they establish workflow correctness only. A frozen real E2E batch
and unchanged Rubric must establish complete-task gain and protected-case
retention before promotion. No answer-quality gain is claimed by this ADR.

## Actual qualification outcome

The separately approved four-task batch on553d01a used all14generation calls,
including5explicitAgent calls and4runtime reviews. All provider calls completed;
there was no new Provider UNKNOWN, retry, Judge or Pro. A product UNKNOWN still
occurred and is kept separate from provider transport completion.

Nonblind AI Development assessment against the frozen Rubric found1/4complete
tasks versus2/4on the same old questions; necessary coverage5/12versus10/12.
Only two published finals remained. GOAWAY's native draft had the correct retry
boundary, but the reviewer introduced an extra requirement to establish
nonapplication even though the GOAWAY boundary already guaranteed no processing.
The Agent reviewer still misread an explicit loss premise and emitted an extra
type field, so its revision was rejected. MSS's new retrieval did expose the
formula; a malformed reviewer JSON response prevented publication. That retrieved
formula and unaccepted draft do not establish task recovery. Authentication's
necessary aspects remained correct, with a separately recorded misleading optional
link to general TLS-alert mapping.

This falsifies the proposed quality benefit for this candidate. The opt-in path
remains disabled by default and must not replace the retained Champion. Accepting
extra schema fields, repairing malformed JSON or relabeling partial results would
not repair the observed semantic regression. The existing Evaluation Workspace
now holds all four exact old/new pairs and missing outcomes; formal Human and
independent Test remain pending/not-run. Authenticated HTTP/details passed;
the new UI interaction check was unavailable because Work disabled local browser
control. No historical screenshot is presented as new browser verification.
