# ADR 0097: unique current fact location in a declared state write

Status: opt-in Development repair, real return protection still required.

The quality40 return protection stopped before its first answer. The Provider
completed, but a declared `put.fact_index` referenced a current document literal
with `occurrence: 1` although that exact literal appeared only once in the actual
question. The original guard correctly rejected the nonexistent location.
This is a current-question representation error, not a historical source fact,
network failure, or Provider UNKNOWN.

When the existing-state-actions feature is enabled, permit a narrow, separately
audited conversion before declared state writes. Inspect only current facts
referenced by a valid original `put.fact_index`. Only the observed ordinal 1 can
become 0, only when its requested second occurrence does not exist and the first
does. Use the existing `quote_span` semantics, including overlapping matches.
The exact literal, fact kind, original array positions, writes and all other
fields stay unchanged. Larger, negative, boolean or string ordinals do not gain
a location. Missing literals and multiple occurrences remain unrecoverable.
Historical/state facts and task, reference, ambiguity, correction and state-action
mentions are outside the conversion. Duplicate JSON keys are rejected.

Return the effective reply and typed audit entries with original/effective
ordinal, exact JSON field path, literal, kind and actual TextSpan. The adapter
must retain original raw output and durably save a separate mandatory receipt
before using any effective reply; an audit-write failure must stop publication.
The original Provider response and declared wire shapes remain available, rather
than pretending the Provider supplied the corrected location. All original
source, scope, history, state and acceptance checks still run afterwards.

Rejected alternatives: globally relaxing quote lookup, guessing occurrences for
ambiguous repeated text, normalizing arbitrary large ordinals, altering current
wording to fit output, or retrying an already completed paid call. Disable the
existing-state-actions feature to restore strict original behavior. No database
or public API migration, Gold change or authorization change is required. Local
tests prove only exact current positioning; actual full return-sequence answers
and protection remain required for candidate promotion.
