# 0316 · Let a CPU-only installation read and compare documents

## Motivation

Reading a paragraph, comparing meetings and following citations do not call a generator.
However the first upload used to require the full gateway, including a reranker
that the reading path never invokes. This made it hard to try the product on an
ordinary laptop. Skipping embedding or publishing an incomplete index would
break the existing READY contract.

## Decision

Keep the full startup as the default. The optional Windows `-ReaderCpu` mode
uses the same ingestion queues, version fences, PostgreSQL rows, Qdrant
collections, original blobs, evidence locators and API authorization. It has
three boundaries.

1. **Installation.** The plan works with Python 3.12 before installing ML
   packages. It checks the conventional Hub snapshot at each pinned revision,
   file lengths and SHA-256 values. Setup reuses verified assets, requests
   only missing names and refuses changed bytes. On a new x64 machine it uses
   a pinned CPU wheel from the PyTorch index. It also accepts the existing
   pinned CUDA wheel while explicitly selecting CPU. The plan measures the
   files required for the models. Dependency, image, cache and indexing space
   is additional. Use a trusted local cache and keep it under the operator's
   control.
2. **Ingestion.** The gateway loads E5 on CPU and the BGE tokenizer without
   BGE scoring weights. The structural count and offset contract remains
   unchanged. The only POST operations admitted in this profile are authenticated
   document embedding and ingestion tokenization with their existing limits.
   Health reports `reader_ready`. Full and reader startup reject the other
   mode on the shared default port. The reader binds to loopback.
3. **Product.** A Compose overlay blanks the provider key in the API and the
   worker. The worker consumes the ingestion queue only. The server also
   rejects new generation, agent execution and evaluation work. The UI follows
   the authenticated runtime capabilities. A mode denial is not retryable.
   Existing reading receipts and their immutable sources remain accessible.

## Alternatives and checks

A separately generated plain-text preview would bypass durable evidence
validation. A second cache with a full re-ranker would increase storage
without aiding local reading. Reducing the tokenizer to character counts
would change paragraph splits and citation identities.

Compare file hashes, both tokenizers including offsets, actual ingestion and
user-visible results across separate workspaces. Validate every scope before
normalizing instance IDs for comparison. Keep per-workspace canonical hashes
intact. Floating-point vectors can differ across device types, so semantic
retrieval equivalence requires separate tests. The reading route uses the
authorized original structure. Matching local answers cannot establish
equal search or generated-answer quality.

## Operations and rollback

No schema migration, new model version or database clone. Finish pending work
before a mode change. Stop the current mode with its matching flags. Start the
full setup to enable its normal model operations or the reader setup to return
to local reading. Reading mode leaves evaluation work to the full worker.
It does not resume or certify prior evaluations. See the
[quickstart](../QUICKSTART.md) for the two profiles.
