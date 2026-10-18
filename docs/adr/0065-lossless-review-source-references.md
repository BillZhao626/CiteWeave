# ADR0065 — Lossless review source references and actual Agent visibility

Status: implemented for private Development review; formal Human/Test pending.

The existing HUMAN_REVIEW_DELTA_PACK repeats identical native glyph coordinates in
dense, BM25, RRF, BGE, Pack and context stages. In one actual record,4184 occurrences
refer to522 native evidence identities; coordinate JSON repeats36.8MB where unique
coordinates require4.46MB. Full repeated Markdown and whole-file ZIP/hash/browser
reads scale poorly for the required final two complete33-task executions.

Keep every actual input, raw answer, accepted answer, context, tool result, quote,
offset, version and planned status. Only native reading geometry is factored into
a canonical-SHA256 catalogue. Each occurrence retains source/version/Evidence ID,
quote/hash, block, exact offsets and physical PDF pages, plus a portable locator
reference. Complete coordinates remain inline once in review.json and the shared
Markdown receipt, and in native-locators.json beside the HTML. Gold reference
geometry and actual model wire bodies are unchanged. This is a new explicit
release-quality-human-review-delta-2 / manifest-v3 artifact representation; previous
packets are immutable.

Add a readable per-decision Agent context field derived from actual serialized
requests. Verify wire/body/hash, working-set expansion, actual prior tool-row
membership and visible-label identity. Native history and projected receipt
contexts are distinct. Unsent or omitted tool evidence and Gold never fill this
field. Bind each displayed source row back to its native quote, version and hash.
Keep the complete raw chronological trace separately. Missing views/requests have
explicit NOT_AVAILABLE reasons, not reconstructed model history.

Hash and ZIP files incrementally. Verify complete Markdown JSON receipts one at a
time, including fenced untrusted question text, rather than loading the entire
Markdown string. Browser QA reads the same-receipt shared file and ordered complete
record files, avoiding Node's monolithic-string limit. The complete combined JSON
and Markdown are still delivered. Original/extracted identities, every member
hash, relative links, full original answers, CSV round trips and rejection of
wrong-version drafts remain mandatory.

Alternatives: dropping raw data violates the Owner requirement; external services
would weaken offline portability; references without a full same-packet catalogue
would make the review incomplete. No new evaluation platform, durable business
schema, production defaults, SourceVersion semantics or publication permissions.
Human decisions remain independent actual submissions over existing Core plans.

Actual review-dev-06:25 Development positions,1665 editable units,1494 hash members,
765 relative links, external0. Original/extracted programmatic and actual browser
checks pass. Receipt25ea06764156f94d50150645fe1ed20681f456c4cab38e137d4893d510fd081a;
ZIP795dad8164c3e5a60a30d1f447712ef4654ca89cee53574850e05677d86e0b8e.
This intermediate packet does not substitute for final33x2, real Human or independent
Test. One initial authored tamper test shared Python object references between its
raw fixture and projection; copying the fixture corrected that test setup. Failed
attempts remain in ignored receipts;27 focused tests pass.
