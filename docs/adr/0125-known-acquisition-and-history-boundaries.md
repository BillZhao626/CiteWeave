# Known no-progress and empty-history boundaries

The actual8B Agent0d144083 completed3 model calls, read a source node, then
repeated a cached successful search. The loop returned LIMIT without using its
available final decision. In the closure/source adapter only, that READ_ONLY
replay now stops acquisition and forces the next already-budgeted decision into
the existing final protocol. No source re-access or tool/decision budget is added.
Unique call IDs, DENIED/TIMEOUT/error handling, per-phase ACL/source policy,
Provider UNKNOWN, finite validation and Publisher stay strict. Legacy loops keep
their repeated-call limit. A cited Final is not semantic PASS.

The actual independent Polar run eada31c5 completed its Interpreter phase but
declared dependency=required with zero offered history/state and no relevant
source. It failed rewrite_required before retrieval. The local decoder already
forbids invented relevant_sources for this input; also exclude the impossible
required-history dependency. Keep none and unresolved, so clarification remains
legal. Do not rewrite saved responses, infer facts, change scope or relax the
runtime validator. Source cross-references belong in the unchanged user query.

The Agent product exposed only the current tab's saved ID. Add an explicit
existing-Run GET form. It never dispatches a model request, checks the returned
knowledge base, clears stale citation selection and preserves pending intent.
API/source authorization remains server-controlled.

No migration. Rollback uses the prior explicit composition; preserve old Runs.
Validate bounds/denials and actual native/Publisher/Core behavior, then score new
legal product Runs separately. Authored controls are not quality improvement.
