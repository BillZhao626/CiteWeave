# 0087 — Separate audit questions from typed Interpreter history

Status: opt-in implementation; real answer-quality benefit NOT_VERIFIED.
2026-10-21. No default activation, release promotion, durable schema migration,
new service, new Prompt or generation representation is introduced.

## Causal baseline and ownership

The actual mode22 v10 TCP reply copied a previous `original_question` substring
into a historical constraint. The source's accepted topic/task/entities/
constraints were empty. Its active StateItem represented ambiguity, not that
constraint. `interpret.validate_fact` correctly rejected the invented fact.
The raw question was present in the model input solely for audit; the existing
Prompt and dynamic fact Schema already explicitly denied it factual authority.
See V030_INTERPRETER_SOURCE_CONTRACT_AUDIT and the hash-bound actual audit25.

The application owns which records it presents as model-selectable contextual
authority. Keeping a non-authoritative audit duplicate beside typed facts asks
the model to police a distinction the application can make structurally. This
does not justify repairing a model's rejected draft or relaxing validation.

## Decision

Add explicit `interpretation_history_input=typed-signals-v1`, defaulting to the
unchanged `audit-and-signals-v1`. The initial controlled implementation accepts
only relevance-v10. It validates the complete original CandidateHistory and
its original size limits, then removes only `original_question` from each
provider-visible candidate source. No other field or message is changed.

The authoritative history, CandidateInput DTO and full local receipts keep the
original request. All source pairs, accepted typed signals, Scope, correction
relations, provenance groups, superseded flags and working StateItems remain.
The typed history fact catalogue is unchanged. A full old question that is an
actual accepted topic/task signal remains through that signal and catalogue.

The current complete question, system Prompt, output wire/Schema, interpretation
converter, chosen-source checks and domain validators remain identical. The
adapter does not infer independence, select a source, resolve ambiguity, fill a
correction, change an origin, delete an invalid fact or retry a failed call.
Without candidate history, both input profiles produce identical messages.

## Alternatives

* Keeping the audit field and adding more wording repeats already-failed Prompt
  work and leaves this application-owned authority ambiguity in place.
* The source-capability enum proposal is closed: it excludes two illegal source
  choices among14 old replies, but does not address the current TCP fact error.
* Dropping history groups or working state could hide genuine ambiguity,
  correction closure or return provenance, and is rejected.
* Hydrating new fact-reference wire types would change the existing output
  contract. It is not needed for this minimal boundary and is not implemented.
* Reclassifying a completed but unaccepted Run as success would violate the
  existing no-redispatch/Acceptance contract. Old states remain immutable.

## Validation and limits

Deterministic controls must preserve existing legal decisions for entity/constraint
inheritance, current and historical ambiguity, current-only correction/replace,
partial correction siblings, pending ambiguity and return. Original invented
facts must still fail. Full-history byte bounds, Scope and source validation run
before the projection and remain enforced. Legacy actual request bytes must be
checked separately from proposed new model inputs.

These checks prove data and permission retention, not that the model will choose
the correct interpretation. Removing audit text could still worsen relevance or
clarification choices. Only a preregistered, bounded real failure/positive-control
comparison may establish final-answer benefit. Keep the Champion and close this
single candidate if requested-task quality or protected behavior regresses.
No repeated input/Prompt variants, larger limits, new retrieval route or unstable
full33 rerun follows from this ADR.

There is no Alembic impact or API type change. Existing adapters keep their domain
boundary. Full audit questions remain local authority and can be reviewed beside
the actual sent context without claiming the model saw omitted text. Human and
Independent Test remain HUMAN_PENDING and NOT_RUN.

## Real comparison outcome (2026-10-21)

The preregistered pair26 is complete at frozen e8faee3: six planned logical
positions, 17 actual Runs and one undispatched suffix, 26 completed Provider
calls, no retries, Agent or Judge. Both arms deliver two of three logical tasks;
neither has a fully supported complete-task PASS. TCP gains one necessary
content aspect, but actual generation contexts differ and identical first-turn
requests produce different replies in all three pairs. Old provenance recovery
is not established. QUIC retains an unsupported refusal and its contradictory
final draft fails citation validation. Do not relax validation to accept it.

**REJECTED / CLOSED / default off / keep Champion.** The opt-in remains only for
reproducing this immutable experiment. No similar input or Prompt variants,
default activation, rescue retry or full33 follows. See
`docs/V030_HISTORY_INPUT_REAL_COMPARISON_REPORT.md` for distinct quality,
runtime, cost and ownership conclusions. Human and Test gates are unchanged.
