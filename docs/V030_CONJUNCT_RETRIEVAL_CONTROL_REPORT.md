# Opt-in conjunct grouping: actual local retrieval controls

Status: DEVELOPMENT_PARTIAL / FRESH_GENERATION_NOT_YET_RUN / RELEASE_NO_GO.
Product implementation follows ADR 0070; route-only interpretation follows ADR
0071. Neither feature is enabled by default.

The original frozen second cohort's actual RTT context contained only a second
list condition. Its first condition ending `and` and its colon introducer had been
rejected by the terminal-punctuation heuristic. Original spans and the failed
answer remain immutable in the verified `review-dev-07` pack.

The new grouping option preserves the full ordered parent membership, joins only
literal adjacent `and`/`or` bullet conditions and the directly adjacent colon
introducer, and keeps the existing whole-group limits. Stable unchanged memberships
keep their original unit IDs and tie breaks. Original child identities, immutable
Evidence/Span IDs, quotes, offsets and source versions are unchanged.

The first isolated real local control restored and verified the scoped READY
source and 516 Qdrant children but failed before either comparison arm completed.
The control helper passed string version IDs where the existing `capture` caller
requires UUID identities. This was a local probe defect; the production adapter
already passes UUIDs. Read-only follow-up verified removal of its owned database
and index; the failure was not rewritten. The corrected control used the same
actual question, prior routes, source version and model identities in both arms.

For the RTT question, new selection includes a direct alternative rule that an
ACK SHOULD NOT update RTT estimates when it does not newly acknowledge the largest
acknowledged packet, as well as the complete conjunction to use the lesser of ACK
delay/max_ack_delay after handshake confirmation and not subtract below min_rtt.
The original five-atom introducer/list witness itself is still not selected.
One cannot require that exact reference range as the only valid semantic support.
The candidate selected 26 spans, five actual anchors, 2029 seed characters, 549
seed token proxy, 3190 serialized characters and 1286 final token proxy. The fixed
six-unit and all byte/atom/token budgets remained unchanged. No answer was generated.

The broader actual control restored eight READY sources/7546 verified children
and executed both arms for all 32 navigation-bearing turns from the prior second
cohort. It reused those actual route choices only to isolate the grouping factor;
it is not a fresh Interpreter E2E or independent Test.

| Actual local controls | Result |
|---|---:|
| Planned actual turn pairs | 32 |
| Retrieval attempts | 64 |
| Completed retrieval attempts | 63 |
| Failed attempts retained | 1 |
| Completed pairs with identical selected span membership | 30 |
| Completed pairs with changed membership | 1 (RTT) |
| Incomplete pair | TCP simultaneous open |

The candidate TCP simultaneous-open attempt timed out during Pack token counting
inside the existing bounded projection deadline. Its safe stack locations are
retained. Root cause beyond that observed stage is NOT_DETERMINED; it was not
automatically retried or hidden in a success denominator.

After all retrievals finished, reference-range scoring examined only actual target
questions, excluding prefix turns. Among 27 paired completed target tasks, exact
provisional reference ranges changed from 42/93 to 44/93 and reference necessary-
group aspects from 37/78 to 38/78. Only RTT changed these counts. All failed and
missing observations remain separate. These counts are not semantic task coverage,
Human scores or proof that an answer was generated correctly. Source references
and Gold were used only after execution for this diagnostic; they did not enter
retrieval selection. The prior explicit MQTT margin derivative remains unchanged.

Both controls removed only their owned UUID databases and indexes after capture.
The broad control left root services available for subsequent finite engineering
checks. Across a later reconnect Docker/model services were absent; cause remains
NOT_DETERMINED. Exact root-owned resources were revalidated and restarted while
39 historical containers remained stopped. A separate startup-helper attempt used
the wrong expected E5 name, then cleaned its matched processes and containers; it
is preserved. The corrected startup checks the repository's complete pinned
`intfloat/multilingual-e5-small` identity. No Provider request was made in these
recovery or retrieval controls, and no old paid request was resent.

The new route-only v10 schema removes redundant search vocabulary from the wire,
keeps all intent/history/scope guards and retains original-question fallback.
Ninety-nine combined contract tests pass, including closed extra-field rejection,
route bounds, original literal identity and unchanged strict v9 behavior. Real v10
format adherence, fresh retrieval and answer-generation effectiveness remain
unverified until separately frozen actual runs are captured under the same grant.

The evidence supports keeping conjunct grouping as an explicit candidate and
proceeding with bounded fresh Development checks. It does not resolve broader
advisory-route exclusions, literal table/metadata loss, Agent generated-ID failures,
multi-turn provenance errors or all semantic answer errors. Preserve these open
causes instead of attributing every failure to one mechanism. Human submissions
remain zero, independent Test has no authorized isolated entry, Gate A's original
28/33 then 32/33 pair still fails, and publication remains unauthorized.
