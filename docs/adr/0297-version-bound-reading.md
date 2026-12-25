# ADR 0297 · Version-bound reading alongside conversational QA

Status: Local development. Accepted for the isolated reader experiment only.

## Why

People compare two editions, follow a meeting topic or check what a company actually proposed. A nearest-neighbour search can find the topic with no way to tell whether another source was represented. A user may also have permission to read a document locally without permission to send it to an external model.

## Decision

Offer an explicit reading route inside a knowledge workspace. The caller selects one to four immutable versions. The normal conversation and Agent keep their existing authorization, budgets, publication rules and memory.

* A transaction verifies the workspace, the knowledge base, the published index and the canonical and structure identities. Read every eligible text block in document order. Segment by authored topic and declaration. Take a bounded, diverse set of passages per document. Keep statements by different authors and of different strength separate. Show gaps and offer original context.
* A turn includes its exact question, ordered scope and topic origin. Each point binds actual body spans and their heading or condition anchors in one version. The journal stores locators and derived text. It never acts as a second source of original quotes. The API resolves full spans against PostgreSQL, identity checks the canonical text and reloads the reading window under the caller's current permissions.
* Commit only after a fresh binding check. A request key is unique within the workspace. The expected head and a unique successor prevent two tabs committing diverging follow-ups. A stale window can read previous turns. It must open the latest answer to continue. Reading focus does not mutate conversational preferences.
* The local model experiment is separate. An exact physical citation alone cannot approve a paraphrase. Do not serve generated drafts as accepted conversation messages. No outbound model fallback, provider or generation service is required for extraction.

## Alternatives and costs

Whole-document generation per question would repeatedly process restricted source text. A shared global top-k loses short competing sources and detached qualifiers. Recursive summaries can lose the identity of the clause that changed. The selected projection costs a linear scan of each chosen file. It provides a reading guide, with gaps for formulas, images, complex tables, unusual headings and implicit conclusions. It cannot prove adoption, absence or technical truth.

## Storage and rollback

Alembic 0024 adds only the append-only reading journal and its indexes. Existing conversations and evidence offsets are unchanged. The old app can ignore the new table. Downgrade refuses to discard a populated journal. Restore the previous application with data preserved or export and migrate the journal explicitly before a schema rollback. Never upload the development sources, private notes, model weights, or session receipts.
