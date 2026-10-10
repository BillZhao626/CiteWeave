# E1-A Real Evidence & Benchmark Validity

2026-10-09 · **E1A_PARTIALLY_COMPLETE** · Human Review pending.
The owner's pasted E1-A request supersedes the older stop-after-E0 navigation
boundary for this task only. No paid execution, sealed opening, automatic
commit/push/PR/Release, business schema/semantics, ranking or Prompt change.

| Evidence label | Delivered boundary |
| --- | --- |
| DESIGNED | Revised200-family/400-view coverage plan, Human effort/source independence, ten validity controls, Judge sampling and formal preregistration |
| IMPLEMENTED | Exact source-range/DV/span/READY-index adapter, independent E1-A source certificate, unchanged-retrieval observation wrapper, range-union metrics, coverage exporter, readable/blind Gold packets, review/adjudication/revision import, unified semantic inputs and calibration counts |
| TESTED | Provider-free positive/negative contracts; real frozen PDF parsing22ranges; three rule controls; seven exported semantic review pairs remain unscored. Full command outcomes are in HANDOFF |
| LIVE_VERIFIED | Isolated PostgreSQL binding/readback of real NIST bytes/canonical spans, authorization/index/canonical/fence drift guards; E0 real FastAPI/ProductionRuntime/ledger/Acceptance/UNKNOWN controlled paths independently rerun |
| UNVERIFIED | New Human Gold/independent people, semantic discrimination of seven controls, true highly similar noise, representative partial/multi-hop/history tasks, full real-document E5/BM25/Qdrant/BGE chain and final generator use, Judge calibration, independently sealed/generalization quality |

Isolated PG uses test-only PUBLISHED index metadata and no external index.
LIVE_VERIFIED here is a durable adapter claim, not real ingestion/READY external
collection or complete retrieval quality. The three PDF review snapshots have
UNVERIFIED readiness and diagnostic UUIDs; they cannot enter a product resolver
with its default durable READY requirement.

## Focused E0 review

Start identity: HEAD9846007dc8fb77715f18ded05e5fd8357e22c108; E0 changes local
and uncommitted. git status matched the recorded E0 candidate paths; it was not
treated as independent test evidence. Review was restricted to foundation code,
relevant product boundaries and listed public data; no private audit/old RAG code.

| Risk | Review result and proof boundary |
| --- | --- |
| Task/Source/Gold/Rubric/Experiment identity | Actual preflight checks canonical artifacts, membership, current source, fixtures/configuration and planned mode; negative tests and controlled PG rerun. Gold receipt hashes do not prove authentic Human work |
| Renaming/duplicates/linked splits | **Actual defect found:** source lineage compared family/hash but omitted stable source ID. Same ID with changed edition/hash/family could evade cross-split association. red-lineage.log reproduces FAIL; minimum source-ID edge fix now passes. No sealed content was read |
| Denominators | Existing planned/attempted/accepted/missing/N/A/UNKNOWN reports retained; UNKNOWN cannot receive MEASURED or N/A quality, paired missing and own claim denominators remain explicit |
| Scorer/unit/pair identity | Existing metric revisions/definition hashes, ratio checks and accepted-only paired deltas retained. New range metric IDs supplement atom metrics; their references bind the actual range_metrics implementation module and overall source closure |
| Runner authorization/evidence/Acceptance | Existing authenticated public route, controlled transport, exact version/scope/Citation/Pack, durable readback/ledger and known-ID GET recovery rerun; no POST replay or production activation added |
| Current dependencies/certification | Source discovery covers new Python modules/scripts and existing product/Prompt/lock/migration/API bytes; same-run formatting actually caused certification_source_drift and was retained as a failed run, then rerun frozen |
| Historical exposure | Old protocols/test and all public legacy sets stay exposed; existing DEV Human attestation is preserved as a separate historical label scope. Neither proposal labels nor readable/blind packets are new Human Gold or sealed confirmation |

No additional reviewed E0 blocker is known after the source-ID fix and gates.
This is an engineering focused review, **not Human APPROVED status** or a
full independent historical/publication audit. Trust gaps above remain explicit.

Final E1-A adapter review also found that the new coverage graph omitted declared
source-group edges. red-coverage.log reproduced2 instead of1 cluster for related
different source bytes; explicit source-group, global family and variant edges
were added. green-coverage.log passes; the corrected inventory remains9 clusters.
Both final gates and real-PG verification are rerun after that source identity change.

## Implementation and actual artifacts

[Range adapter](../src/citeweave/evaluation/foundation/real_evidence.py) checks
explicit source content/edition, authorized workspace/KB, immutable DV/canonical
parser/blocks, physical spans and committed READY/PUBLISHED index metadata.
Re-read captured PG bindings before/after observation to catch same-name index
fence/config/metadata changes. A source ID selecting multiple versions is ambiguous;
select one exact version per task/experiment binding, not the latest filename.
Repeated text elsewhere does not change the block/range identity. No missing
span, permission, edition or parser mismatch is repaired by searching text.

Span witnesses can overlap or jointly cover a range. The original SourceRange
stays unchanged; [range metrics](../src/citeweave/evaluation/foundation/range_metrics.py)
use authorized materialized interval unions and existing AND/OR support semantics.
Finite Gold coverage is distinct from semantic sufficiency.

[Component adapter](../src/citeweave/evaluation/foundation/component_observation.py)
executes a supplied existing StructuralRetriever once, using its current Dense,
BM25, RRF60/top20, BGE and selection policies. Standalone exports are incomplete
by default. Parallel branch rank scopes, truncation, atom membership, Pack
expansion/decisions, BGE batch timing and total retrieval time are retained.
Missing branch/BGE/model messages cannot be inferred from a final citation.
Serialized generation-context presence is distinguished from dispatch/use.
The wrapper was exercised with the actual retrieval code and synthetic local
transport/model; **real E5/BGE/Qdrant execution was not performed in E1-A**.
Those services were stopped/unavailable at inspection; no simulated trace is
labelled real-component verification.

Retrieval-miss observations require complete Dense/BM25 **union** plus reviewed
Gold. Stage-loss observations require complete edges and exact Gold group
coverage. Pack decisions explain observed truncation/expansion, without claiming
causality. Generation error attribution additionally needs Human-reviewed semantic
context sufficiency and output claims; finite overlap alone does not establish it.
Missing observations/Gold remain UNKNOWN, and multiple findings can coexist.

[Coverage/scale plan](V03_E1A_BENCHMARK_PLAN.md) reports156 exposed views,
9 conservative source clusters and explicit dimension gaps. Keep200/400 as
a proposed authoring target; distinguish unknown real-independent families,
source clusters, repeated views and actual people/work. The eight-task sample
cannot stand in for the formal benchmark.

[Human/validity/Judge protocol](V03_E1A_VALIDITY_AND_REVIEW.md) covers the actual
review import/export, full source evidence, partial answerability state,
independent people, disagreement/adjudication and immutable revisions. All new
packets remain PROVISIONAL; there is no new Human approval or real Judge value.
[Preregistration](V03_E1A_PREREGISTRATION.md) lists the E1-B/E2 conditions.
[ADR0034](adr/0034-real-evidence-review-observation-adapters.md) records alternatives,
trust/observability limits and the absence of migration/product changes.

## Local commands and truthful outcomes

```powershell
# Offline/public repository gates; strips Provider credentials for the checks.
.venv/Scripts/python.exe scripts/check_release.py
# Explicit existing local PostgreSQL; fixture creates/drops UUID databases only.
$env:CW_RUN_INTEGRATION = "1"
.venv/Scripts/python.exe -m pytest -q tests/test_evaluation_e1a_public.py tests/test_evaluation_foundation_postgres.py --tb=short
Remove-Item Env:CW_RUN_INTEGRATION
# Existing frozen public PDFs required; no auto download and exclusive new output.
.venv/Scripts/python.exe scripts/evaluation_e1a.py --output .runtime/evaluation/e1a/new-review-packets
```

Receipts, full-source extracts and HTML are ignored under .runtime/evaluation/e1a.
Partial sample-first/sample-second outputs and their errors remain intact:
one JSON serialization bug was fixed; one no-op mutation was rejected and
corrected before final export. A wrong test helper import was corrected.
Source-lineage/profile RED and all observed failed runs are retained.
No skipped/deselected integration item is called PASS.
Final counts/commands/app-database protection and source certificates are in
HANDOFF, the [actual execution register](V03_E1A_EXECUTION_LOG.md) and ignored logs;
no historical E0 receipt was overwritten.

## Next Human decision

Review E1-A code/ADR, revised coverage plan, semantic rubric and the eight packets.
Supply actual first/independent second humans and adjudication capacity, then
review full sources/necessary aspects/alternative support/answerability.
The remaining real-source semantic controls, full component path, partial/multi-hop/
history samples and representative Development expansion need actual validation;
passing software tests cannot supply that missing evidence.

Formal E1-B/E2 needs a new exact candidate/data/model/account/budget/deadline/
workload manifest and separate execution approval, plus independent source-cluster
custody before confirmation. This task stops here pending Human Review. No
Benchmark quality certification, improved RAG performance, Agent grade or
automatic paid/provider execution is claimed.
