# 0101 — Complete parent admission at the unchanged atom-read bound

Status: Development candidate; no default promotion or answer-quality claim.

quality48's stream-order task completed Interpreter and recall, but did not
produce a Pack. A local replay of the actual node/version branch children
reproduces `evidence_read_limit` before BGE: whole parents of the admitted
three-route, 60-child pool exceed the existing 2,000-atom aggregate limit.
The initial replay incorrectly used empty final candidates from a failed
retrieval; its pool error is retained and explicitly not the original cause.

Only when complete parents exceed that limit, admit them in the existing
route/RRF round-robin order of first occurrence. A complete parent fits or is
marked `whole_parent_atom_read_bound` and unavailable. Never clip a parent,
present unread atoms as evidence, change source identity, increase the read
limit, or read extra batches to circumvent it. All raw-hit text identity
checks still run first. Under the limit, the original mapping and selection
remain unchanged. Original recall/RRF pools and explicit rejected parents
remain in traces. Missing sources remain subject to Pack coverage checks.

Raising the limit and truncating parent text were rejected. Reading all raw
parents again would revive a previously rejected expansion. This is bounded
read admission on a newly observed deterministic hard failure, not a new
ranking, Anchor, Prompt or candidate-pool search. Existing unit/token/Anchor
and binding deadlines are unchanged. A parent may be omitted and the final
answer may still be incomplete; only a real answer comparison can establish
benefit. No durable schema or migration changes.

Also require `--final-validation` explicitly before a full33 execution can
create resources or admit any task. Omitting the existing cohort lane in
quality48 incorrectly fell through to the exhausted pilot path; all four
Agent requests were rejected before reservation or HTTP dispatch. Historical
records remain unchanged. Genuine full33 cohort admission retains the same
four task identities and all grant/subquota checks; targeted pilot is not
reclassified or expanded.
