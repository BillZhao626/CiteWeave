# v0.3.0 storage recovery and lean answer review

Status (2026-10-20, original storage/lean03 receipt below): storage cleanup verified; compact Development review delivered;
Goal ACTIVE, release NO_GO. Same objective, grant and quality gates. Human submissions
remain zero/HUMAN_PENDING; independent Test NOT_RUN. No new paid calls in this work.

Checkpoint24 continuation: the current compact default ZIP is28,671,517 bytes,
SHA256 `02073c25fe37e1a4e14887f02ddee2224a12b543b2e6fd02d85b392852adb5ce`,
in `lean-quality-review-05/`, with145 planned positions/346 selected actual calls.
New paired runs and their cost/quality limits are in
`V030_CLARIFICATION_RECOVERY_REPORT.md`; the older111/131 deliveries remain intact.
The original31.142764544GB observed cleanup-window gain is unchanged. A timestamp
erratum in `storage-recovery-20261020-03/storage-final-report-r2.md` separates the
dated73.018GB after-audit free reading from later volume readings; the older raw
snapshot's untimed62.801GB is not a current reading. Original receipts are preserved.
One new unverified intermediate ZIP was independently proved byte-recoverable
from the final authority plus188,352 bytes of delta/metadata, then precisely
removed under the existing storage authorization. That later observed D gain is
28,672,000 bytes, recorded separately rather than folded into the original audit.

## Verified storage recovery

The initial `.runtime/evaluation` audit found 148,386 paths, 127,809,067,108 logical
bytes and 109,916,124,736 allocated bytes after native NTFS file identity deduplication.
Two paths share one 535,732,224-byte allocation. Compression and actual hardlink counts
were recorded per file; neither compression nor link layout was changed.

Two batches removed only 15 verified redundant extraction directories (48,641 files).
Every preserved ZIP member passed CRC and SHA; extracted contents matched retained
original members, including unchanged Human CSVs. One failed partial Markdown matched
the exact prefix of its complete archive member. Plans, hashes, recovery maps, reference
checks and per-file results were saved before exact-path PowerShell removal. No recursive
delete, Docker action, original Run/Provider/Trace/Gold/Human/Owner/grant/Git deletion,
or recovery-snapshot deletion occurred. Three currently open original review folders
were explicitly retained unchanged.

|Measurement|Bytes|
|---|---:|
|First cleanup window: observed D free-space increase|22,940,545,024|
|Second cleanup window: observed D free-space increase|8,202,219,520|
|Sum of observed cleanup-window increases|31,142,764,544|
|Verified removed NTFS allocations|31,223,305,664|
|Fresh after-audit allocation, including its own audit metadata|79,629,408,600|
|D free at fresh after-audit|73,018,335,232|
|C free at fresh after-audit|10,100,899,840|

Volume activity and newly generated audit/compact artifacts explain why allocation,
endpoint changes and summed cleanup windows differ; no external volume gain is claimed.
File allocation excludes directory/MFT overhead. All 99,745 initial surviving files
retained size/mtime; all 14 retained archive byte hashes and 15 in-memory recovery
samples passed. This is not a new bytewise hash of all surviving original raw data.
The budget journal byte hash was unchanged across both cleanup operations.

Largest retained directories include historical `e5b/rc-20261012` (9.377 GB), original
`review-dev-07` (5.001 GB), the initial review10 draft (4.391 GB), and three protected
open review folders (about 4.10 GB each). They contain delivered/versioned review or
execution/recovery assets; no proof established that each was a disposable copy.
The complete retained-directory table and reasons are in the ignored storage report.
Working-space floors remain D >=20 GiB and C >=8 GiB.

Local audit authority: `.runtime/evaluation/release-quality-20261017/`
`storage-recovery-20261020-02/` (first batch and `batch02/`) and
`storage-recovery-20261020-03/` (fresh native after-audit and final report).
The initial zero-file-ID audit was explicitly superseded before any deletion.

## Compact review delivery

One default deliverable is now `CiteWeave_v030_Quality_Review.zip`, 25,842,520 bytes,
SHA256 `532e2c84e8d8973d107cb5297faab5afbbb8981717715fd81a5134caf021e6fa`.
Local location: `.runtime/evaluation/release-quality-20261017/lean-quality-review-03/`.
It covers all 111 selected real positions in six separate cohorts: original 33 twice,
develop12 four, paired Prompt13 four twice, and current control14 33. It preserves
272 selected real Provider calls, not all 451 completed campaign calls. No best-answer
stitching, Gold replacement, state rewriting, Human signing or independent Test occurred.

The package has readable question/answer/aspect review Markdown, deduplicated original
quotes with source/version/page/offset identities, separate Gold, captured model inputs,
raw accepted/rejected model text, Agent events/tools, costs, task and line AI reasons,
435 editable task/aspect Human draft rows, version/configuration identities and manifests.
Content-addressed objects/texts reconstruct captured data losslessly; the stdlib ZIP
entry point reads selected contexts without extraction or a service. Its CSV bridge
checks source hashes and immutable identities before making fresh original-receipt
CSV copies. It never imports a Human result or fills reviewer/time automatically.

Full PDFs/geometry, PG dumps, raw wire and full intermediate retrieval observations
remain in local hash-bound authority. They are explicitly NOT_INCLUDED; packet candidate
identity summaries are not represented as full observations. Historical portable_file
references still locate the original authority, not new ZIP members. Formal critical
roles/support/severity still require actual Human assessment beyond the shorter draft.

Verification passed all 51 member CRC/SHA identities, all 111 actual states/answers,
captured inputs and separate Gold, all 288 Agent events, all 754 actual line bindings,
1,967 own-line bound citations and AI history. Offline reader checks covered all 111
IDs and 12 actual answer/input/raw-output views; blank CSV merge preserved original
row values and wrong-version drafts were rejected. No complete extraction was created.
Configured-secret scanning passed with explicitly limited known-value coverage.
Windows newline translation initially invalidated derived Markdown offsets; the export
was corrected and the complete verification rerun. Original outputs were never changed.

The default policy is one compact ZIP, target <100 MB and strictly <512 MB. Use existing
Delta Pack records and validators, content addressing and streaming checks. Do not
default to full HTML/duplicate geometry/giant Markdown/JSON or persistent extracted
copies. Any explicitly requested Owner HTML still needs matching receipt formats.

## Actual answer-quality baseline and next repair

All 111 task/aspect AI reviews and all 754 nonempty actual line shadows are complete.
Current control14 contributes 210 lines: 133 KEY, 18 ANCILLARY, 41 STRUCTURAL and 18
SCOPED_REFUSAL. KEY support is 84 SUPPORTED /22 PARTIAL /23 MISSING_CITATION /
4 UNSUPPORTED. Uncited KEY lines remain in the denominator. Four explicit current AI
scope corrections retain old entries and previous hashes. These are nonblind compound
line proxies, not calibrated atomic critical-support scores or formal Human grades.

Current runtime remains 26 ACCEPTED +4 COMPLETED +1 UNKNOWN +2 BLOCKED =30/33;
task AI 11 PASS /13 PARTIAL /7 FAIL /2 UNSURE; aspects 64 PASS /8 PARTIAL /15 FAIL /
9 UNSURE, including unchanged D3 unscorable direction mismatch. Human/Test gates remain
pending and runtime fails. There is no newly proven product answer-quality improvement.

Existing failures distinguish missing evidence, seen-but-misapplied rules and execution
contracts. GOAWAY applies an OR exception incorrectly despite full cited rules; MQTT
quota reverses a missing-parent list condition; stream-limit roles/arithmetic conflict;
one post-auth sentence says the opposite of MUST NOT. Agent persistent-congestion final
packing drops earlier observed rules. FinalSize extra Interpreter fields and TCP history
origin conflicts retain their actual UNKNOWN/BLOCKED states.

The opt-in bounded-v4 Agent candidate preserves every baseline observed row and admits
only strict supersets within unchanged full-request bounds. Fifteen frozen request
normalized-JSON identities and original wire hashes were separately verified; JSONB
key ordering means this is not bytewise wire reconstruction. Fourteen candidate bodies
remain unchanged and one retains 23 rows while adding observed rows (64 total) in 27,068
conservative bytes. This is NOT_SENT and no answer benefit; defaults remain unchanged.
Gates26: all nine pass, 1,858 offline tests and 74 frontend tests; 495 excluded (including
two protected readers), two existing dependency warnings. Next is a predeclared frozen
four-Agent v3/v4 real comparison using the same campaign grant, plus minimal condition/
role/claim binding repairs guided by final answer correctness and regressions.

Campaign totals remain 151 logical /391 generation /90 Judge /451 COMPLETE /
30 KNOWN_NOT_SENT, 39 historical pilots; reserved 37.887342 CNY, invoice UNAVAILABLE.
No Goal, grant, Gold, Owner decision, historical result, protected Test boundary or GO
threshold was changed. The current candidate is not eligible for v0.3.0 publication.
