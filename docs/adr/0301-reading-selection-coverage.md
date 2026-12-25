# ADR 0301 · Check scope while the reader is writing

Local candidate. No new durable state.

## Decision

A cold comparison spent most of its measured time decoding the authenticated structure and verifying Word list positions. Omitting validation would risk stale coverage and incorrect clause joins. Rebuilding the entire index is unnecessary. Instead check the documents the reader explicitly selects, after a short debounce. Return counts of eligible body blocks, headings, table blocks and parsing gaps. The preview has no question, answer, receipt key, history or model invocation. It never prevents submitting.

The API rechecks the workspace, ordered version set, published structure and resource limits. Keep the existing bounded per-process LRU. Coordinate simultaneous cold loads for exactly the same cache key. Never wait with another key held. Recheck the tuple stamp after a wait and release even on parse failure. One preview may run per server process. Extra previews may fail without delaying ordinary requests. The client cancels stale requests and keys the result to the exact ordered scope. The real reading still validates both source blobs and uses two independent authority checks, physical span resolution and one effective commit.

## Limits

This overlaps local work with typing. It does not remove CPU work and can waste some work if a selection is abandoned. A reader who submits immediately should not have to wait for a preview. A count of available blocks is neither a semantic score nor the number of claims used in the answer. The preview is optional and can be removed from the composer without reindexing or migrating historical records.
