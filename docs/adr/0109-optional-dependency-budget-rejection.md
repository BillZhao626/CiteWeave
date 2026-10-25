# ADR 0109: Explicit refusal of an optional complete-reference expansion

Status: Local candidate. Default OFF. No new final-answer or release promotion.

## Observed failure

The actual quality55 GOAWAY and MSS Runs completed interpretation and constructed
their ordinary ranked Packs (49 and 35 spans). Both then failed during the optional
published-reference acquisition stage, before generation. Their receipts preserve
`ValueError` rather than the exception body. A separate owned-database replay of
the actual Q1 dump, selected locators, eligible units and complete original parent
atoms reproduced `dependency_atom_limit` for both cases.

MSS resolved a complete same-source header subtree with 157 atoms. GOAWAY resolved
three complete same-source sections with 66, 41 and 53 atoms. Both exceed the
existing 80-atom dependency envelope. These are valid bounded-read refusals, not a
reason to enlarge the envelope, truncate a section or make the already validated
base Pack fail with an internal executor error.

## Decision

Introduce `DependencyBudgetRejected` only at explicit resource admission checks.
It carries the stable reason, observed count, unchanged limit and, for a token
refusal, recorded counts bound to the exact immutable strings. The optional stage
declines its entire expansion when this typed exception occurs. It retains every
base span, label, quote, source version, anchor, order, metric and prompt byte;
there is no hand-picked subset of referenced sections. No ranking, query, Prompt,
Anchor or context limit changes. A serial length refusal is checked before asking
a tokenizer to count an already inadmissible string.

The Pack receives a distinct `published-source-dependencies-not-admitted-v1`
provenance receipt. It records NOT_ADMITTED, the actual resource refusal, the base
Pack hash and the original unit/atom identities needed to reproduce it. Acquisition
telemetry explicitly lists all optional complete-reference reads as unresolved.
This does not assert that the base answers the task or that any missing evidence
is unnecessary. Generation still sees the unchanged actual base Context.

Ordinary `ValueError`, source/snapshot mismatch, fabricated origin membership,
unverified section content, cycles, missing index membership, tokenizer identity
errors and malformed proof remain hard errors. No broad exception handler masks
them. In particular, an unauthorized reference keeps its existing explicit
unresolved-source status; it never becomes an acquired source or a budget refusal.

Pure validation binds the refusal receipt to the exact unchanged base. Durable
validation re-reads authorized immutable atoms and replays acquisition and
admission without retrieval, reranking, Qdrant or a model call. Counts at a token
limit are existing recorded tokenizer telemetry bound to the exact strings, not
an independent re-execution of the tokenizer or a semantic-support certificate.
Forged reasons, observed counts, unit membership, base bytes and token-input hashes
are rejected. Successful dependency Packs retain their existing revision/proof.

## Alternatives, migration and validation

Rejected alternatives: increasing 80 atoms/128 combined atoms/6,500 added quote
characters/16,000 serialized characters/6,144 token proxy; cutting referenced
sections; choosing a question-specific reference subset; changing the Prompt;
silently swallowing arbitrary failures; or treating optional-read refusal as a
complete-source or answer PASS.

No business-schema, Alembic, API type, frozen evidence-offset, Gold, historical
score or financial authorization migration. The existing profile remains opt-in.
Rollback selects the prior implementation/profile and leaves historical receipts
unchanged. The new receipt is additive internal Pack provenance.

Authored controls cover resource boundaries, whole-stage refusal, exact base
identity, immutable durable revalidation, source/authority failures and ordinary
unexpected errors. Actual Q1 DB replay verifies the concrete failures and a fixed
historical PTO dependency Pack protects its original complete acquisition/prefix.
These are CODE_FIXED/OFFLINE_VERIFIED claims only; a real final-answer improvement,
protection run or Challenger qualification requires its own authorized product
execution. Original quality55 failures remain failures.

The candidate replay of the actual Q1 database reconstructed both original base
Packs with their complete recorded hashes: MSS retained 35 spans and refused
157 dependency atoms; GOAWAY retained 49 spans and refused 160. Pure evidence
validation and durable omission replay passed. The historical PTO control retained
its original 50-span prefix and all 122 final spans (65 recovery, 57 TLS), with
5,560 pinned BGE tokens. All PTO Pack fields matched after excluding only the
historical acquisition timing object; this is **not** whole-Pack byte equality.
The first replay's whole-Pack equality assertion failed on that timing difference
and remains preserved as `candidate-01`; `candidate-02` records the explicit
non-clock comparison. The isolated database was removed in both attempts.

These replays used the existing pinned tokenizer on CPU, with zero Provider, GPU,
Qdrant or ledger operations and no new final answers. The authored assembly
control additionally verifies that the refusal metadata changes neither the
generation input bytes nor admission at that exact input-byte limit. Runtime
evidence is retained under ignored `quality55/local-dependency-replay/`.
