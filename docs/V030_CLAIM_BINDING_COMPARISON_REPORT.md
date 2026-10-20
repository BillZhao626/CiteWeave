# v0.3.0 claim-binding control: rejected for promotion

Status (2026-10-20): controlled comparison complete; candidate REJECTED for promotion,
defaults unchanged; Goal ACTIVE / release NO_GO. Frozen HEAD `7a94559`, 430 source/prompt
files unchanged throughout both arms. No independent Test or Human submission.

The six original Development RAG singles ran with fresh Interpreters, navigation-v7,
relevance-v10, the same corpus/model/limits and groups-v1 citation presentation. Only
the answer-prompt choice differed by arm. All 12 positions were ACCEPTED; all 24 actual
Provider calls completed with no retry, new transport UNKNOWN, Judge or Agent pilot.
The opt-in range-v2 presentation was deliberately excluded from both arms.

|Actual case|Semantic-v1 task AI|Claim-binding-v1 task AI|Observed result|
|---|---|---|---|
|GOAWAY retry|PARTIAL|PASS|Identical actual generation user input/Pack; candidate applies the known-never-applied OR exception to stream12.|
|MQTT quota|PARTIAL|PARTIAL|Candidate supplies reconnect initialization, but its upstream Pack gained that clause. Complete replenishment rule still missing.|
|Post-handshake auth|PASS|PASS|Both current answers preserve the prohibition; historical failure cannot replace the actual paired baseline.|
|HEAD content length|PASS|PASS|Required exception and malformed stream-error handling retained; actual Packs differ.|
|Migration|PARTIAL|PARTIAL|Baseline has contradictory Chinese MUST NOT wording; candidate loses the handshake-confirmation prerequisite entirely.|
|Message expiry|PASS|PARTIAL|Candidate loses the previously correct remaining-expiry update aspect and gives a scoped refusal.|

Both arms have 3 PASS /3 PARTIAL. Of 17 required aspects, baseline has 13 PASS /2 PARTIAL /
2 FAIL; candidate has 14 PASS /1 PARTIAL /2 FAIL. Two protected positive aspects are lost,
so the preregistered requirement of substantive improvement on at least two failure cases
with no positive regression is not met. A one-aspect net gain is insufficient.

All 78 actual nonempty lines received separate nonblind AI_PROVISIONAL own-line audits.
Baseline KEY27:17 SUPPORTED /6 PARTIAL /4 MISSING_CITATION; candidate KEY18:11 SUPPORTED /
3 PARTIAL /4 MISSING_CITATION. Factual headings count as KEY; uncited claims stay in the
denominator. Compound lines and different answer lengths prevent treating these ratios
as calibrated atomic critical-support scores. Human decisions remain HUMAN_PENDING.

## Causal attribution from actual source identities

Only GOAWAY has equal actual generation user input and EvidencePack. All other Packs
differ; their improvements/regressions cannot be attributed to the answer prompt alone.
Interpreter raw outputs and route observations differ even when validated intent is equal.

For migration, the two missing immutable handshake-prohibition atoms were actually
recalled and present in Q1/Q2 pools. Their complete unit was rejected with
`route_unit_pool_limit`: the first nine recalled children occupied all 20 offered
units; the relevant child ranked16. Both arms chose the initiating-migration node,
so absence of a topic route alone does not explain this loss. Earliest confirmed
loss is child-to-unit admission, before BGE, owned by `navigation_units.route_units`.

For message expiry, the exact update atoms survived Q1 recall, units, BGE (rank4)
and route interleave. Their unit's final reason is `unique_anchor_count_limit`.
Earliest confirmed loss is final Pack selection under six actual anchors; the other
two selected routes both emphasize Session Expiry. Ownership is question-aspect
routing and bounded EvidencePack selection. The generation did not see the missing
rule; neither Gold nor another run's cited text may supply it after the fact.

Continuation22 tested and rejected that child-fairness hypothesis: it did not recover
the migration unit. A subsequent whole-unit BM25 admission candidate also failed:
control19 completed all24 planned branches, with baseline12/12 versus candidate7/12
and a protected normative Session Expiry clause lost from a complete Pack. No paid
generation followed; all prototype product code was removed after hash-bound archival.
See V030_UNIT_ADMISSION_REJECTION_REPORT.md and ADR0082. The separate six-anchor/aspect
loss remains unresolved. Do not widen limits or keep iterating admission mechanisms.
Stop further answer-prompt variants without new causal evidence; retain semantic-v1.

## Actual costs and limits

|Both arms:12 actual calls each|Baseline|Candidate|
|---|---:|---:|
|Input tokens|93,357|92,082|
|Output tokens|3,956|4,150|
|Cache-hit input tokens|86,400|81,024|
|Cache-miss input tokens|6,957|11,058|
|Product estimate CNY|0.02450900|0.02927848|
|Captured official peak all-input-miss token upper CNY|0.218362|0.217364|

Product estimate rises about19.46%; peak token upper is approximately unchanged.
Cache/backend/order differ, backend revision is not pinnable, and neither number is an
invoice. Product runtime and full logical-record time are reported separately; the
latter includes source audits/snapshot work and is not model latency. No speed claim.

Campaign audit20:171 logical /424 generation /90 Judge /484 COMPLETE /
30 KNOWN_NOT_SENT /48 pilot, reserved40.276712 CNY; grant unchanged. Agent pilot48/48
remains exhausted: no targeted Agent restart or relabeling as final33. Pair15 candidate
had zero HTTP dispatches and is not a semantic quality comparison.

## Review and engineering delivery

Updated default compact `CiteWeave_v030_Quality_Review.zip` contains 131 actual positions,
305 selected actual calls, prior754 AI lines plus new78 RAG lines, 435 original and80
new separate draft units. New Agent positions have task/aspect AI only; exhaustive line
support is explicitly NOT_ASSESSED. All failed/rejected/no-final positions remain.
Full raw authority remains locally hash-bound and explicitly outside the package.

Archive:27,411,995 bytes, SHA256
`9fe5c9ec5c5a780658256d709fb7f74939381301438b188b068ecd70213a4218`,
ignored `lean-quality-review-04/`. All92 member CRC/SHA, unchanged prior111 data members,
all20 new actual inputs/outputs/tool observations/Gold identities, CSV blank identities
and offline131-ID/ten-view checks pass. No complete extraction or new HTML was created.
The earlier verified111 snapshot stays immutable. Configured known-secret scan passes
with its explicitly limited coverage. Formal Human0/TestNOT_RUN/NO_GO remain.

The range-v2 deterministic replay separately fixes the exact original malformed-range
presentation over42 actual visible labels into18 exact identities; it is not a new Run
or proof of semantic support/multi-turn recovery. Gates27 all nine pass:1,865 offline,
495 excluded (including two protected readers),74 frontend,two existing warnings.

After both arms' exit0 and successful owned-database cleanup receipts, Docker Desktop
and model processes were absent, cause NOT_DETERMINED. Desktop was started hidden;
engine29.1.3 and all41 retained containers STOPPED/27 volumes/historical39 exact were
then actually verified. No socket/credential/volume mutation was needed; model listener
is absent. Old env14 RUNNING/port assumptions are stale. Future live controls require
fresh identity/connection/model proof; no experiment was resent during recovery.
