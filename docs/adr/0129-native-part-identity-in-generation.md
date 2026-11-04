# ADR 0129 — Preserve native body/header identity in bounded generation evidence

Status: Accepted for local candidate verification; quality qualification pending.

## Cause and decision

Actual RAN1 Run eb692073 consumed the correct report title and registration but
answered using a contradictory page header. Its immutable citations distinguished
`word/document.xml` from `word/header1.xml`; the Normal prompt projection discarded
that distinction. This proves an expression gap, independently of whether the
model can use the distinction correctly.

The existing native source identity option now projects physical parts from bound
immutable span locators. A compact `source_parts` table associates source labels,
exact package parts, physical roles and inclusive E-label ranges. It does not
extract report facts, choose a meeting number, change text, or promote catalogue
approval into technical adoption. Registered source kinds remain a separate field.
Selection counts the entire table inside the original character/token envelope.
No rank, scope, source offset or budget increase is introduced.

The selector records `native_part_identity_v1`; the documentary validator derives
the same mapping from actual citations. Source dependency expansion and its base
reconstruction preserve this representation. Existing historical packs without
the receipt keep their previous reader and bytes. PDF-only prompts are unchanged.

## Alternatives and limits

Per-atom full locators would repeatedly consume the evidence budget. Parsing
meeting answers or versions from body text would require an additional semantic
authority and risks hard coding a case. Increasing context or adding reviewer
calls does not resolve the discarded physical identity. A general prompt rewrite
would obscure the causal comparison. None is included here.

The physical role is not a truth ranking: body, header and vendor proposals can
all contain errors. Quote identity does not establish claim support. Evaluation
must separately compare the saved actual input, the changed expression, and any
actually available alternative local model under the same task and rubric.

## Compatibility, migration and validation

No durable SQL schema changes or historical row updates; no Alembic revision is
needed. `prompt_json` and decisions already store the exact projection. New packs
are immutable with their new run identities; prior runs and scores are untouched.
Disable the existing native identity option to stop new projection, retaining
read access to existing receipts. Source authorization and Publisher checks remain.

Validation covers body/header separation, interleaved source labels, tampered or
missing mappings, the existing budget refusal, and PDF/legacy identity. Replay
of actual Polar/LDPC/RAN1 sources must check any evidence displaced by the table.
These deterministic checks are not autonomous Agent or semantic quality scores.
