# Judge reliability after bounded recovery

Current offline closure is recorded in [Semantic Quality Closure](SEMANTIC_QUALITY_CLOSURE.md).
The stricter candidate binds the exact plan hash and bounded metric/unit arrays,
and rejects duplicate JSON keys/nonfinite values. Historical results remain
24 SCORED / 36 INVALID; replay is not a new live stability or accuracy result.
R3 resolves the D2 scoring boundary described as pending at the end of this
historical report. Formal Gold approval and paired Human calibration remain pending.

Status: `ENGINEERING_PARTIAL / UNCALIBRATED / HUMAN_PENDING`.
The historical pilot's unresolved Judge request remains UNKNOWN, with its old
reservation and stop intact. It was not resent or reclassified.

The new authority produced 60 distinct Judge calls in execution-02. All 60
Provider transports completed, with maximum reported input 28,392 tokens and
output 1,093 tokens, within 32,000/4,096 limits. No new output-length failure or
transport UNKNOWN occurred. Actual observed SSE bytes, DONE markers, usage and
normalized text were verified. HTTP iterator EOF is not proved merely by DONE.

| Unit | Actual result |
| --- | --- |
| Disjoint planned batches | 137 |
| SCORED batches | 24 |
| INVALID batches | 36 |
| NOT_RUN batches | 77 |
| Whole case plans | 1 fully SCORED, 18 PARTIAL, 14 NOT_RUN |
| Structured validity among actual calls | 24/60 = 40% |
| Actual Human assessments / paired calibration | 0 / 0 |

These batches are not 60 independently completed task assessments. Missing
batches retain their metric/unit denominator; rejected raw labels are not used
as scores. The single fully SCORED case is not a certified quality PASS.

Geometry projection removes only reversible coordinate/audit material. The
actual answer, source/version/offset/quote identities, full actual model context
and distinct provisional reference sources remain bound to each plan. Agent
context includes the actual user-role receipt working set, rather than omitting
it because it is not an assistant/tool message. Source reference is never
represented as something the generating model saw.

The remaining failures are output identity failures. Overlapping diagnostic
counts are 30 outputs with extra metrics, 6 with missing metrics, 4 with wrong
unit membership and 5 with invalid structured schema. A response can have more
than one defect. For example, a batch asking only for aspect completeness,
context sufficiency and refusal correctness returned extra claim metrics and
invented claim IDs. Strict validation rejected it despite a short response.

A later per-batch output schema and template enumerate exact metric keys and
item IDs, without supplying verdicts. Deterministic checks preserve the input,
all planned units and the strict assessment binder. This template was added
after the 60-call cap was exhausted: `NOT_SENT / REAL_STABILITY_NOT_VERIFIED`.
No remaining historical or new allowance was invented to test it. The first
campaign's missing candidate custody sidecar caused Judge preparation to stop
before any Judge call; the failed attempt remains preserved and the exposed
development sidecar was repaired without changing dataset bytes.

Human calibration is still entirely missing. Existing Core protocol requires
two independent Humans, at least 20 paired units per error category and at least
three source clusters, with disjoint connected-component splits and the
specified position, length, same-model, version, partial-answer and unsupported
evidence bias checks. Precision, recall, F1, agreement and critical miss rate
are `NOT_MEASURED`; test fixtures and AI notes do not fill that denominator.

Blank forms must bind the same actual output, evidence, segmentation, rubric
and plan. Apply Owner candidates only to identical Task identities; the revised
STOP_SENDING sender question does not authorize scoring the frozen received
question with sender-side Gold. D2 precedence remains Human pending.

Private receipts: `.runtime/evaluation/quality-repair-20261016/execution-02/`
and `judge-engineering-audit.json`. Newer execution plans with no Judge allowance
retain NOT_RUN. Judge engineering recovery is therefore partial, not stable.
