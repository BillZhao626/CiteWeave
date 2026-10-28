# ADR 0119: retain an immutable native candidate before optional review

Status: locally verified. No new semantic validator, automatic
fallback, recovery dispatch or candidate publication is introduced.

## Problem and bounded decision

ADR0118's saved real executions prove that an available native draft can be lost
as a deliverable when optional review fails. In G MSS the draft has the necessary
content, but a no-op REVISE prevents publication. Other drafts are wrong, so
publishing every retained draft would be unsafe. The Normal path retains private
sidecar files; Agent retains a draft inside its Trace. Neither gives both paths
a common PostgreSQL-owned candidate identity independent of review success.

Retain one native candidate receipt per Conversation or Agent Run, before review,
in the existing PostgreSQL database. Keep its native call's exact serialized
request, raw output, rendered native text, actual visible citations and scope.
Bind the candidate to the completed native Provider phase and current parent
owner/fence. This is diagnostic preservation, not a vote that its content is
correct, complete or eligible for publication.

This is the first implemented responsibility boundary from ADR0118. It does not
implement a general candidate-selection/semantic-validation state machine or
turn historical Development annotations into executable selection rules. The
stopped reviewer remains off by default; no prompt or additional model call is
added to either native request.

## Identity, storage and concurrency

Alembic0019 adds `cw7_native_candidates`. Separate foreign keys identify exactly
one Conversation or Agent owner. A deterministic per-Run UUID, unique Run keys and
a unique native phase prevent replacement or duplicate effective receipts. A
repeat with identical bytes returns the existing identity; changed bytes fail.

A PostgreSQL trigger rejects UPDATE and DELETE. An insert requires an active,
unexpired owner, the correct native generation phase in COMPLETED state, matching
request wire hash and matching raw output. Normal compares the native text hash;
Agent compares the assistant content of its durable response. Review phases and
other Runs cannot be substituted. Existing source scope, source span and current
owner/fence checks still apply. No provider phase, budget, grant, task slot, retry
allowance or acceptance is changed by saving or reading a candidate.

Keep raw and rendered output separately. Normal can reproduce only the already
configured deterministic citation representation transform; Agent rendering must
match its already stored native decision and final quote-validation event. This
prevents a caller from calling an unrelated replacement a native candidate. It
does not certify semantic equivalence or the correctness of that native text.

Agent acquisition-stop/deferred messages are control signals, not answer
candidates. A new native response clears the prior cached proposal, and
acquisition control events clear its candidate text. An authored two-call
regression exposed the initial cache retaining an old control signal beside a
later tool response, which obscured the real tool denial with a capture error.
The guard now retains the original denial and creates no candidate for that
sequence. The control messages remain in the full durable Trace.

An invalid native citation response can still be preserved as diagnostic text.
Its readback says INVALID_LABELS and supplies no clickable citation targets.
The original final-answer validator still rejects it. A retention/storage failure
also does not authorize a fallback, retry or response publication. The completed
native call remains completed, and durable reconciliation owns the Run outcome.

Lock Conversation/Agent ownership before source checks, using existing lock
directions. Reading a receipt reauthorizes the parent scope and resolves the
stored citation identities against current durable immutable sources. Deleted or
inaccessible sources prevent the read. An inactive immutable version is not
silently replaced with the active version. Retention is not external-model use
permission, and source revocation cannot be bypassed through the new endpoint.

## Read-only product contract

`GET /v1/native-candidates/{origin}/{run_id}` returns the authorized parent status
and either one diagnostic candidate or an explicit absence. It does not require
an execution/provider runtime to be enabled. It exposes the candidate text,
selected bound citations and input/output/candidate hashes, excluding the private
request wire and raw provider envelope. Pydantic/OpenAPI defines its generated
frontend types.

Every candidate readback is `DIAGNOSTIC_ONLY_NOT_FINAL` with semantic support
`NOT_ASSESSED`, including when the corresponding Run has a different accepted
final. It is never an `AcceptedResult`, SSE final event, Human label or Judge
score. There is no candidate POST, edit, publish, review or retry endpoint.

The existing Conversation Run summary and Agent panel have an explicit native
candidate disclosure. It performs only a GET when opened. It labels the text as
a possibly incorrect native draft, separates it from the final answer and allows
inspection of that candidate's saved exact citation quotes. Changing Run clears
the disclosure and citation selection; mismatched identities are rejected. A
failed authorization/read cannot keep showing cached candidate text as current.
Hashes and call identities are shown only on demand.

## Diagnostic control-flow defect found during verification

The existing operational read projection recognized only interpretation and
generation and selected only two Provider rows. A review after a separately
supplied interpretation could make Run readback fail; a three-call Run silently
omitted the review. It also classified an UNKNOWN Run with a completed native
phase as KNOWN_RESULT_NOT_ACCEPTED before examining its uncertain review.

Recognize the already authorized `generation_review` phase, read the durable
maximum of three unique purposes, and preserve uncertain phase state ahead of
known native completion when explaining UNKNOWN. The original ledger, retry
fencing and accepted result are unchanged. This is a correction to the read
projection for an existing phase, not a review-response parser relaxation.

## Migration and historical assets

0018 records upgrade without modifying old Run, phase, acceptance or source rows.
There is no historical backfill, no import API and no attempt to reopen a terminal
Run. Old Runs return no candidate record, while their saved raw artifacts and
Trace remain available through the established audit paths. Saved actual E/G
snapshots can verify exact native request/output/source identities and the fixed
phase readback without inserting candidates or changing their scores.

An empty0019 can downgrade to0018. A populated receipt table refuses downgrade;
fix forward or define a separately reviewed data-preserving migration. Deleting
a source denies candidate reads but does not silently erase durable historical
receipts. No current application database is migrated during local verification;
use only exact-owned disposable databases and preserve all earlier assets.

## Validation and limits

Test migration repeatability, populated old-row preservation, no backfill, empty
rollback and populated rollback refusal. Real owned PostgreSQL with authored
mock HTTP covers malformed/BLOCK review, uncertain review, invalid native labels,
immutable receipts, idempotent read recovery, scope revocation, unauthorized read,
absence of publication operations, unchanged original final selection and exact
native/review call counts for Normal and Agent. These are workflow controls, not
model-quality results.

Use saved real E/G SQL and exact draft/request/source receipts for zero-Provider
identity and diagnostic replay. Keep all missing answers, known wrong candidates
and old task scores. Browser acceptance must distinguish authored workflow
fixtures from real historical runs. Run the existing backend/frontend gates and
generated contract check. No new real answer, quality gain, formal support rate,
Human, independent Test or release eligibility follows from this ADR.
