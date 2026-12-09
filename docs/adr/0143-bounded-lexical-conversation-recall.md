# ADR 0143 — Bounded lexical recall for conversational intent

Status: development candidate behind an explicit RuntimePolicy selection.

The normal product assembles HistoryQuery before Interpreter has interpreted the
current question. A fresh query has scope and expected head, with no task, topic
or entity tags. The current PostgreSQL adapter offers the last two accepted
turns, the head, and required state provenance. Older unrelated groups can reach
the Interpreter through explicit references or already-resolved signals.

In development case D01, the real baseline read offered two newer questions.
The XPASS answer applied pytest's default behavior and omitted the user's
strict=True setting. A same-case explicit-history intervention offered the older
accepted turn. The Interpreter used it and a new grounded final applied the
strict rule. D02 and D03 were answerable from current documents despite the
history omission. Recall and end-answer quality therefore need separate scores.

## Decision

Permit an opt-in second PostgreSQL lookup in model-backed Normal Conversation
runs with an accepted head. Source the current question from the admitted Turn
inside the existing head, owner, fence, deadline, workspace and version checks.
Rank previously unoffered accepted provenance groups by at least two distinct
English full-text lexemes shared by the current and a prior original user
question. Use overlap, then accepted fence order, then stable group identity.
The match scans the same finite admitted conversation and offers at most two
additional groups. Only active members can seed a match, and complete authorized
dependency or correction groups travel together. Preserve the original
candidates ahead of additions. An over-budget optional payload is discarded as
a whole under the existing row and byte caps. The existing statement timeout
and round-trip, group, candidate and selection limits continue to apply.

The Interpreter still declares which exact sources it uses. Current
documentary evidence remains the authority for technical claims. The product
supplies no historical answer, old citation geometry or tool trace to this
lookup. This change adds one optional database statement and no model call. It
adds no index, service, migration or public API type. Previously accepted rows
require no rewrite. Setting the server-owned policy field history_recall to
current-v1 restores the existing read.

## Alternatives

Recent-only is an inexpensive comparator with the known distance cutoff.
Full transcript has the highest input volume in a 20–30 turn conversation and
would add old answer facts unless constrained. A second pre-read query rewriter
or semantic encoder could recover paraphrases, with added inference and
authorization complexity. BM25 over the same approved user text is a useful
offline competitor. The lexical option targets repeated identifiers and topic
names. It cannot resolve a bare pronoun without a lexical anchor, and English
stemming has limited multilingual coverage. These cases and stale topics are
measured separately. Storage, correction, and latest head logic stay with the
same Acceptance transaction.

## Development evaluation

Keep the lexical choice explicit. On the original 16 confirmation items the
offered recall was 3/12 and 12/12, with seven unmatched delivery pairs.
Three Writer positions were blocked by concurrent identical requests in the
study guard. A separate serial six-case confirmation has four gold history
positions, 1/4 and 4/4 offered, and two Strict content wins among five pairs
with two accepted results. The incorrect restic filter case remained in both
arms.

The second option annotated lexical source IDs near the existing candidate
input. It did not alter candidate eligibility and was tested on six distinct
reserve cases. Strict remained 3/6, both arms covered seven necessary aspects,
and the added guidance increased median total input in the four complete
pairs. Keep that option only for reproducing the negative experiment.

The navigation-backed Inspector now records an optional applied draft on the
local receipt. It checks exact provider and durable history bindings and
reconstructs the accepted decision before displaying relevant sources.
There is no change to public payload types, business storage or model messages
from this observation change. Receipts without the required draft retain
their original verification behavior.
