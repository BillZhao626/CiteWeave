# Git, configuration and reproducible diagnostics

2026-12-15. Origin was verified as
[`BillZhao626/CiteWeave`](https://github.com/BillZhao626/CiteWeave), public,
default branch `main`. Existing `gh` authentication was usable; the GitHub plugin
was not connected. No permissions, visibility, branch protection or release settings
were changed. Source synchronization uses the authenticated Git CLI.

## Revision map

| Asset | Verified point | Meaning |
|---|---|---|
| Last published tag | `v0.2.0`, `5885d6323c459e5b91f81bf5f90c5ca46197d0c8` | Formal published version; unchanged |
| Remote `main` | `9846007dc8fb77715f18ded05e5fd8357e22c108` | Default remote branch; unchanged |
| Local `main` | `80796e56d98631071ce87333339a13e3cbf40067` | Different local pointer; no checkout/reset/fast-forward performed |
| Early Memory study | `codex/memory-context-20261209`, `875fb7b06cc93dc394464560185c540c7e1536d5` | Historical lexical study, inherited by later work; not a current adoption decision |
| Existing engineering / combined baseline | `fa8949cf806e33bdf2461107fd8c8a41f3a2bae0` | State lifecycle, source corridors and publication work used in M1 |
| Sentence/publication recovery | `477277e` | Preserved before M1 closure; no broad new adoption |
| M1 closure | `codex/cw01-context-20261213`, `bb90e6c13655819c8e533f3522f4d0ef05084a1c` | HOLD; remote matched exactly |
| R1 closure | `codex/r1-retrieval-20261213`, `2e7f465a1dd3f1cc583fda367b327b7ff9ffe71b` | HOLD; remote matched exactly; includes `d2daf5f` publication adapter repair |
| This preparation | `codex/research-prep-20261215`, based on R1 | Diagnostics, sources, experiment specification and handover only; final exact SHA is in private `git-final.json` and the remote branch |

The inheritance is early Memory/checkpoint → combined product baseline → sentence
recovery → M1 → R1 → this preparation. These are Git ancestors and configuration
choices, not a claim that every research option was enabled together.

The original checkout's eleven dirty files were hashed before work and protected.
Eight match R1 after line-ending normalization. The divergent UI and PG-test
versions were already saved in ancestor checkpoint `6c879f9` and subsequently
changed by `a973fd1` / `b0f4607`; the old dirty handoff is preserved separately.
Do not overwrite those files or cherry-pick their older content over newer code.

Retain M1/R1 closure branches and this research branch. Older November component,
backup, CI-fixture and early Memory branches can be marked historical in an index
after confirming ancestry, source/provenance and recovery needs. This is archival
advice only: no historical branch was deleted or renamed.

## Stable defaults versus explicit research configurations

| Layer | Stable / no-authorization behavior | Retained opt-in research |
|---|---|---|
| Conversation execution | Closed without a matching server-side finite authorization; a Key alone is insufficient | Historical launchers are sealed; do not resume them |
| History recall | Runtime policy default `current-v1` | `lexical-v1` remains a bounded scoped candidate, not general weighted memory |
| Interpreter context | `legacy-v1` | `decision-first-v1`: M1 HOLD |
| State roles | Production settings retain their existing defaults | `combined` study uses lifecycle/replacement and `exclusive-return-v2` with all existing guards |
| Retrieval | Production rerank pool 20 and existing bounded evidence rules | Explicit research composition uses pool 60; sentence and ranked-paragraph switches remain false by default |
| Ranked paragraph capacity | `structural_ranked_paragraph_admissions=2` | Optional 3; failed frozen cohort is retained, not adopted |
| Acceptance | Source/scope/identity/transaction guards remain | Existing `d2daf5f` distinguishes original seeds from derived anchors; it does not certify semantics |

Check [settings](../src/citeweave/settings.py),
[runtime policy](../src/citeweave/conversation_runtime.py),
[explicit composition](../src/citeweave/local_research.py) and
[historical combined configuration](../benchmarks/product_candidate.py).
Do not infer active behavior merely from a branch name or `READY` source row.

## Local inputs and safety

Exact machine paths and hashes belong in the Git-ignored
`.runtime/research-prep-20261215/asset-index.json`, not public configuration.
R1 raw assets and the source checkpoint are on the D-drive authority. Current
inspection also found M1 closure/original L01 raw directories still in the older
Memory worktree on C; they are referenced in place, not silently relocated or copied.
The new worktree's runtime link points to the existing D-drive runtime directory.

The original review packages supply full questions, actual answers, contexts,
tool/provider traces, missing assessments and portable exports. This preparation
adds no Owner-facing HTML and does not repackage those histories.

Private receipt index:

| Receipt | What it establishes |
|---|---|
| `preservation-before.json`, `preservation-after.json` | Original dirty bytes, selected sealed accounting files and base heads |
| `offline-05/diagnosis.json`, `input-manifest.json` | Actual stage presence, raw request/output references, four terminal proofs, archive-limited Oracles |
| `state-final/replay.json` | Seven actual state declarations and sealed-correct-declaration Oracle |
| `source-restore/restore.json` | Existing source dump hash and ownership of one temporary restore; no new dump |
| `services-final/services.json` | Real read-only PG adapter control, seven exact Packs, PG-source Oracles and missing Qdrant contents |
| `checks.json`, check logs | Current check outcomes, warnings and skipped/not-selected tests |
| `git-final.json`, publication scan | Explicit new source allowlist and verified remote SHA |

Setup failures are preserved in earlier numbered diagnostic directories. The first
service attempts failed because Docker was off / ports were stale / the campaign
DB had disappeared. Later helper errors (null outcome/state, wrong environment
import and a diagnostic atom access) are not answer-quality observations. The
successful current receipts above supersede only the helper verification, not old
product outcomes.

## Safe replay commands

Run from the research checkout with Python 3.12 and the pinned dependencies. Use
existing private paths from the asset index; do not pass credentials on a command
line or start `cw01_closure.py`, `r1_retrieval.py` or a product campaign launcher.

```powershell
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
# Resolve these from the existing private asset index, without printing credentials.
$r1Assets = '<existing R1 runtime directory>'
$memoryRuntime = '<existing Memory worktree runtime directory>'
$bgeTokenizer = '<cached pinned BGE tokenizer.json>'
$newReceipt = '<fresh Git-ignored .runtime directory>'

python -X utf8 -m benchmarks.research_diagnosis `
  --r1-root $r1Assets --memory-root $memoryRuntime `
  --bge-tokenizer $bgeTokenizer --out "$newReceipt/offline"
python -X utf8 -m benchmarks.research_state_replay `
  --memory-root $memoryRuntime --out "$newReceipt/state"
```

Both commands read original receipts without a provider. Existing output paths
are rejected so a prior readout cannot be silently overwritten.

For the read-only PG check, verify the two recorded container IDs/images and their
**current** loopback ports before use. Restarting a container assigned dynamic
ports 59144/59145 to different ports in this preparation. The private
`current-ports.json` binds each current port to the original container ID; it does
not edit the sealed configuration.

```powershell
python -X utf8 -m benchmarks.research_restore_sources `
  --r1-root $r1Assets --service-ports '<verified current ports JSON>' `
  --checkpoint '<existing source checkpoint directory>' --out "$newReceipt/source"
python -X utf8 -m benchmarks.research_services_probe `
  --r1-root $r1Assets --service-ports '<verified current ports JSON>' `
  --source-restore "$newReceipt/source/restore.json" `
  --bge-tokenizer $bgeTokenizer --diagnosis "$newReceipt/offline/diagnosis.json" `
  --out "$newReceipt/services"
# After inspection, remove only this helper's exact marker-bound temporary DB:
python -X utf8 -m benchmarks.research_restore_sources `
  --r1-root $r1Assets --service-ports '<verified current ports JSON>' `
  --drop-restored "$newReceipt/source/restore.json"
```

The restore checks the existing dump hash, creates an owned temporary database,
and never exports another dump. The probe uses `SET TRANSACTION READ ONLY`;
its new validation result is not a business Acceptance. The older snapshot has
158 Acceptances and does not contain all later M1/R1 Run rows.

Qdrant contents were lost from the temporary index container. Before a future real
retrieval experiment, restore the four **existing** PG-published index identities
from retained authorized data and verify contents/counts before switching aliases.
The historical R1 `environment-index-restoration.json` and existing recovery script
specify 46/115/38/176 points. That rebuild was **not run in this preparation**;
do not score a missing collection as a retrieval failure or enable a new model grant
to work around it. No new index version or retrieval infrastructure is proposed.

## Checks and publication boundary

```powershell
python -X utf8 scripts/check_release.py
python -m mypy
python -X utf8 -m pytest -q tests/test_research_diagnosis.py
```

The release checker is provider-free and checks backend lint/format/offline tests,
generated API contract, frontend tests/lint/typecheck/build. Dedicated PG tests use
fresh test databases and authored sources/generators; their passes are engineering
evidence. The real sealed native text is used only in the separate read-only
Acceptance control above.

Only explicitly allowlisted source, tests and explanatory documents from this
preparation are committed/pushed to the non-default research branch. No API Keys,
private configuration, raw model response, DB, ledger, access code, restricted
document, model or runtime directory is included. Existing M1/R1 remote source
heads already matched and were not rewritten. No pull request, tag, formal release,
auto-merge or main update is part of this handover.
