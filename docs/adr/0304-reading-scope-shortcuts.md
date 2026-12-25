# Restore an explicit set of immutable versions

Status — opt-in reading workspace

## Decision

Users often switch between a pair of reports, a group of proposals and a single source. Restoring a set only changes the next selection. The server still checks workspace, knowledge base, version readiness, immutable content and the latest thread head. An old selection cannot rewind the thread or reinstate a cleared topic.

Use complete groups of two to four distinct READY documents with the same registered kind. Their ordering controls A/B labels and never implies chronology. Omit ambiguous versions, unregistered metadata and groups that would require truncation. History can offer the exact ordered selection of a previous turn in this thread if every version remains available. The UI retains the current question and does not submit it. Selection and submission remain separate.

[Onyx search filters](https://github.com/onyx-dot-app/onyx/blob/main/backend/onyx/context/search/pipeline.py) and its [filter contract](https://github.com/onyx-dot-app/onyx/blob/main/backend/onyx/document_index/FILTER_SEMANTICS.md) informed the separation of suggested scope and enforced scope. Inferring the user's intended subset from document names, reusing a historical answer as current state and dropping missing sources from a comparison were rejected.

## Compatibility

Expose available version IDs on history summaries. Older clients can ignore this field. Freeze the original prose locator fields for the clause-1 digest. Adding a nullable cell coordinate to a transport model previously invalidated otherwise identical reviewed notes. A grid locator cannot form a prose key. Future changes to locator semantics require an explicit format version. No database migration or key rewrite is needed. Roll back the UI shortcuts separately from the digest fix.

Tests cover old hashes, verified notes after reopening, mixed availability, stale scope, ordering and manual selection.
