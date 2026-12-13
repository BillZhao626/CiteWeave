# CW-01: place task and effective state before audit history

Historical initial proposal. The single later repair, actual confirmation and
HOLD closure are recorded in [ADR0163](0163-memory-context-closure-held-after-real-confirmation.md).

2026-12-13. Experimental, default off; no real-model quality adoption.
Parent `fa8949c`; confirmation frozen in `benchmarks/cw01_confirmation.json`.

L01/16's actual Interpreter input includes an eligible retired False setting,
its original key and its introducing source. The native output chooses shift,
no history and no state operation. Its published Writer then explains both
strict/default possibilities instead of applying the agreed False setting.
This is the first observed failure, after availability and before retrieval.
L01/17 is a cascade: the previous turn did not restore the identity, so an active
withdrawal target is absent. The output declares return without any source and
is correctly rejected. Better prompt ordering is a hypothesis, not a proven
explanation of the model's internal cause or a fix for every lifecycle case.

Decision: one server-owned `interpretation_context_profile=decision-first-v1`.
After all existing candidate validation and lifecycle eligibility construction,
move the current task, effective state, restoration catalogue and operation
contracts before the complete audit history. Move the exact output schema last.
Prepend a short decision sequence to the unchanged original system message.
Every JSON value survives, including conflicting/unavailable facts, scopes,
source identities and future fields. Do not select a value, infer an operation,
edit a raw model output or change downstream guards. Disable returns the exact
old message bytes. Enable requires relevance-v10 and exclusive-return-v2.

Research used to choose this one factor:

- [Lost in the Middle](https://arxiv.org/html/2307.03172v3) tests context position;
  availability is insufficient. It motivates measuring placement, not a claim
  that this particular model must improve or that sorting history fixes intent.
- [LongMemEval](https://arxiv.org/html/2410.10813v2) separates updates, temporal
  reasoning and abstention. Keep those tasks distinct and score full parents.
- [OpenAI accuracy guidance](https://developers.openai.com/api/docs/guides/optimizing-llm-accuracy)
  separates missing context from inconsistent use. The actual L01 input rules
  out another broad retrieval redesign as this experiment's first intervention.
- [OpenAI eval guidance](https://developers.openai.com/api/docs/guides/evaluation-best-practices)
  motivates frozen, task-specific comparisons and full actual answer review.
- [Anthropic context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents),
  2025-09-29, favors clear information boundaries and a limited attention budget.
  We keep the existing two responsibilities and add no extra model call.
- [Chroma Context Rot](https://www.trychroma.com/research/context-rot), 2025-07-14,
  warns that needle availability and realistic use differ. Its vendor benchmark
  is not CiteWeave evidence. Position and total added input are both recorded.
- [LangMem management implementation](https://github.com/langchain-ai/langmem/blob/main/src/langmem/knowledge/tools.py)
  exposes memory content, identity and action separately. This supports explicit
  roles, but its store mutation is not our immutable source/Acceptance proof.
  No implementation is copied and no new memory store is introduced.

Alternatives: reject another generic instruction alone (it leaves decision
inputs dispersed); reject lexical scenario heuristics (question-specific
selection and cross-object risk); reject deleting old conflicts; reject an
extra planning model call before proving a cheaper input-only intervention.
Do not change Writer or the fixed refusal protocol in the same comparison.
The latter still prevents a useful, specific insufficiency explanation; retain
that known limitation rather than changing outputs or counting a canned refusal
as complete help.

Migration impact: none. No database, OpenAPI, retrieval, ranking, evidence,
state reducer or Acceptance change. Stable default and fa8949c rollback remain.
Additional input and zero-call local controls are measured by
`python -m benchmarks.cw01_diagnosis`; this is representation/safeguard evidence.

Budget: the old product adapter hard-codes cumulative 300 requests. With the
sealed old 277 and a new independent allowance of 48, it rejects 325 > 300 via
`candidate_original_total_ceiling`. Owner explicitly instructed not to reuse old
slots or bypass conflicting policy. No grant is issued, no paid comparison is
run, and no aggregate ceiling is edited. The new authorization remains unused.
All six planned parents remain missing in the confirmation denominator.
Retain the opt-in for review; **do not adopt or claim actual answer gains**.
