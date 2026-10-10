# E1-A actual execution register

2026-10-09 · Provider-free only. Commands ran from the repository root through
the existing virtual environment. Counts overlap; never add reruns to obtain
independent samples. Failure/partial output logs remain ignored under
.runtime/evaluation/e1a. No new Human/Judge scoring was executed.

## Tests and checks actually run

| Command | Actual outcomes / retained evidence |
| --- | --- |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_review.py tests/test_evaluation_e1a_evidence.py --tb=short | Initial collection ERROR: adapter module absent; red-initial.log |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_review.py --tb=short |1FAIL before stable-source-ID repair; red-lineage.log |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_review.py tests/test_evaluation_e1a_evidence.py tests/test_evaluation_foundation_review.py --tb=short |9PASS after first mapping/lineage implementation |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_evidence.py tests/test_evaluation_e1a_review.py tests/test_evaluation_e1a_workflow.py --tb=short |14PASS; first-mapping-green.log |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_components.py --tb=short | First collection ERROR: nonexistent DocumentScope helper import, components-first.log; corrected Scope import then4PASS, components-second.log |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_gold.py tests/test_evaluation_e1a_range_metrics.py --tb=short |6PASS; workflow-first.log |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_components.py tests/test_evaluation_e1a_gold.py --tb=short |9PASS at that point; later wrapper test included in full gates |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_evidence.py tests/test_evaluation_e1a_components.py tests/test_evaluation_e1a_gold.py tests/test_evaluation_e1a_range_metrics.py tests/test_evaluation_e1a_review.py tests/test_evaluation_e1a_workflow.py --tb=short |25PASS before profile/coverage additions; focused-final.log |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_identity.py --tb=short |1FAIL before separate E1-A certificate profile; red-profile.log. GREEN included in subsequent gates |
| .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_coverage.py --tb=short |1FAIL (related source-group clusters2instead of1), red-coverage.log; minimum graph fix then1PASS, green-coverage.log |
| CW_RUN_INTEGRATION=1; .venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_public.py tests/test_evaluation_foundation_postgres.py --tb=short | pg-first.log4PASS/1FAIL due concurrent source formatting invalidating E0 certificate; pg-second.log5PASS; pg-final.log5PASS after profile changes; final-source pg-final-v2.log5PASS after coverage change. No skip/fail in the final run |
| .venv/Scripts/python.exe scripts/check_release.py | First full final-offline-gates.log1013PASS/458integrationdeselected/72frontendPASS; corrected coverage final-offline-gates-v2.log1014PASS/458deselected/72frontendPASS |

The release script actually runs:

```text
.venv/Scripts/python.exe -m ruff check src tests scripts migrations
.venv/Scripts/python.exe -m ruff format --check src tests scripts migrations
.venv/Scripts/python.exe -m pytest -q -ra -m "not integration"
.venv/Scripts/python.exe scripts/prepare_web.py
.venv/Scripts/python.exe scripts/check_contracts.py
node node_modules/typescript/bin/tsc --noEmit
node node_modules/eslint/bin/eslint.js .
node node_modules/vitest/vitest.mjs run
node node_modules/vite/bin/vite.js build
```

Node commands run in apps/web. Final335Pythonfiles lint/format pass; generated
API/OpenAPI TypeScript checks, frontend lint/typecheck/build pass.
Developer formatting also ran ruff check --fix and ruff format on new E1-A/
foundation paths, then the same whole src/tests/scripts/migrations lint scope.
No unrelated tracked business source was changed. Existing2Pythondeprecation
warnings and Vite>500kB warning remain.453other integration scenarios were not
run; the458offline deselections include the5separately executed scenarios.

## Real document export and database protection

Exact command pattern:

```powershell
.venv/Scripts/python.exe scripts/evaluation_e1a.py --output .runtime/evaluation/e1a/<new-directory>
```

Actual new directories: sample-first (Gold tuple JSON serialization failure),
sample-second (mutation did not change the proposed output; rejected),
sample-third (successful8task/3document/22range export), review-final (successful
full-source8packets/16HTML/10controls), review-final-v2 (final source-group-corrected
export). All previous artifacts remain untouched. Gold/rubric output was
explicitly normalized to JSON; the no-op control was replaced before reporting.

Actual source prep also directly invoked prepare_public_sample against
.runtime/evaluation/corpus:3hash-verified real PDFs,8tasks,22resolved ranges.
Final packet models,8review/8blind HTML counts,10controls and current
CertificationIdentity were independently parsed/verified by a separate local
Python verification command. There is no human approval receipt or Judge pair
among the exports. Semantic controls remain7unreviewed pairs, not7PASS.

Before PG: the ignored pg_state.py script read and hashed19application tables
and the database list. After each frozen round the same snapshots were compared
exactly: unchanged. Only existing citeweave-m0-postgres-1 was started/stopped;
no new service/container/volume was created or removed. The fixture itself
created/migrated/dropped only cw_conversation_test_UUID databases.
No application DB URL, password, row contents or Provider body was printed.

Final git diff --check, git check-ignore for packets/logs, empty git ls-files
.runtime, stopped-container inventory, task-document local links and current
source certificate checks passed. HTML/JSON verification is structural/readability
inspection; semantic Gold and visual source-page review by real humans remain
pending. No real E5/BGE/Qdrant/Provider/Judge dispatch or paid cost occurred.
