# ADR0040 — Development recovery: wire budgets and a bounded rerank candidate

2026-10-10. Owner authorizes a new local candidate, at most12 new RAG turns and
20CNY combined generation/exploratory Judge; no historical UNKNOWN retry/publication.
Development reference Gold and UNCALIBRATED Judge do not change Core certification.

Observed E2 and E4BC traces lose the second RFC2119 definition line at RRF→pool:
E2 Dense29/RRF41 and E4BC RRF42 are outside the fixed20; deduplication is by child identity, not by
semantic necessary group. BGE never sees that child. The E4BC two definition
children share a Parent, but its FALLBACK_PAGE confidence makes expansion seed-only;
sharing a Parent therefore does not recover the excluded sibling.
Falsifier: exact witness already in the20 supplied child texts, or a60 candidate
ablation still fails to admit it. Test pool60 using three sequential <=20 gateway
batches, identical scores/text membership and a shared10s stage bound. Only
explicit local candidate configuration enables60; default20 remains. Selection,
seed/Pack limits, source scope, offsets, prompts and Acceptance are unchanged.
Batch scores become visible only after all batches pass; partial transient loss
uses the existing explicit degraded path. Alternatives: Gold-ID injection is
invalid; semantic sibling merging changes structure; unbounded pools/deadlines
are unjustified.60 is a bounded diagnostic candidate, not a measured optimum.

Assembly previously compared the full internal GenerationContext DTO against
the65536-byte input ceiling. Citation boxes and audit lineage dominate that DTO,
although generation sends only validated intent plus the exact Pack. Measure that
same user projection at assembly; the existing runtime then checks the complete
UTF-8 request (including system prompt/JSON escaping) and pinned tokenizer before
ledger reservation/send. Keep durable geometry and all validations. Record numeric
internal/user/wire/token diagnostics. No trimming or increased ceiling. True
overflow remains a rejection; it must not become evidence insufficiency.

New Development scheduling isolates completed-result local failures and stops only
their dependency chains. Unresolved transport, scope/DB identity or accounting
hazards stop the affected paid campaign. Old E4 stop-on-any-failure is historical
and unchanged. A new explicit preflight-rejection control precedes independent
real tasks; it counts in the10 planned/12 ceiling. Source PDFs are reused; deleted
old owned DB/index identities cannot be reused, so reingest once in proven owned
resources and share the resulting snapshot for20/60 ablations and paid tasks.

Test reports redact URL credentials and explicit environment secrets before
console/JUnit and logging handlers. Verify through an intentionally failed child
pytest process; preserve the earlier encrypted original and rotated role.

Migration impact: no Alembic/business schema/ledger changes. Add bounded rank/pool
trace values and numeric file diagnostics; frozen old artifacts/definitions remain.
New adapter/source identities must be explicit. New actual scope bindings require
exact full physical block equality excluding UUID scope before range rebinding.
Formal Human Gold, label independence, calibration thresholds and certification
remain unchanged/PENDING. No real Agent or released-version modification.
