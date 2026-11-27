# ADR 0139: Coordinated clauses across PDF page breaks

Status is a default-off development candidate.

## Observed failure

A real answer about a partial HTTP/3 response omitted the governing rule. The
published section and its atoms were present in the authorized retrieval read.
The layout grouped the rule with the start of the next sentence on the same
line. That sentence ended the page with a dangling conjunction. Its next term
began the following page in uppercase. The existing lowercase continuation
heuristic rejected the bridge, so whole-unit admission then discarded the
unfinished group before reranking. No target rule was available to generation.

## Decision

The explicit `structural_navigation_coordinated_page_breaks` setting lets the
normal navigation evidence path also consider an uppercase word followed by
lowercase prose after a literal final “and” or “or”. Both lines must be near
their respective page edges. The existing adjacent-page, shared published
parent, intervening atom, group size and punctuation checks still apply. The
original footer and all other included atoms retain their original positions
and quote bytes. A real published child must still intersect a derived unit.
The retrieval ranks eligible units through the existing reranker and context
selector. Eligibility alone does not require admission to the context.

The Pack records a separate research decision. Acceptance still requires the
same immutable snapshot, authorized source, valid atomic citations and published
child lineage. No schema, API type, source offset, scope, token budget or
released profile changes. Disable the setting to restore the prior behavior.

Allowing any capitalized paragraph start would make headings and independent
paragraphs eligible for accidental joins. Admitting the unfinished group as-is
would also retain a dangling sentence in the context. Full-section expansion
would admit additional material without addressing the missing physical
boundary. The narrower rule remains a layout heuristic. Qualification requires
checking actual final context, semantic completeness and prior correct cases.

In a fixed-route replay through the product retrieval adapter, the prior Pack
was reproduced on five RFC development questions. On the target question,
the three previously missing atoms entered the Pack and all five atoms of the
previously visible required rule stayed. The full Pack exchanged twelve atoms
for thirteen and increased from 2,134 to 2,146 BGE proxy tokens. The other four
prompt contexts were byte-identical across settings. The replay used actual
PostgreSQL source, Qdrant snapshots and the pinned local models, with generation
disabled.
