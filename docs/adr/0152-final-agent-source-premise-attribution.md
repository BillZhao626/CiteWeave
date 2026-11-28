# ADR 0152 Final Agent attribution of source premises

## Status

Experimental through `SourceAttributionReceiptTools`.

## Decision

With tools closed and complete bound reads retained from multiple versions,
replace acquisition instructions with final source attribution instructions.
Ask the model to state and cite each cross-source premise and to cite factual
explanations inside gap notes. Preserve the existing final output schema,
answers, citation integrity checks and available evidence.

Record the exact cited read labels for each retained need in the final trace.
Reconstruct this receipt from independently replayed tool reads and actual
accepted citation labels. A missing label indicates a source that did not
receive a citation. Semantic support still requires a separate evaluation.
An unrelated scope version or an incomplete read does not trigger activation.

## Alternatives and migration

Requiring a citation from every version could cause misleading attribution
or suppress a legitimate partial answer. Adding a second model decision
would change latency, expense and the number of calls. This candidate keeps
the current phase and budget. Existing traces and API schemas remain readable
without a migration.
