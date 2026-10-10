# ADR0033 — Evaluation foundation and immutable file receipts

Date: 2026-10-09. Status: implemented for Owner-authorized E0; Human architecture review pending. No business schema or execution semantics change.

## Problem

Existing evaluation formats have distinct source, split, Gold, metric and runtime identities. Exposed historical holdout cannot establish unseen confirmation. A successful API response or physically valid citation cannot establish task correctness; omitted/UNKNOWN executions must not shrink a campaign denominator. A manually maintained product-file list misses newly introduced Prompt/runtime dependencies.

## Decision

Add `evaluation/foundation` strict versioned Task/Dataset/Gold/Rubric/Experiment/Execution/Score contracts, source-derived leakage checks, metric registry, independent observations/semantic labels, nonexclusive attribution and exact preflight binding. Capture actual current source/Prompt/migration/lock/deploy/API/adapter bytes including additions/removals and current Git HEAD. Separate fixture/config input digests from product source identities and verify both.

Use authenticated existing Conversation routes through bounded local controlled adapters; never create a second runtime. Durable results, scope/version/physical validation, accounting, Acceptance, UNKNOWN and recovery remain governed by current PostgreSQL code. E0 requires mock transport/inference and no paid execution; Agent and sealed execution fail closed. Caller fixture attestations are inputs with stated trust bounds, not cryptographic execution authorization.

Store explicit versioned JSON and per-execution references in operator-selected ignored local directories. Exclusive creation prevents historical overwrite; pre-serialize before opening. Reports bind receipt/rubric/certificate membership and retain planned missing/uncertain/failed entries and paired arm gaps. Files are reproducible artifacts, not a parallel business ledger. Publication remains an explicit allowlist.

## Alternatives

1. Add PostgreSQL evaluation campaign tables now: stronger queries/atomic updates, but creates premature durable schema lifecycle and migrations without a current concurrent evaluation service. Reconsider only with actual query/access-control/lifecycle demand.
2. Adopt a complete external evaluation framework: useful existing metrics/datasets, but introduces tool/runtime abstractions that do not preserve current scope/version/ledger/Acceptance proof automatically. Borrow reviewed methods; add a narrow adapter only after an explicit measured benefit and dependency review.
3. Extend each historical schema in place: fewer files, but silently changes frozen identities and makes historical/current evidence indistinguishable. Retain immutable originals with read-only compatibility adapters instead.
4. Treat all failures as zero quality or exclude them: either confuses operational outcomes with assessed quality or optimistically shrinks the denominator. Retain status and applicability, separately report quality completeness.

## Impact and migration

No Alembic migration, API route, generated frontend type, product retrieval/ranking, Prompt, state/Acceptance, budget or retry change. Existing public offline/PG/frontend gates remain required. New opt-in PG tests create/drop only their UUID test database; existing application data is snapshotted and preserved. Existing metrics are delegated and regression-tested, not renamed as current certification.

New file artifacts have new revisions; upgrading their contract requires new output identities and explicit adapters, never rewriting old receipts. Disk failure can leave partial output requiring quarantine; no crash-atomic file-publication claim. Dataset ownership, source licensing, Gold authenticity, Judge calibration and sealed custody remain Human governance. E1/E2 and Agent work are separate later authorizations.
