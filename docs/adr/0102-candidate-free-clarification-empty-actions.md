# ADR 0102: Preserve candidate-free clarification when an empty action container is omitted

Status: Accepted for the existing opt-in state-action interface; no default promotion.

## Problem and evidence

In the actual quality50 TCP sequence, the second Interpreter reply omitted
`state_actions`. It explicitly declared shift/none, the exact full current task,
and empty sources, facts, references, writes and corrections. Its sole ambiguity
was candidate-free `pending_ambiguity`. The earlier empty-container conversion
required the ambiguity list to be empty, producing a schema UNKNOWN before the
unchanged core could preserve the genuine clarification.

An exact-input local control adding only `state_actions: []` returned CLARIFY,
preserving the ambiguity, scope and core-derived pending source. This is new
evidence for the second and final bounded empty-container repair round, not a
new correction/return compatibility mechanism.

## Decision

Allow that same narrow conversion with a typed candidate-free ambiguity list.
All other existing gates remain: shift, no dependency, exact current task and
explicitly empty fact/action controls. Preserve every ambiguity and mention.
Nonempty candidate lists, invalid typed ambiguities, missing controls and
contextual/return/correction replies remain rejected. Normal source, scope,
mention, state and ambiguity validation follows unchanged. No action, fact,
source choice or identity is inferred.

The original Provider output remains authoritative. Conversion requires an
fsynced representation receipt using
`validated-candidate-free-empty-actions-v1`. Existing empty/no-ambiguity receipts
retain their prior revision. Receipt failure still prevents delivery.

## Alternatives and consequences

Rejecting every omitted container preserves the observed avoidable hard failure.
Dropping ambiguity or selecting historical facts would alter intent and is
rejected. Globally defaulting the field for arbitrary contextual decisions is
also rejected. This change does not resolve model fact selection or guarantee
the third-turn answer; a fresh original TCP sequence and H3/return protections
must establish real answer quality separately.

No database, API, immutable evidence, Gold, budget, Prompt, ranking or capacity
migration. Rollback is this representation extension; stored raw replies and
prior receipts remain readable. No formal Human or independent Test result is
created by local or AI development checks.
