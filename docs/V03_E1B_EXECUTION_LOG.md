# E1-B actual execution register

Started2026-10-09; final runs2026-10-10 Asia/Shanghai. All receipts/logs ignored
under `.runtime/evaluation/e1b/session-20261009/`. Counts overlap; reruns and
control/template applications are never added to independent sample counts.

| Actual command/run | Actual outcome / retained evidence |
| --- | --- |
| pytest tests/test_evaluation_e1b_readiness.py, first | Collection ERROR absent e1b_reporting; red-readiness.log |
| Same after initial implementation |4PASS; green-readiness.log |
| Initial focused readiness/identity/Gold |10PASS; focused-first.log |
| evaluation_e1b export review-first |FAIL Task.version assumption;8 partial packets retained, review-first.log |
| evaluation_e1b export review-second |8packet/12control export, semantic9/Human/Judge pending; review-second.log |
| Expanded readiness-second |8PASS/1FAIL synthetic split span lacked char map; readiness-second.log |
| Fixed explicit synthetic geometry readiness-third |9PASS; readiness-third.log |
| Focused final-prelive contracts/components/identity/Gold/range modules |23PASS; focused-final-prelive.log |
| Whole Ruff lint and format prefreeze |PASS;342Python files format pass |
| evaluation_e1b export review-final |8packets/15aspects/12controls/9Judge candidates; old ranges and previous-Gold refs verified; review-final.log and preparation-verification.json |
| Integration live-first |1FAIL wrong config key before ingestion; live-first.log and partial recipe retained |
| Integration live-second |1FAIL verbose source notice exceeded40-character business license tag; live-second.log, owned UUID DB cleaned; no business schema change |
| Integration live-third |1PASS,371.10s;3real sources/731children/12pairs; exact source identity at that run. Superseded source, receipt preserved |
| Integration live-final |1PASS,484.19s;4real sources/855children/14pairs; source frozen throughout; live-final.log |
| scripts/check_release.py final |1025PASS/459integrationDESELECTED/0FAIL/0SKIP,153.05s backend;342Pythonfiles lint/format;72frontendPASS, lint/typecheck/build/generated contracts/doc links PASS; final-offline-gates.log |
| Isolated E1-A/E0 PG regression final |5PASS/0FAIL/0SKIP,26.25s; serial after gates; pg-final.log |
| Append-only review/coverage finalization |22packets/44HTML/14new empty forms+unit sidecars,178catalogue records/10connected components,13capability rows; current241-file certificate verifies; delivery-finalization.log |
| Original-resource verification |19application table counts/hashes and DB list equal;264original collection names equal; delayed configuration/point-count baseline equal; resource-verification.json |
| Initial stopped-state restoration |FAILED immediate post-Stop-Process listener check; both proven owned processes already terminated; restore-first-failure.log, no Docker stop yet |
| Restoration recovery after state readback |PASS; existing PG/Qdrant stopped, session gateway/port absent, running containers0, all existing containers/volumes retained; restore-final.log/services-restored.json |
| Delivery-only inspection first |FAIL invalid Python encoding alias utf8-sig; check-delivery.log, corrected to utf-8-sig; no source/experiment mutation |
| Delivery-only inspection final |PASS; current241-file certificate,14complete/equivalent queries,39rule-control outcomes,137local calls/32branch calls,14null-decision forms,93document links, all inspected588artifact files ignored and none tracked, diff whitespace and stopped inventory; check-delivery-v2.log/delivery-verification-final.json |

Integration command:

```powershell
$env:CW_RUN_INTEGRATION = "1"
$env:CW_E1B_OUTPUT = ".runtime/evaluation/e1b/session-20261009/live-final"
$env:CW_E1B_USGS_PDF = ".runtime/evaluation/e1b/session-20261009/source-candidates/usgs-c1301.pdf"
.venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1b_live.py --tb=short
# The output above exists: a reproduction MUST select a NEW output directory.
Remove-Item Env:CW_RUN_INTEGRATION, Env:CW_E1B_OUTPUT, Env:CW_E1B_USGS_PDF
```

Other final commands (output/receipt paths above):

```powershell
.venv/Scripts/python.exe scripts/evaluation_e1b.py --output .runtime/evaluation/e1b/session-20261009/review-final
# Reproduction requires a NEW output directory, not review-final.
.venv/Scripts/python.exe scripts/check_release.py
$env:CW_RUN_INTEGRATION = "1"
.venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_public.py tests/test_evaluation_foundation_postgres.py --tb=short
Remove-Item Env:CW_RUN_INTEGRATION
.venv/Scripts/python.exe .runtime/evaluation/e1b/session-20261009/finalize_review.py
.venv/Scripts/python.exe .runtime/evaluation/e1a/pg_state.py .runtime/evaluation/e1b/session-20261009/application-after.json
.venv/Scripts/python.exe .runtime/evaluation/e1b/session-20261009/qdrant_inventory.py qdrant-metadata-after.json
.venv/Scripts/python.exe .runtime/evaluation/e1b/session-20261009/verify_resources.py
# Snapshot/finalization scripts also require new paths; these historical outputs exist.
.runtime/evaluation/e1b/session-20261009/restore_services.ps1
.runtime/evaluation/e1b/session-20261009/restore_services_recovery.ps1
.venv/Scripts/python.exe .runtime/evaluation/e1b/session-20261009/check_delivery.py
git diff --check
```

Readiness red/green/expanded commands used
`.venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1b_readiness.py --tb=short`;
interim multi-module focused rows retain actual result logs, while the exact
multi-module argv was not retained. Final full gate covers all current unit
modules. Do not infer a more precise historical command from its PASS count.
The offline gate excludes459 integration tests; six distinct selected integration
tests passed separately,453 integration scenarios remain unexecuted in this task.
Focused tests, reruns and templates overlap and must not be summed. Existing two
Python deprecation warnings and Vite>500kB warning remain.

Isolated PG fixture creates/migrates/drops only its own UUID database. Existing
catalog upload and run_ingestion create READY legitimately. No Redis/Celery
delivery, Provider or Judge is dispatched. Exact attempt collection ownership
is proved before deletion. Raw public sources/blobs/extracts/candidate/local-model
request observations stay ignored. Keys/full DB URLs/Provider bodies are not
printed or published. Labels in unit tests are synthetic declarations only.

Additional inspection: official USGS download returned200 and fixed hash; Web
PDF fetch was403 and USGS policy open timed out, preserved as acquisition-channel
limits, not a missing source repaired with unrelated content. Product parser
preflight succeeded16pages/974blocks. Poppler rendered USGS physical2/3/4/8 and
NIST physical6; source title/time row/rights/column layout inspected. NIST render
emitted missing display-font warnings for Symbol/ArialUnicode; selected rendered
text was legible. One inspection command had Windows quoting SyntaxError and one
read used default GBK on UTF8 JSON; corrected explicit script/encoding. Neither
is a passing test or semantic Human review.
