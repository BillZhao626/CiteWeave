# ADR 0141: Resolve an explicit RFC number after a series identifier

Status is a default-off development candidate.

The published HTTP/3 bibliography gives the HTTP semantics title, then a
Standards Track series number, then the explicit RFC number. The previous
literal grammar expected the RFC number immediately after the title and left
both linked HTTP semantics sections unresolved in a real public-RFC run.

The optional `structural_navigation_bibliography_series` setting accepts one
explicit numeric STD, BCP or FYI qualifier between the quoted title and RFC
number. The series identifier supplies no target or version authority. A
unique entry, consistent DOI when present, exact title and RFC frontmatter,
authorized immutable version and verified published section are still
required for any read. The one-hop rule, complete-subtree atomicity and all
read, character, token and time bounds continue to apply.

The dependency envelope carries a separate profile identity on both admitted
and refused reads. Durable proof verification replays the recorded grammar.
Disabling the setting restores the original acquisition profile. There is no
schema, API, evidence-offset, source-permission or historical receipt
migration.

Exact read-only replay verified eight original omission receipts. The new
grammar resolved two additional references to the authorized RFC 9110 in the
push task. The whole expansion then exceeded the existing three-reference
bound. There was no changed generation context in any of these eight runs.
The evidence supports the identity fix and the need for separate relevance
and capacity work. No new answer result or broader adoption follows from
this replay.
