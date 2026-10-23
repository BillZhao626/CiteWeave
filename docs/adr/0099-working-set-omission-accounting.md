# ADR 0099: Account for evidence excluded by the whole-read fallback

Status: engineering correction; answer quality benefit not established.

In the actual quality42 persistent-congestion Agent, 98 unique rows appeared in
tool receipts. The final whole-read fallback exposed 36 rows but reported zero
omissions. HTTP CONNECT and MQTT had the same defect. The loop stopped before
recording the rows excluded by that policy. These empty lists did not establish
that the final model had seen all tool evidence.

Keep the exact existing evidence selection. Record every nonselected observed
label once with its actual receipt identities and the distinct reason
`whole_read_only_fallback`. Selected and omitted labels form an exact partition
of observed rows. Quotes, sources, ordering, tools and selection budgets remain
unchanged. This does not certify completeness or semantic support.

A literal list of the newly accounted labels would push an actual CONNECT
request past the existing reserved headroom. Encode only this omission metadata
as canonical numeric ranges of application-assigned labels, with a count and an
explicit `sorted-label-ranges-v1` revision. The local receipt keeps every row's
full call mapping. Expansion verifies the exact ranges and count against that
receipt without enumerating untrusted ranges. Other omission encodings remain
unchanged. No evidence text or generation representation is transformed.

Rejected alternatives: keep reporting an empty list; increase the input limit;
discard a valid read group to make room for bookkeeping; or change evidence
selection as part of an accounting correction. Actual four-Agent trace replay
must preserve each selected identity, quote and order and fit the original
32000-byte bound with its existing allowance and headroom. This is local replay,
not a new Agent run, final-answer gain or promotion of the earlier superset
candidate. No extra Provider call, public API, database schema or migration.

Historical Runs remain unchanged. Future Runs retain original raw tool receipts
and record the corrected projection. Reverting this source commit rolls back
the correction; no persistent business-state conversion is required.
