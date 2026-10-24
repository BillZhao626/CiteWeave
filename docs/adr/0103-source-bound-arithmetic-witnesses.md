# ADR 0103: Optional arithmetic witnesses from actual source assignments

Status: Development candidate, default OFF; no semantic or release promotion.

## Evidence and ownership

Actual quality42 PTO output states `60 + 25 = 86`. Actual quality50 output
states `40 + 20 + 25 = 90` and `40 + 20 + 0 = 65`, although its complete source
formula is visible. This is generation arithmetic failure, separate from the
missing confirmed-handshake lifecycle rule. Correct calculation cannot establish
that an Initial/Handshake timer remains active.

## Decision

Provide a small deterministic source arithmetic function, using a bounded AST
interpreter and exact rational quantities. Never execute source code. Accept one
complete named assignment from an actual final EvidencePack quote. Require every
variable to have one explicit literal assignment in the current question; retain
its exact positions and units. Convert compatible units; reject ambiguity,
missing inputs, unknown units, inconsistent dimensions, unsafe calls, excessive
powers/magnitude, zero divisors and negative physical inputs. No protocol/task
name, expected answer, inferred default or Gold enters this function.

An explicit `generation_arithmetic_witnesses` setting adds successful numeric
witnesses to generation intent. The original question, source quotes, order,
identity, complete Pack and system Prompt remain unchanged. Each witness labels
its narrower authority: arithmetic under those literal assignments, with rule
applicability, negation, exceptions and normative strength **not inferred**. It
does not become a source, override a rule, rewrite a final answer, or certify a
claim's support. Unsupported or incomplete assignments yield no witness. The
existing full input/token/deadline and citation checks still run. The evaluation
CLI records the opt-in setting in configuration and resets it after execution.

## Alternatives, limits and validation

More model-only Prompt wording has no new causal basis. A large Agent framework,
per-chunk generation, uncalibrated Judge authority and hard-coded PTO answers are
rejected. A general natural-language rule solver is outside this bounded change.
In particular a source instruction setting an input to zero is not automatically
applied when the current question provides another value; the caller/model must
still respect the complete source condition. Identical data may describe a
hypothetical or negated scenario: witnesses explicitly do not certify premises.

Test exact historical arithmetic, floor/zero/unit/backoff boundaries, malformed
inputs and source/citation identity. Then compare actual generated answers under
fixed captured contexts, followed by a few normal product tasks only if useful
and within all existing authorizations. An arithmetic unit test is not E2E or
task PASS. Preserve raw outputs and protect normative/source positive cases.

No database, public API, immutable evidence, Gold, budget, model, Agent allowance,
ranking or capacity migration. Rollback is disabling the setting or reverting
this adapter. Prior receipts and original scores remain authoritative.
