# ADR 0158 — Bound structural Pack assembly for multiple source versions

Status — Opt-in development candidate.

Two matched OpenTitan version-comparison positions completed Interpretation
and both retrieval branches. RRF and BGE finished on the captured 60-candidate
pool. The cumulative binding and Pack assembly deadline expired at 2 seconds
before Generation. Replaying the completed Interpretations reproduced the same
failure against the same immutable scope without dispatching another request.
Single-version controls completed with the existing budget.

`structural_multi_source_binding_ms` accepts 2000 or 5000. A structural fallback
read uses this ceiling when its authorized snapshot binds multiple versions.
The default and every single-version read retain 2000 ms. Existing outer
deadlines still apply. Each source binding, rank, selection rule, payload and
token limit is preserved. The Pack stage reports the applied budget and the
binding time consumed before it. Navigation retains its own existing budget.

This addresses a pre-generation availability failure. Wider physical or
semantic evidence coverage requires a separate experiment. Reducing rank depth
or dropping a source would risk losing version-specific evidence already present
in the pool. Raising the global deadline would also affect single-source reads.
There are no schema changes. Rollback uses the existing 2000 ms default.
