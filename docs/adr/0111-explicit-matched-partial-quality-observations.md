# ADR 0111: Explicit matched partial observations in the existing quality workspace

Status: Accepted for descriptive development review; no promotion authority.

## Problem and decision

The actual post-repair six-instance browser review showed both complete batch
summaries but hid every delta because the scope was partial. That guard correctly
prevented promotion; it also hid the observed GOAWAY gain and persistent-congestion
loss. Treating these six instances as the full RFC33 would falsify the denominator.

Add optional explicit baseline/candidate task-ID pairs to the existing comparison
contract. They must cover every instance in both partial batches exactly once,
match case identities, and retain identical nonmissing model, dataset, Gold and
score identities before calculating local deltas. Repeated case IDs remain separate
instances; no implicit first-match, positional or filename inference is used.
The view resolves gain/loss links by exact paired task IDs.

These observations always retain `comparable=false`, `causal_comparable=false`,
and `NOT_ELIGIBLE`. They cannot replace full-cohort gates or activate a paid phase.
Configuration differences, protection losses, missing assessments, Human/Test and
Claim Support limits remain visible. The supplied mapping is part of the frozen
projection, not Human certification or proof of a controlled causal experiment.

## Alternatives and migration

Rejected: disguising partial tasks as a full cohort, silently matching repeated
case IDs, hiding all local observations, or making partial PASS gains sufficient
for promotion. Existing comparisons without explicit pairs keep their exact
behavior. Raw runs, historical scores and old projections are not rewritten.

This is an additive Pydantic/OpenAPI field with an empty default and generated
frontend types. No database or Alembic migration, ranking, evidence-offset,
Provider, budget, Gold or task-semantic change. New append-only projections may
opt in; rollback leaves old artifacts intact.

## Validation

Controls cover repeated-question gain/loss instances, missing/duplicated/unknown
pairs, different questions or full scopes, changed assessment identities and
forged promotion. A React control opens the exact gained D2 and lost Q1 records.
Actual authenticated browser review verifies the saved six-instance comparison
and real answer/Evidence/Trace path; synthetic controls do not establish quality.
