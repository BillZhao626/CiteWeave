# ADR0064 — Observed continuation opportunity before finalization

Status: opt-in implementation; actual complete repaired final not verified.

The actual bounded-v1 and bounded-v2 CONNECT probes completed legally but searched
twice and stopped acquiring. The bounded forward reader was not invoked. In the
bounded-v2 trace, the stop signal was produced with tool_choice=auto and remaining
tools/decisions; the existing A13 protocol then began its final phase. This was not
a quote-validation retry or an application-enforced input stop. Prompt-only
checklists did not establish improved acquisition behavior.

There are multiple loss stages. Actual search Packs contain partial clauses, and
the byte-bounded working-set projection can additionally omit observed continuation
lines. For the actual CONNECT probe, the published governing clause has47 members;
the visible anchor ends in an unfinished line while its next published member is
not in the current model input. Native children have zero overlap: do not attribute
this failure to overlap handling. Its BGE identity is the actual multilingual
bge-reranker-v2-m3, not an assumed English-only reranker. The complete actual body,
raw tool results, omissions and source mapping remain separate evidence.

Add `bounded-v3` / `observed-continuation-opportunity-v1`, default off. Only before
an acquisition stop, with at least two decisions and one tool slot remaining, inspect
at most12 actually cited, currently visible anchors whose exact quote ends without
terminal punctuation. Validate current scope, READY capture, immutable published
artifact, child membership and the same parser-identified clause. If a following
member is not visible, suggest one existing bounded forward read of three children.
The heuristic is structural metadata, not proof of missing semantics or complete
answerability. It can miss gaps or suggest an unnecessary read.

The first owned replay obtained29 exact source rows, but its derived NOT_SENT
request still lost the complete governing clauses. This was a physical/budget
replay success, not a quality success. Existing search expression groups consumed
the selection allowance before the bounded read, and group costing repeatedly
charged identical shared source metadata. The revised guided candidate explicitly
uses `read-first-ordered-groups-v1`: admit whole actual bounded read receipts before
search expression groups, charge shared source metadata once per group, preserve
the actual read's row order, then fill with remaining observed material. Quotes,
labels, offsets and hard request/headroom budgets do not change. Oversized groups
are still unavailable as complete groups; there is no completeness guarantee.
Legacy profiles retain their original order and conservative cost behavior.

The next real bounded-v3 probe (develop-06, source0d4c57e) did read: four decisions,
six successful tools, including three reads. The first read contained48 rows with
the governing conditions. Nevertheless the final projected context retained only11
background rows and the answer withheld all four requested conclusions. The10155-byte
system prompt and increasing receipt metadata reduced the evidence selection allowance
below the whole read group's cost. Merely prioritizing a group does not ensure it fits.
Keep this actual regression, not an inferred success from the smaller29-row replay.

Version `agent-bounded-guidance-v2` consolidates the repeated prompt policies while
retaining untrusted-source, scope, conditional-premise, action/direction, finite-loop,
current-visibility, JSON, citation and exact-quote rules. No hard budget increases.
For the guided profile only, if full selected material exceeds the measured wire
bound, try `whole-read-groups-if-admitted-v1` at that allowance before reducing the
allowance: retain whole actual read groups and omit optional search fill. If no read
group fits, the existing partial selection remains available. This can omit useful
search evidence and still has no completeness guarantee. Selection and fallback
are explicit receipt fields and replayable. The independent closure verifier now
dispatches the actual read-first/fallback revisions; the original run is unchanged.
Replaying the actual48-row read with compact prompt alone still lost41 rows; retain
that failed attempt. With the measured fallback, all48 rows fit27762 conservative
bytes in a NOT_SENT request. Actual new model consumption remains required.

Offer this opportunity at most once. Native model calls still originate only in
real model proposals; the application does not fabricate an assistant/tool_call_id
or execute a hidden tool. Guidance is put in the trusted application budget before
normal request preparation/projection, so actual byte measurement and source
visibility remain auditable. The original stop signal stays raw, not user-visible.
A second stop can finalize normally; the loop remains four model decisions, six
tools,32000 conservative input bytes,2048 output tokens and the narrower root
eight-generation-per-task ceiling. Existing final validation is unchanged.

Alternatives rejected: raising loop/input ceilings; repeatedly prompting until a
desired result; using Gold or case-specific terms; treating a scope/version metadata
hint as answer evidence; automatic reads masquerading as native model tool calls.
The broader query/selection mechanism experiments remain exposed Development
diagnostics, not generalized semantic wins.

Migration impact: no durable schema, production defaults, registry or SourceVersion
semantics change. A separate prompt/tool policy identity binds the candidate. Old
probes/prompts/receipts stay immutable. Before fresh paid validation, test finite-loop
and scope controls plus a provider-free owned source replay that checks the suggested
anchor, actual read, precise source rows and derived NOT_SENT request budget. Final
quality still requires actual model consumption, full33x2, real Human and independent
Test under their existing access boundaries.

Actual compact-prompt probe develop-07 (source54c5afb):3requests/2searchesOK,
91actual visible evidence rows, AI_PROVISIONAL PARTIAL. Frames and mapping improved;
FIN half-close conditions and RST mapping remain incomplete. No read occurred, so
whole-read fallback was not exercised. The raw stop cites the unfinished FIN line
after its first12 distinct citations. Version1 capped all citations before checking
eligibility, allowing complete/background citations to consume the anchor budget.
Version2 filters actual visible nonterminal cited anchors first, then caps those at12;
the actual database lookup limit, single opportunity and finite loop are unchanged.
Controls cover long complete/unknown prefixes and the unchanged12 eligible-anchor
cap. This is a general selection-bound correction, not a Gold/case-term rule.
