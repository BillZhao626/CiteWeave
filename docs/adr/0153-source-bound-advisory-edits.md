# ADR 0153 Source-bound advisory edits

## Status

Evaluation utility. The R1 development experiment rejected adoption after
the reviewer missed known errors and proposed a role reversal on a correct
answer. The original product path keeps its established publication policy.

## Decision

Give the reviewer exact paragraphs of an actual draft and a table of citations
from the actual generation context. Separate cited and other visible rows.
Have it propose small replacements by paragraph, excerpt and source labels.
Reconstruct the candidate locally and reuse the existing edit and exact-source
audits. A proposal that supplements missing content must preserve the original
excerpt and append the proposed addition. Keep the raw proposal hash, original
answer, source version identities and exact edit intervals.

An accepted edit receipt verifies membership and unchanged draft bytes outside
the proposed regions. Semantic correctness needs independent assessment. The
evaluation utility has no authority to publish an edit.

## Alternatives and migration

A whole-answer rewrite can affect valid text beyond the proposed change. A
fixed narrow paragraph can isolate a known issue for development comparison,
but it requires a defensible way to choose that paragraph in a live run. This
utility exercises both without changing persisted product formats, schema or
historical scores.
