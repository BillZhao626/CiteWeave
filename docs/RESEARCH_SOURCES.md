# Primary sources and transfer tests

Checked 2026-12-15. These sources inform mechanisms and counterfactual tests; their
benchmark gains are not CiteWeave results. No new framework was installed and no
evaluation model was called. Source text was read through its official proceedings,
author paper or official guide. Existing licensed, version-pinned product sources
remain the evidence used by the actual runs.

| Source | Transferable mechanism | Limitation in CiteWeave | Concrete verification |
|---|---|---|---|
| [Using Goals in Codex](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex), OpenAI, 2026 | Persistent objective with measurable finish and verification surface | A goal does not authorize calls, source exposure or publication | Stop against this handoff's actual receipts, safe synchronization and unrun experiment boundary |
| [Iterating Development Workflows](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex), OpenAI, 2026 | Durable scoped instructions and reusable handover records | The illustrated file layout is optional; more planning files are not research progress | One entry index points to actual code, commands, failures and results |
| [Iterative Repair Loops](https://developers.openai.com/cookbook/examples/codex/build_iterative_repair_loops_with_codex), OpenAI, 2026 | Separate review, bounded repair and trustworthy validation | A self-judged loop can optimize its own evaluator; repair is not permission for an endless campaign | Predeclare single factors, frozen families, negative protections and finite stopping rules |
| [LongMemEval](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d813d324dbf0598bbdc9c8e79740ed01-Abstract-Conference.html), ICLR 2025 | Separate indexing, retrieval and reading; evaluate updates, temporal reasoning and abstention | General long conversation memory is not PG's transactional state authority | Offered→declared→validated→Writer→published, with supersession/withdrawal and false-value controls |
| [RAGChecker](https://arxiv.org/abs/2408.08067v2), 2024 | Diagnose retrieval and generation at finer claim granularity | Automated entailment/evaluation can disagree; no new LLM judge is authorized | Keep input-group coverage, answer correctness and local support distinct; retain independent review as missing |
| [Lost in the Middle](https://aclanthology.org/2024.tacl-1.9/), TACL 2024 | Vary evidence position while holding information fixed | Its models/tasks do not identify the cause of a specific Flash failure | Same evidence bytes/labels/facts with controlled position and matched repeats; measure full publication |
| [MIPRO](https://aclanthology.org/2024.emnlp-main.525/), EMNLP 2024 | Optimize multi-stage programs against a downstream objective and consider credit assignment | Prompt optimization needs a budget and separate validation data; local prompt scores can mislead | Use full published Strict and source/state protections as end goals; no DSPy installation required |
| [Sufficient Context](https://arxiv.org/abs/2411.06037v3), 2025 | Stratify errors by whether the supplied context can support an answer; selective generation | A sufficiency classifier can falsely abstain and cannot grant source authority | Complete-source vs original evidence under fixed Writer; separately score appropriate abstention and false refusal |
| [ALCE](https://aclanthology.org/2023.emnlp-main.398/), EMNLP 2023 | Evaluate correctness and citation quality separately | Citation entailment scoring is fallible; a legitimate span can be incomplete support | RC03: inspect each assertion beside its cited span, then elsewhere support; preserve physical identity checks |
| [LLMLingua-2](https://aclanthology.org/2024.findings-acl.57/), ACL Findings 2024 | Extractive token selection trained for information retention | Compression can remove negation, exceptions or provenance. "Extractive" does not prove complete support | Retain exact authorized source spans/labels and compare condition coverage plus actual Writer outcomes at equal budget |
| [IRCoT](https://aclanthology.org/2023.acl-long.557/), ACL 2023 | Later retrieval depends on already acquired information | Intermediate reasoning can invent a premise; benchmark multi-hop QA is not authoritative state processing | A declared unsupported need may trigger one scoped lookup, but reasoning text never becomes documentary evidence |
| [FLARE](https://aclanthology.org/2023.emnlp-main.495/), EMNLP 2023 | Selectively retrieve and regenerate when an anticipated sentence lacks confidence | Token confidence may be unavailable or uncalibrated in the fixed API; more loops consume budget | Compare one bounded reacquisition against an equal-total-budget single pass; do not assume log-probability access |
| [Budget-Aware Tool Use](https://arxiv.org/abs/2511.17006v2), 2026 revision | Expose remaining tool/token resources and allocate planning/verification effort | Web-search-agent results do not establish technical rule acquisition; CiteWeave already has budget messages | Measure progress per declared need, redundant reads, working-set bytes and final-answer opportunity separately |
| [Recall Is Not Enough](https://arxiv.org/abs/2607.00725v2), 2026 preprint | Distinguish retrieved coverage from packed answer-bearing evidence; compare budgeted complementary selection and strong heuristics | Exploratory preprint, not independent validation here. Gold answer survival is not source legality or complete conditional support | E1 compares task selection, a strong query-focused baseline and source Oracle under the same capacity, then measures new complete published answers |

The constraint-aware assembly proposal borrows a budgeted coverage formulation,
not a claim that a submodular score recognizes entailment. Dependencies between
rules, exceptions and conditions can violate simple independent-utility assumptions.
The core uncertainty is how obligations are extracted and supported without Gold
leakage; E1 explicitly tests that uncertainty.

## Source code and evidence actually read

The implementation boundary is this project's independent code. In particular:

- PG history/event projection: `conversation_history_pg.py`, `conversation_history.py`.
- Identity/role and query interpretation: `history_relevance.py`,
  `state_use_contract.py`, `state_restoration.py`, `conversation_interpretation.py`.
- Retrieval and assembly: `structural_retrieval.py`, `retrieval.py`,
  `evidence_selection.py`, `ranked_paragraph_context.py`, `source_corridor_sentence.py`.
- Writer input and publication: `generation_context.py`, `conversation_evidence.py`,
  `conversation_evidence_pg.py`, `conversations.py`.
- Agent and budgets: `agent_context.py`, `agent_closure.py`, `agent_runtime.py`,
  `evaluation/foundation/terminal_rejection.py`.

The immutable source versions are CPython v3.13.7 `asyncio-task.rst` and existing
pytest/restic/hyperfine projections. CPython's ordinary-failure and SystemExit
conditions and restic v0.17.3 `doc/050_restore.rst` are evaluated against those
actual saved versions. Latest online documentation does not replace an old source
version or repair an old Citation. No former employer/lab code, prompts, data,
credentials or `审计私有/` content was used.

Keep [Memory](MEMORY_INTERVIEW_GUIDE.md) and
[Retrieval](RETRIEVAL_INTERVIEW_GUIDE.md) interview guides tied to these actual
observations. A proposal, an authored control, a frozen development result and an
independent confirmation are different evidence types.
