# ADR0037 — Shared Evaluation Core v1 and authenticated file projection

Status: IMPLEMENTED / FREEZE CANDIDATE, Human architecture review pending, 2026-10-10.

## Context

E0–E2 already have immutable task/source/Gold/manifest contracts, file receipts, a real product Runtime adapter, exact evidence resolution, stage diagnostics and Judge preparation. E2 found a real RRF cutoff and an interpretation provenance rejection. One Accepted and one UNKNOWN with no Human labels cannot establish a broad semantic baseline. The missing engineering is versioned regrading/comparison, runnable Human/Judge lifecycle, Agent grader validation and a usable platform entry.

## Decision

Extend the existing Foundation with thin EvaluationInput/ScoreRevision/Evaluator wrappers, MetricDefinition and reusable read projections. Keep the existing Rubric, Gold approval, SemanticAssessment, ranking, AND/OR coverage, Runner and ArtifactStore. Regrade archived E2 without calling a model. Separate truth, actual-context support, cited-span support, completion and missing labels.

Use a pure memory Agent tool environment with bounded calls, explicit scope/dependencies/idempotency and reproducible terminal states to verify the Agent contract. Do not add an Agent Runtime/framework or permit side effects. Externally produced trajectories will need their own verifiable environment adapter, using this same shared core.

Human/Judge imports bind exact task/Gold/rubric/output/evidence/segmentation; independent Gold approval is replayed. Judge transport remains outside E3: the concrete neutral parser consumes structured output with existing accounting identity, preserving invalid/refused states. A blind request export excludes target labels and separates reference sources from actual generation evidence. Calibration computes descriptive paired statistics and missing counts, never auto-certifies authenticity or sufficiency.

Publish only strict workspace.json through existing FastAPI auth/scope and the current React app. The fixed file contains safe identifiers, scores, stage/evidence metadata, pending review and calibration states. It has no provider bodies, secret configuration, original source text or arbitrary download path. Review refresh creates new scores/projections with parent identities; no mutating HTTP endpoint or second ledger.

## Alternatives and consequences

Rebuilding an evaluation framework would duplicate identity/recovery semantics and lose frozen compatibility. Database evaluation tables, distributed scheduling and a BI frontend add migration/operational cost without a current shared-write requirement. Provider-managed Evals interfaces would bind lifecycle to a vendor. A fully generic agent schema would speculate beyond real tasks. Static reports alone would not satisfy actual operations. These were rejected for this slice.

Migration impact: no durable business schema change, Alembic migration, ranking/Prompt/Acceptance/accounting change or infrastructure. Additive API response schema regenerates TypeScript types. Existing v1 receipts and scores remain immutable. E3-specific certificate profile does not relax E0/E2 execution authorization. New scoring standards require new artifact identities and same-version regrading for comparison. File format/API breaking changes will require a new major contract and explicit migration, not in-place reinterpretation.

Validation: evaluator negative controls, synthetic Human/Judge CLI import/adjudication/calibration, immutable E2 offline regrading and actual history rejection, compatible/incompatible comparisons, real HTTP/auth/PG/Chromium workspace operations, full offline/frontend gates, isolated existing PG integration tests and original resource metadata/hash comparison. Exact receipts/results and limits are in [validation](../EVALUATION_CORE_V1_VALIDATION.md). Human Gold/Judge scientific validity and independent confirmation remain pending.
