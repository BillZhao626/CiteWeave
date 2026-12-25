# Show a calculation beside its cited inputs

Status — optional local reading workbench

## Decision

Two quotations often leave the user doing the work. For a narrow class of Chinese questions the reader now shows a checked calculation above both unedited passages. An optional arithmetic receipt binds a result, explanation and measures to one quoted block per participating source. A/B is selection order. No relevance score, file name, upload time, or other conversation provides a number.

The reader supports comparing a single same-day time interval or two matching attendance limits, and testing an explicitly additive party against a limit which includes the requester. Refuse the extra calculation for competing rules, different subjects, ambiguous totals or missing operands. Keep the quotes. A pending, directly matching provision can be shown if there is no confirmed schedule. Capacity is not availability. A user correction changes the present calculation and never reserves anything.

A new Reading serializes the calculation and the unchanged citations in the same immutable turn. Validate label order against document versions, then recompute the receipt from the hash-checked excerpts on rehydration. Never synthesize a new field for an old answer. Preserve verification of version 1 if its operation set changes. There is no new schema migration, search index, prompt or service.

## Alternatives and tests

[FinQA](https://aclanthology.org/2021.emnlp-main.300/) and [its evaluator](https://github.com/czyssrs/FinQA/blob/main/code/evaluate/evaluate.py) distinguish program evaluation from evidence discovery. [TAT-QA](https://aclanthology.org/2021.acl-long.254/) motivates checking operands before applying operations. We chose a small set of deterministic operations instead of a general expression interpreter, blanket subtraction of highlighted numbers or front-end-only arithmetic. This does not reproduce either benchmark.

Test selection reversal, time offsets, different pages or subjects, incompatible units, absent party membership, numbers in the wrong role, forged results and legacy reopens. The workspace keeps the quoted passages and direct citation controls. To disable new calculations skip the call on creation while retaining the verifier for persisted answers.
