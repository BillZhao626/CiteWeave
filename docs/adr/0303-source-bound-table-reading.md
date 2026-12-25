# 0303. Bind a table value to its row, heading and original version

**Decision** • The document desk can look up cells in one simple spreadsheet or Word table. This is a local extractive path. It does not change the normal retrieval budget, Writer, model settings, working memory, or publication of conversations.

## Problem and influences

The native parser retained every literal of a small spreadsheet. Prose ranking correctly excluded isolated cells, so once upload succeeded the user still had no answer. A numeric cell without a heading and subject is insufficient. The [LlamaIndex element parser](https://github.com/run-llama/llama_index/blob/main/llama-index-core/llama_index/core/node_parser/relational/base_element.py) separates tables and narrative nodes and can link generated summaries to table objects. [TAPAS](https://aclanthology.org/2020.acl-main.398/) treats cell selection and aggregation as distinct operations. We use physical cell selection here. We do not summarize a sheet into free text, train a table model, calculate aggregates, or run spreadsheet expressions.

## Flow

1. The existing upload and publication transaction supplies approved native blocks, immutable locators and version hashes. On read, verify current authorization, stored bytes, published tree and parts. Join the Word body once for numbering and table geometry. Read sheet visibility and basic unscaled numeric formats through the bounded package adapter. Ignore hidden cells, caches and formulas. A sheet with ambiguous geometry may be unavailable even if some values could be read in isolation.
2. Require distinct text headings and a unique key in the first column. Retain original coordinate numbers, including holes. Reject ambiguous row identities, repeated headings, inferred PDF columns and complex Word grids. A lexical match against the first column uses the longest nonoverlapping names. Preserve multiple matching fields when their units or words overlap. A display is limited to 20 rows and 10 columns. Search precedes that limit and an over-limit explicit selection requests narrowing.
3. A short follow-up reuses the previous selected row coordinates only in the same explicit version scope. A correction selects anew. An explicit return consults the authorized thread and its most recent non-clarification in that exact scope. A clear fences older selections. Unavailable calculations and unbound objects do not produce speculative values.
4. Store a grid of reference labels and coordinates. Source text remains in the authoritative blocks. A missing or unverifiable cell has no reference. It is never filled with zero. Check header and key roles, row and column alignment, version ownership, exact span membership and hashes before the atomic insert. Recheck on reopen. Answer and source are rendered from those same identities. Adjacent cells are for inspection only.

## Compatibility and tests

The schema extension is additive to document-brief-1. Old JSON is verified against its original digest before defaults are applied. No database migration, index rewrite, provider, or data export is needed. Older readers that reject unknown fields cannot open records written with the expanded schema. Keep the corresponding reader with its journal. Disabling the new dispatch while retaining the decoder preserves prior reads. See [unit controls](../../tests/test_reading_tables.py) and [real-service checks](../../tests/test_reading_integration.py). The fixtures are original synthetic examples, not independent generalization evidence.

## Reading the original

A fixed band of thirteen neighboring blocks cut the beginnings off real rows. The grid reader verifies the selected frame before paging. It includes its heading row and first column, then up to five data rows with up to seven nearby columns. The 48-slot bound applies to a page. Missing values stay unavailable. Earlier or later pages use only authenticated rows in the original frame. Copying a selected value includes the row, heading, stored value, original location and file version.
