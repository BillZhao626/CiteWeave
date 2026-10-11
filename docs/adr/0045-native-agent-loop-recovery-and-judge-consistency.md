# ADR 0045 — Native loop wire identity and necessary-predicate diagnostics

Status: implemented; real native observation-to-final verified (2026-10-11).

A0 already accepts the native provider's optional integer positional `index`.
Retain that strict rule and reject undeclared fields, non-string arguments,
duplicate IDs across decisions and ambiguous duplicate JSON members. Validate the
whole call envelope batch before executing any tools. Invalid declared tool
arguments remain structured observations; denied scopes and tool errors terminate
safely under the existing state machine. No schema relaxation or new registry.

The native transport now retains the exact UTF-8 Provider response bytes separately
from its parsed response and the existing canonical ledger hash. Trace records
both byte identities and a normalized call DTO excluding response-only `index`.
The next request verifier checks observation content and `tool_call_id` ordering,
raw response hashes, normalized proposals and completed-phase usage. This makes
the real proposal → execution → observation → next decision chain reviewable.
It cannot prove private model cognition or semantic support merely from a wire.

The delivery verifier additionally binds the continuation assistant's normalized
calls and unchanged initial system/user messages. A provider-free worker-loss
control exposed a recovery gap: PostgreSQL could mark a dispatched phase UNKNOWN
while the additional campaign ceiling stayed DISPATCHED. Explicit termination now
synchronizes that conservative UNKNOWN without external I/O. A crash after the
PostgreSQL commit is recoverable by the same operation on the terminal UNKNOWN
row; it never rewrites terminal business facts or releases the reserved risk.
No automatic retry or second Agent state ledger is introduced.

Alternatives: dropping strict validation accepts identity ambiguity; canonical
reserialization alone loses original formatting; changing historic ledger hashes
would invalidate old evidence. The chosen additive Trace fields preserve existing
Provider hash semantics and old receipts. Existing API Trace dictionaries carry
them without API/schema migration; migration impact is none. Migration0015 is only
applied to newly owned isolated tests as before; business databases remain stopped.

Necessary-aspect diagnostics accept explicitly declared predicate controls and an
explicit required-attribution claim mapping. A completeness PASS with a missing
necessary organization or linked attribution FAIL is an inconsistency. An unrelated
attribution failure does not invalidate another aspect. Uncertain predicates cannot
establish a necessary PASS. Diagnostics bind but never modify original Judge
metrics; Human/calibration status remains PENDING. Automatically rescoring historic
Judge labels was rejected because it would replace measured output with a derivative.

SHOULD continues to use the existing opt-in v4 typed-fact catalogue. Reconstruct
exact actual predecessor projections; reject forged topics; allow legal inherited
constraint or safe clarification. A separately explicit current RFC2119 instruction
may proceed within current scope without fabricating historical topic. No default,
evidence offset, ranking, Acceptance or contextual task invariant changes.

The independent Owner grant is eight new tasks/thirty Provider requests/three CNY.
Use the existing owned snapshot and finite lifecycle, preserve historical results,
and ship the existing synchronized HTML/Markdown/JSON/manifest/ZIP review formats.
Real acceptance and A1 readiness must be reported from actual receipts separately
from engineering checks and missing Human assessments.
