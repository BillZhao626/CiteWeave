# 0308 · A first reading with inspectable originals

## Motivation

The first useful comparison used to require finding two suitable local files
before the user could see what the application did. A static screenshot does
not exercise scope, ingestion, persistence or citation resolution.

## Decision

Offer an optional preview of two small fictional Word originals. The
authenticated catalog serves only deterministic original bytes, names and
SHA-256 digests. Construct the minimal OPC packages from redistributable
project prose. They contain no archived outputs, external relationships or
third-party file content. A GET has no database writes. The user can cancel
before importing anything.

After confirmation use the same local-review-only upload, worker, READY
check and evidence store as a user's own files. The key binds the sample,
immutable digest and processing profile within one knowledge base. Reopening
the preview reuses an existing local version with the exact name and digest.
Pending jobs are observed rather than created again. Never replace a document
or draft. Populate a question only in a new blank composer with both sources
ready. Submitting remains explicit. No sample check exists in answer logic.

Order the sidebar according to a committed answer or explicit group selection.
Do not reorder rows under a mouse pointer on every toggle. A and B identify
selection order only.

## Alternatives and rollback

Seeding the database on startup would create unrequested persistent data.
Bundling generated answers could hide failures in extraction or updates. An
external download introduces a network and availability dependency. The
preview is a small optional endpoint with a normal upload path. Remove it and
its entry point to disable the feature. No migration, reindex or removal of
existing user data is necessary.
