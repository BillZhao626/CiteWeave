# ADR0059 — Semantic closure with immutable execution and explicit authority block

Date: 2026-10-17. Status: accepted for local development implementation.

Owner D1–D5/R1–R5 authorize finite semantic repair and scoring-policy changes.
They do not authorize paid calls, Human approval imports, independent Test or
publication. Existing product/campaign/Gold contracts remain authoritative.

Use a separate candidate dataset/Rubric and independent POST_HOC_RESCORING
receipts. Bind original/candidate Case and Gold, actual Run/status/answer hashes,
fixed source spans, Owner source transcription and evaluation version. New D3
sender stays outside the original33. Candidate first-frame aspect requires both
fixed source groups; R3 removes any requirement to invent a sole precedence.
Keep explicit Owner judgments separate from formal Human review contracts.

Add opt-in RAG/Agent prompts for checklist coverage, role/direction, user premises
versus normative rules/examples, and consistent opening/body/closing. Existing
visible-evidence, scope, quote and citation validators still run unchanged.
Derived quality diagnostics consume explicit review observations; they do not
infer prose meaning or repair runtime answers. Missing observations cannot PASS.
Task contradiction caps preserve correctly answered necessary-aspect credit.
Supplemental assertion correctness and reviewed misleading severity remain separate.

Strengthen existing Judge output constraints with an exact plan hash, exact
metric keys and bounded positional unit IDs. Reject duplicate JSON object keys
and nonfinite values before the existing strict assessment binder. Replaying old
actual outputs tests deterministic compatibility; it cannot prove that a new
template will be obeyed by a Provider or establish semantic calibration.

Alternatives rejected: rewriting old Gold/Run scores destroys provenance;
case-ID answers overfit exposed tasks; keyword contradiction enforcement cannot
reliably infer proposition scope/negation; an additional paid critic is not
authorized and would need independent calibration; retrieval-framework changes
or broad RRF search exceed the finite repair scope. Prompts plus explicit offline
diagnostics are bounded candidates with real effectiveness still unverified.

Migration impact: no durable schema, Alembic, business writes or indexing changes.
Production defaults and historical resources stay unchanged. Rollback selects
old prompts/tools; new candidate receipts stay preserved. No release claim is
made. Final fixed33 and new live Judge remain blocked pending fresh independent
authority; unused historical balances do not grant restart permission.
