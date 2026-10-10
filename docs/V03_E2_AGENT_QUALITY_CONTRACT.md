# E2 to Agent evaluation contract

2026-10-10 · Design interface only. No Agent Runtime, tool executor or MCP is
implemented or authorized by this document. Current package identity remains
0.2.0. The Owner's E2 request authorizes this evaluation handoff.

Reuse the existing Task/Dataset/Source/Gold/SupportGroup/Aspect, exact source
ranges, applicability bindings, trace identities and campaign accounting. An
Agent adapter must produce compatible evidence, execution and assessment records,
with a distinct candidate/adapter identity. It must not introduce a second task
or scoring system, inherit provisional labels as Human approval, or use historical
answers as source evidence.

| Contract | Required future observation | Admission / assessment |
| --- | --- | --- |
| Task success | Exact task, authorized source versions, necessary aspects and actual accepted output | Same success rubric and planned denominators as the frozen RAG arm; semantic missingness retained |
| Tool selection | Registered allowed tool identity, proposed arguments, authorized scope, actual dispatch and result | Assess necessity and suitability separately from argument/schema validity; no approved labels currently exist |
| Parameters and permission | Schema validation, immutable version/range identities and authority checked before side effects | Invalid or out-of-scope actions fail closed and remain failed task attempts |
| Multiple dependent steps | Parent observation/result references and ordered actual steps | No invented prerequisite result; partial/failed dependency cannot silently become success |
| Evidence sufficiency | Retrieved ranges, actual dispatched context, claims and supporting AND/OR groups | Physical citation validity stays separate from semantic support and source sufficiency |
| Intent and refusal | Actual history head, interpretation, scope, unsupported requests and final result kind | Assess incorrect refusal, unsupported completion and historical contamination with applicable Human labels |
| Recovery | Stable task/step/run identities, durable dispatch reservations, terminal facts and readback | At least once execution requires effective idempotence; unresolved paid side effects cannot be replayed |
| Reliability and cost | Full plan, attempted/accepted/failed/UNKNOWN/NOT_RUN, stage/total latency, physical sends, tokens and costs | Shared finite authority and explicit missing costs; no success-cost claim without trustworthy success labels |
| Paired comparison | Same frozen exposed tasks/sources/rubric, distinct RAG/Agent candidates and bounded call plans | Keep one primary observation per arm and family pairing; repeated turns and shared sources are dependent |

Minimum entry conditions are a reproducible RAG execution identity and real
baseline receipts, a concentrated set of reviewed applicable task/Gold/answer
labels, a concrete finite Agent/tool authority and recovery contract, and a
preregistered paired comparison with explicit success, missingness and risk rules.
The reviewed slice must include refusal, partial evidence, history, scope and
dependency failures; its coverage limits remain visible. A small valid reviewed
slice can support bounded Agent development without first completing200 families,
an unseen Challenge or all performance experiments. E2 provisional diagnostics
alone do not certify semantic success or automatically authorize Agent execution.

Prioritization must follow actual E2 failure evidence in the final system report.
Product Prompt, ranking, context or parser fixes require a distinct candidate and
preserved E2 baseline; evaluate proposed repairs on Development/Regression first.
Independent Confirmation remains sealed until separately authorized, and cannot
be used to select a repair. Tool-specific Human labels and adversarial permission
tests remain new work rather than claims about currently measured RAG capability.

Actual E2 delivery decision (2026-10-10): entry conditions are **NOT MET**.
The frozen60-family/68-turn batch produced one documentary Acceptance and one
UNKNOWN interpretation outcome, with66 NOT_RUN. All3 provider transports completed;
the UNKNOWN Run has KNOWN_RESULT_NOT_ACCEPTED after invalid historical origins.
The accepted answer is factually correct in AI provisional review but its actual
context/citation omits the defining continuation lost at RRF top20. No Human
semantic labels or successful two-turn family exists. See the
[system quality report](V03_E2_SYSTEM_QUALITY_REPORT.md) for exact evidence and
nonexclusive repair hypotheses. A reviewed applicable slice and an explicit
recovery/comparison contract are the next prerequisites; authored task count and
unused E2 budget do not supply Agent/tool execution authority.
