# ADR 0068 — Fresh final cohorts and current-output Judge binding

Status: accepted for opt-in Development validation, 2026-10-18.

The release authority permits full validation in addition to bounded development
pilots. Reusing a pilot allowance or creating a second grant would misrepresent
that authority. Historical Judge outputs also cannot certify a new candidate.

Register each complete fresh 33-task cohort in the existing ReleaseQualityGrant
hash chain before execution. Its immutable manifest identifies 24 single-turn,
four multi-turn, four Agent and one source-version task. Only the four admitted
Agent tasks with that exact manifest can reserve through the final validation
lane. All reservations retain the same cumulative grant, expiry, unresolved-call
stop, logical ceiling, token/money ceilings and eight requests per task. Ordinary
Agent runs retain the pilot limit. Registration grants no additional allowance.
At most two cohorts share a candidate identity. That identity includes source
bytes, models, prompts/configuration, immutable sources and task inputs; cohort
name, owned database and remaining balance are execution provenance.

An explicit current-output Judge source must be a complete final cohort under the
private release root with matching dataset/rubric identities. Select actual
accepted outputs by fixed task class and case identity, prioritizing all Agent
and multi-turn tasks. Do not fill missing outputs from historical runs. Keep
governance and the confirmed D3 received/sent Gold mismatch outside this semantic
sample. Bind row, manifest, matrix and actual generator request hashes. Separate
actual final-model context from executed history and Gold reference pages.
The 30-call diagnostic evaluates the first partition of each selected plan;
partition incompleteness remains explicit. Structural validity is not semantic
certification or Human calibration.

Alternatives rejected: increasing/resetting the pilot limit; a second budget
journal; treating historical Judge results as current; replacing missing actual
outputs with ideal answers. None preserves the required identity and authority.

No business schema migration, API change or default activation. New journal
metadata is ignored by Provider-state aggregation and remains hash chained.
Synthetic tests cover exact cohort scope, reconnect, pilot exhaustion, eight-call
limits, UNKNOWN stops, wrong manifest/class, two-cohort bounds and current-output
selection. Existing Agent tests exercise the unchanged default path. Actual
full-cohort execution and formal Human/Test gates remain pending until receipts
exist; this ADR is not release approval.
