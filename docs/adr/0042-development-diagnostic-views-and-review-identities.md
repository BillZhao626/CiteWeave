# ADR0042 — Additive Development diagnostics and exact review identities

2026-10-11. Owner authorizes the existing Workspace's necessary read projection.
Keep the frozen Core scoring, metric polarity, Human/Judge import validation and
certification gates unchanged. Add REAL_DEVELOPMENT as origin metadata, distinct
experiment/Execution/Score/Rubric refs, exclusive skipped counts and an Accepted
scoped-abstention subset proved only by durable evidence_insufficient results.

New read-only fields display numeric context observations, repair/regression refs,
AI provisional labels, actual uncalibrated Judge raw output/accounting and bound
blank Human forms. Judge output hash, plan and blank-form plan must match; filled
Human identities/labels are rejected. No AI/Judge label overwrites a formal Human
ScoreRevision. Controlled retrieval comparisons carry an explicit basis; different
semantic execution identities do not imply a measured quality winner.

An Accepted evidence-insufficient result can omit its Pack DTO although Generation
received evidence. Recover that context only from the exact saved generation wire,
matching the observed messages hash, ordered generation-context span IDs, source
version and immutable quote. Never infer actual context from citations alone.
Preserve sentence proposals; AI clause refinements bind exact output offsets and
advance review/score identities. Judge segmentation hashes retain the Core's
canonical claims/aspects convention; supplementary offset receipts are separate.

Alternatives: a second evaluation platform duplicates authority; silently filling
Human scores misrepresents evidence; treating empty absence groups as positive
coverage invents proof. Migration impact: additive file/API view fields and
generated TypeScript only, no business database/Alembic migration or product
acceptance, evidence-offset, ledger, ranking or certification semantic change.
