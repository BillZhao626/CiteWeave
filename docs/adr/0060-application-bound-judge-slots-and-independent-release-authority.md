# ADR0060 — Application-bound Judge slots and independent release authority

Date: 2026-10-17. Status: Accepted for opt-in development validation only.

The 60 actual historical Judge results remain 24 SCORED / 36 INVALID. Actual
invalid responses include undeclared metrics, missing units, units assigned to
the wrong metric, and Markdown fences. The model was reconstructing identities
already owned by Evaluation Core. Previous prompt/schema constraints have no new
live reliability evidence. No semantic quality or Human calibration is certified.

Core now creates opaque scoring keys committing to the exact ReviewPlan, metric
and unit. The model returns only keyed verdict/reason observations. A strict
binder requires the complete exact key set, rejects duplicates/nonfinite JSON,
constructs StructuredGrade and delegates to the unchanged semantic assessment
binder. Object order is irrelevant. A different plan has different keys. This
prevents identity inference or positional repair, but cannot prove a verdict
was semantically assigned correctly; that still needs Human paired calibration.
Historical raw responses are never converted to the new protocol. Native JSON
object mode is explicitly requested for this adapter to prevent Markdown fences;
the measured request hash includes that parameter. Existing transport defaults
are unchanged.

Alternatives: stronger identity-copy prompts leave deterministic responsibility
with the model; positional arrays cannot identify swapped labels; one call per
label would inflate cost without proving semantic correctness. Opaque keys keep
request identity strict and permit bounded batches without adding a framework.
Live reliability must be measured on at least 30 representative requests and
remain distinct from semantic accuracy. The existing protocol remains supported.

The new Owner request grants an independent ceiling of 200 CNY, 1200 generation
requests, 200 Judge requests and 500 logical tasks for seven days after first
paid dispatch. A separate grant type and one hash-chained journal persist across
candidates/reconnections. Historical grant validators are unchanged. Admissions
and reservations share a lock; duplicate task admissions are rejected. The
existing narrower eight-generation-request task ceiling is retained. Unresolved
transports block further dispatch. Price verification and exact source/request
identity are still required before sending. No Human or protected-Test authority
is implied, and release requires all applicable actual gates.

Migration impact: no business schema, Alembic migration, index rebuild or default
activation. New ignored receipts and an opt-in adapter only. Existing history and
API/OpenAPI remain unchanged. Rollback selects the previous adapter; new failed
receipts, admissions and charged reservations must remain preserved.
