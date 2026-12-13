# ADR 0162 — Close an admitted source corridor's trailing sentence

2026-12-13. Engineering option, **default off**; no answer-quality adoption.

ASY05's actual ranked Pack ends at the first line of a Python 3.13 version
note. The next immutable line completes the count-preservation condition. The
earliest loss is assembly, after ranking. Existing `open_boundary_completion`
already proves the two lines are connected, but had not been applied to an
admitted corridor endpoint. Memory and Writer are separate factors.

| Alternative | Benefit | Cost and boundary |
|---|---|---|
| Widen the rank window/source interval | May include more conditions | More unrelated context; no proof of a sentence boundary; risks displacing useful evidence |
| Reuse physical sentence completion at a corridor endpoint | Adds a proved adjacent complete tail without changing ranks | Bounded extra source reads/tokens; limited to the existing same-page geometry and complete-stop rules |
| Strengthen Writer instructions | Small prompt edit | Cannot expose a line absent from Writer input; needs model validation |

Choose the second. Server setting
`structural_source_corridor_sentence_completion=False` preserves the retained
profile exactly; enabling requires the existing corridor setting. Admit **all**
original corridors first so tail additions cannot consume their capacity.
Reuse actual endpoint children, bounded neighbors and unchanged physical proof;
do not invent children, inspect query keywords or join parents/pages. Require
a complete stop and a combined interval at most24 atoms. Preserve2048 BGE
tokens,6400 serialized characters,96 total atoms and3200 extra source characters.
Insufficient proof/capacity retains the original Pack, without a partial tail.

A separate `bounded_source_corridor_sentence_v1` receipt identifies each tail.
Durable validation re-reads endpoint/neighbors, re-derives membership/geometry
and checks retention, lineage, uniqueness and enablement. Old corridor receipts
and Acceptances are unchanged. New labels follow existing source order and may
move within a new request; immutable source IDs/versions/offsets/quotes/boxes
survive. Never attach an old answer to the newly labeled candidate context.

Migration impact: none. No schema, API, Memory, ranking, source offset, prompt,
model, budget, Acceptance semantics or frontend change. Rollback disables the
new setting. No new model request is authorized.

Eight exposed actual rank inputs pass read-only product PostgreSQL/selector/
local-tokenizer/pre-generation validation. Retained Packs match8/8 exactly;
only ASY05 gains a line,618→652 BGE tokens. This proves physical assembly, not
a new Writer result or independent end-to-end answer gain. Historical ASY05
remains2/3 necessary and Strict failed. See the [audit and result](../PROVIDER_FREE_EVIDENCE_CLOSURE_20261213.md).

Provider-free follow-through exercises an actually added tail through normal
HTTP and durable commit on original synthetic source lines. Reconnection and
lost-receipt replay recover one Acceptance without regeneration; altered-proof
and disabled-at-commit controls remain unpublished. Generator/rank replies are
authored controls, not DeepSeek outputs or semantic-quality gains. Production
code and adoption status are unchanged.
