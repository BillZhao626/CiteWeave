# ADR0038 — E3-Final owned database admission and replayable grading

Status: IMPLEMENTED / independent freeze recommendation pending Owner review, 2026-10-10.

The original E3 candidate used UUID names as a database safety assertion and derived
test administration from the business DSN. Independent counterexamples also exposed
omitted comparison tasks, reused execution receipts, same-version metric drift,
nonblind review admission, and recovery of a different tool argument set.

Require an explicit `CW_TEST_POSTGRES_ADMIN_URL` selecting the local `postgres`
administrative database without connection query overrides. A context creates its own
UUID database and records its OID and random database comment in process memory.
Validate configuration and live identity before evaluation startup/migration. A SQL
event rejects later configuration overrides before statements. Drop only the recorded
OID/name/marker; uncertain creation or changed ownership preserves the resource and
raises. Do not infer ownership from a UUID name. The shared PG fixture and bounded
workspace launcher use this context; missing test administration fails closed.

The guard SELECT opens a transaction: end that read transaction before Alembic owns
its migration transaction. This changes admission only, with no business DDL or
schema definition change. Evaluation-root app startup requires ownership; normal
product startup retains its existing migration behavior and is not an E3 test entry.
Legacy campaign scripts are archival execution paths and not authorized E3 launchers.

Comparison must retain every dataset task, use closed execution states, nonnegative
observed cost/latency, and one receipt per planned execution. Report same-execution
regrading separately from independent executions. Frozen manifest import remains the
authority for repeat/mode/arm completeness; an arbitrary projection reference is not
cryptographic proof of its entire manifest. No winner or population inference follows
from these descriptive comparisons.

Regrading rejects different bytes under an existing metric/rubric/Gold id/version.
Gold approval produces a distinct reviewed version. Nonblind initial imports fail.
Formal semantic grades require replaying the actual ReviewPlan/ReviewImport, checking
task/execution/Gold/rubric/output/evidence/segmentation bindings and reproducing each
score. Hash references and a claimed reviewed flag alone are insufficient. Human
authenticity remains an Owner custody responsibility, not a software attestation.

Agent failure recovery requires the same tool, arguments and idempotency key; exact
declared argument constraints participate in task success. Publish new core rubric@2
and scorer metric@2 artifacts for this repaired candidate. Preserve rubric@1,
E2 executions, original scores, failed tests, costs and all prior certificates.

Alternatives: continuing name-only guards cannot prove cleanup ownership; migrating
the business database to facilitate testing is outside authority; rebuilding Core or
adding a database ledger would duplicate existing contracts. These were rejected.
The new admission context is process-local, deliberately single-owner and not a
distributed database lease. Shared/multiprocess service orchestration needs a separate
design. File contract major remains v1; append-only artifacts and explicit new scorer
identities provide migration. No new production schema, runtime, provider, infrastructure
or publication is authorized.

Validation and limitations: [independent audit](../EVALUATION_CORE_V1_INDEPENDENT_AUDIT.md),
[database review](../EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md),
[acceptance](../EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md).
