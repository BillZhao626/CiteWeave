# ADR 0107: Read-only product Run integration in Evaluation Workspace

Status: Local development integration. No answer-quality or release promotion.

## Problem and decision

Evaluation Core already has immutable inputs, ScoreRevision, regrading, Human/Judge
custody and an authenticated React workspace. Later real quality campaigns kept
their actual answers, contexts and assessments in separate local receipts. A task
PASS count alone hid necessary-aspect and legal-terminal regressions.

Add an optional quality projection to the existing WorkspaceSnapshot and route.
Import explicitly selected archived product Runs without dispatching a model or
altering their original records. Each complete cohort retains every planned task.
Repeated local experiments use separate instance IDs and cannot replace a complete
cohort. Original manifests, registered questions, Gold/aspect membership, actual
output, source heads, quoted spans and input byte hashes are checked before import.

Use existing Core EvaluationInput/regrade/ScoreRevision. A separate rule metric
measures legal task termination, including Agent COMPLETED; it does not rename it
runtime_accepted. Formal task, aspect and semantic-support scores remain HUMAN
MISSING. Historical nonblind AI assessments and the actual Owner single-task
decision are displayed separately. The latter binds the exact Run and answer
hash and cannot certify a cohort, claim census or independent Test.

Comparisons require the same dataset, frozen Gold, original scoring protocol,
registered model identity and task membership. They are descriptive development
comparisons, never fixed-input causal proof. The model alias is a recorded alias,
not immutable provider weights. Aspect and legal-terminal regressions reject a
candidate even when complete-task PASS increases. Differing claim segmentations
remain non-comparable; missing serious-error assessments do not become zero.

## Read and publication boundary

Keep the small summary in workspace.json. Fetch actual task materials through the
same principal and workspace scope, an exact task allowlist and a byte-hash-bound
detail file below the selected projection root. Reject links, junctions, oversized
files, malformed identities and changed bytes. There is no raw directory serving
or evaluation write API. Actual inputs, per-turn results, final Generation Context
and selected tool/Trace payloads are preserved, rather than filled from Gold or
intermediate evidence absent from final input. Provider response bodies and
configuration credentials are excluded. The absent final answer of a blocked
multi-turn task stays absent, even if an earlier turn answered something.

Archive/projection/browser receipts stay Git-ignored and local. The live React app
is the existing product surface; this change creates no standalone HTML review,
publication bundle, ZIP, extra Dashboard or second scoring engine. Public source
contains only the adapter and original synthetic safety controls.

## Alternatives, migration and validation

Rejected alternatives: a second Dashboard/Core; regrading historical AI as Human;
loading every raw archive through HTTP; combining partial experiments into RFC33;
accepting a higher PASS count despite stability/aspect regressions; and claiming
causality merely because configuration hashes agree.

No PostgreSQL/Alembic, durable business-schema or frozen evidence-offset change.
Old snapshots omit the optional field and retain their existing UI. Roll back by
selecting the preceding frozen projection. Source imports exclusively create new
projection/score files and verify original byte hashes again before publication.

Validation covers authentication, scope, allowlists, byte identities, source spans,
missing denominators, partial/incompatible comparisons, absent final outputs,
formal-score custody, and a real HTTP/React browser path. Actual RFC33 answers are
development data, not an independent Test. Integration success establishes no new
LLM answer benefit; real candidate qualification still requires separate paid
authority, actual protection checks, Human and independent Test boundaries.
