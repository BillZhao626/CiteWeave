# ADR 0163: corroborate a received length terminal without claiming HTTP EOF

2026-12-13. Accepted for the independent R1 campaign. No new accounting system,
grant, limit, fee rule, publication permission or retry authority.

ASY01's real stream contains one complete `length` terminal, full max-token
usage and SSE `[DONE]`. The consumer rejected zero final text at 4096 reasoning
tokens and stopped reading before the gzip trailer. The original business Run
and original UNKNOWN journal row stay unchanged. Arbitrary truncated gzip
still fails the existing proof.

Require additional retained consumer receipts for this narrow case: exactly
one HTTP 200 attempt with `llm_output_length`, non-retryable classification and
no final content; events must have the same provider identity, no answer text
and the exact same prompt/completion/total usage as the raw terminal. Bind both
receipt hashes into an append-only `PROVEN_TERMINAL_REJECTED` proof. Report
`gzip_member_complete=false` and HTTP EOF=false explicitly. Revalidate these
hashes and all raw terminal conditions before any later reservation.

The original full financial hold remains. The rejected request identity can
never be resent. Only a genuinely different request can continue within the
same unchanged grant. Missing DONE, nonterminal/stop, mismatched usage or IDs,
connection uncertainty and later receipt mutation all remain blocked.

Alternatives: silently clear UNKNOWN (rejected); infer missing bytes or claim
complete gzip (rejected); issue another grant (rejected); permanently stop even
though both application and consumer recorded terminal rejection (unnecessary
for this witnessed case). No migration; historical full-gzip proofs retain
their original shape and revision. This repairs receipt classification, not
answer quality or the missing ASY01 evidence. Synthetic boundary tests and the
actual append-only proof are separate from retrieval-quality measurements.
