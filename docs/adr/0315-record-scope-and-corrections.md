# 0315 · Keep the question when a reader corrects the record

## Observed problem

After a user specified a meeting number, the general reader looked for it in
body text, missed the topic and then mixed two incompatible schedules. A
first change could bind the right file, but “switch to the other one” still
returned a broad summary. Neither a larger list of excerpts nor remembering
the previous close time would fix the choice of evidence.

## Decision

Keep the checked set, the effective file and the user's question separate.
ADR 0310 still governs explicit file names and visible letters. On the
ordinary route, a request for a numbered record can consult the opening
titles of the checked versions. This requires the verified canonical blobs
and applicable native hierarchy. Decode only the first block for this
lookup. Do not run passage selection against excluded documents.

* Require a common series and one distinct number per eligible opening
  title. Check unit, explicit subject and document type. Treat an unknown
  or conflicting choice as an unresolved scope until a new selection.
  Position in the UI does not establish the number. Do not assign a series
  from the upload name or an arbitrary occurrence in the body.
* Preserve the user's exact request. A named selection can carry the
  remaining task in the turn. Explicit source corrections without a new
  task can repeat the preceding standalone question from the same checked
  set and head. Start topic matching anew. Never copy an answer, amount,
  cell coordinate or previous authority into a different file.
* The interface exposes the chosen title as a citation and the reused
  question as a link. Require a new original reference to position zero,
  with a matching title and number. Every reopen checks the version,
  digest, member spans and returned text. An earlier incomplete record
  need not have the new information.

Rejected alternatives include always searching every checked document,
interpreting “first meeting” as “first checkbox”, and reusing an answer
from the previously selected file. Ordinary speech outside the supported
patterns can still need a file letter or explicit wording. Long titles,
drafts, missing identifiers, mixed series and ambiguous numbers can block
selection. Matching a title does not establish the validity of its contents.

## Compatibility

Additive optional fields on the existing reading payload. No SQL migration
or index rebuild. A previous reader may reject newer payloads and must not
overwrite them. Keep the current reader for existing receipts or restore a
tested pre-upgrade backup to a separate instance. No change to the
conversation runtime, model authorization, document ingestion or acceptance.
