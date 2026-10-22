# ADR 0094: bounded observed parenthetical citation expressions

Status: proposed opt-in Development recovery; no answer-quality promotion.

In q36-nav-base, the cache-auth-stale Interpreter produced three valid routes
and both Provider calls completed. Its actual answer used parenthetical ranges
and lists such as `（E8–E10、E16–E17）`. All interval endpoints and intermediate
labels were in the actual 50-row EvidencePack. The v2 presentation adapter
recognized parenthetical plain-label lists and square-bracket ranges separately,
but left these combined parenthetical expressions untouched. Its actual audit
recorded zero transformations. The unchanged strict citation selector then
rejected the answer because it contained no `[E...]` citation. This was a local
presentation failure, not a Provider UNKNOWN, absent source or claim-support
proof failure. The original Run remains UNKNOWN and its records are unchanged.

Add an explicit `observed-expressions-v3` presentation profile. Defaults and
all v1/v2 behavior remain unchanged. V3 recognizes only a complete matching
English or Chinese parenthesis pair containing label/range terms separated by
the existing comma characters. Each range is inclusive, positive and bounded
by the actual whitelist size before expansion. Every endpoint and every
intermediate label must exist. Leading-zero/zero IDs, reversed ranges and
conflicting identities are rejected. Repeated interval members map once to
their existing identity, in first-use order; output size per expression remains
bounded by the actual whitelist.

The adapter records original offsets, original expression, exact replacement
and all existing Evidence/DocumentVersion identities. It does not change the
raw Provider string, question, evidence text, source version, span offsets,
scope authorization or runtime fences. The existing strict citation validator
still validates the normalized answer and final selected citations. The RAG
adapter still requires a representation audit before dispatch. No new Judge,
rewrite call, prompt or external service is introduced.

Global bare `E18–E20` prose remains unlinked. Ordinary technical parentheses and
unsupported expressions are not converted into citations. Their own claims
remain missing citations when applicable; linked statements elsewhere cannot
repair their support. Citation identity validity never establishes semantic
entailment. Wrong role, condition, normative strength or unsupported content
still needs ordinary answer-quality review and cannot be made correct by V3.

Alternatives rejected: global bare-E replacement could misclassify technical
symbols; expanding IDs absent from the Pack would fabricate evidence; silently
changing the old v2 profile would compromise historical reproducibility; asking
the model to repeat the paid request is unnecessary for this deterministic
representation issue.

No database/API schema migration, Gold change, source redistribution or budget
change is needed. Disable the new profile to restore previous behavior. One
offline exact-output replay and local parser tests demonstrate syntax and
identity handling only; a fresh independent product execution must still show
a usable final answer before any quality recovery is claimed.

Registration required after the currently running frozen experiment ends:

- `src/citeweave/citation_normalization.py`: optional expression grammar.
- `src/citeweave/conversation_runtime.py`: opt-in V3, old audit requirement and
  strict validator retained; new `observed-citation-presentation-v3` receipt.
- `src/citeweave/settings.py`: add V3 Literal, leave strict default unchanged.
- `scripts/release_quality_run.py`: add explicit V3 CLI choice, old default.
- Tests: parser positives/negative boundaries, real runtime generator audit,
  old-profile exact text/proofs and actual completed-output offline identity.

Native Agent normalization is unchanged; no exhausted Agent pilot authority
is inferred from this RAG-only presentation recovery.
