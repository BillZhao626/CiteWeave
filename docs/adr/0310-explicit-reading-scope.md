# 0310 · Keep the checked documents and the active file distinct

## Evidence

When a reader selected two editions, “only look at the revised edition”
returned both. The next turn about an exception still returned two mutually
incompatible rules. Reading the intended version in isolation found the
right clause. The first loss was treating all selected files as active.

## Decision

Keep the exact request as the idempotency and concurrency input. Authorize
all checked, ready versions in order. Resolve explicit version names, scoped
file names or displayed letters only within those versions. Use a file name
solely for navigation. Do not infer publication order, priority, employment
of a particular policy, or any document fact from a name.

Store a separate choice on the same reading receipt. Use the effective subset
for projection, topic history, grid selection, quotations and calculations.
An explicit choice persists until the user changes it or changes the ordered
selection. An explicit return to all checked sources ends that choice.
Ambiguous choices request clarification with no document body or citations.
Keep the origin turn visible. Verify the entire original selection at the
transaction boundary. Rehydrate only the matching authorized original for
each displayed source. A stale head or failed insert changes neither the
choice nor the answer.

## Alternatives and compatibility

Changing the checkboxes permanently would lose the reader's working set.
A display-only filter leaves excluded evidence available for downstream
math and summaries. Treating a recent mention as consent to expand beyond
the selection would defeat the scope boundary.

The optional choice is part of the existing JSON receipt. Existing requests,
hashes, version ordering and document offsets are unchanged. Older records
without a choice keep the entire selection. Revert new decisions by disabling
choice creation, keeping validation and hydration of prior choices.
This is scoped reading state, separate from personal settings in chat.
