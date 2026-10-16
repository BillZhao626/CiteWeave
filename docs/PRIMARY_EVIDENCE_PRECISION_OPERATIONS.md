# Primary evidence precision operations

The final delivery is under `.runtime/evaluation/recovery-20261015/precision-20261016/v6-r2/`. Its combined dataset contains 215 views; `PRIMARY_DOMAIN_DATASET_VNEXT/` is the 33-case primary version 2. The compact review is `PRIMARY_DOMAIN_DATASET_VNEXT/HUMAN_REVIEW_PACK_VNEXT/human-checklist.html`. All 33 remain HUMAN_REVIEW_PENDING / PROVISIONAL / NOT_RUN. Earlier attempts and parser receipts remain under the longer `primary-evidence-precision-20261016/` task root; a failed long-path export is retained there.

Run from this project's root with its `.venv` interpreter. The builder verifies frozen combined v5 SHA 508ef4e1e7e19202e5925be52a2e284d477ac4bb2506bbba55399e3f10e2404f and primary v1 SHA 5a9ac4dc5d98a991df228c98ea1d17883be58ecbbfced861501c95a8afff7dc8 before revision. It refuses an existing output directory. Failures and prior attempts must remain present.

```powershell
.venv\Scripts\python.exe scripts/primary_retrieval_mapping.py --dataset <primary-dataset.json> --sources <source-verification.json> --output <fresh-owned-mapping-directory>
.venv\Scripts\python.exe scripts/primary_evidence_precision.py --output <fresh-owned-build-directory> --request <archived-owner-request.txt> --commit <local-engineering-commit> --mapping <mapping-report.json>
.venv\Scripts\python.exe scripts/evaluation_dataset_verify.py --build <build/PRIMARY_DOMAIN_DATASET_VNEXT> --review-name HUMAN_REVIEW_PACK_VNEXT --output <fresh-owned-verification-directory>
node scripts/evaluation_dataset_browser.cjs <primary-review-directory> <fresh-owned-browser-output>
.venv\Scripts\python.exe scripts/evaluation_recovery_gates.py --output <fresh-owned-gates-directory>
```

The mapping command only reads fixed PDF files and executes the existing parser/span contracts. It never opens PG/Qdrant or loads models. Hypothetical workspace/version/span IDs are explicitly OFFLINE snapshots. No real DocumentVersion UUID, READY commit, ChunkRow or collection is asserted. Parser failures are explicit BLOCKED entries. The compact review's JSON mapping report and five native snapshots are hash-bound portable companions.

The direct next-round input is `retrieval-baseline-entry.json`. Follow its hash-bound `retrieval-baseline-inputs.json`, executable classification, scoring-only labels and product mapping report. Each model input contains only the original question, original prefix and authorized source IDs. The PTO case adds the already admitted RFC9001 source to its future scope for the lifecycle correction; all other model inputs retain their original source ordering. Gold/necessary aspects/offsets/reference answers stay outside query, tool observations and Generation prompts. Only source PDFs belong in the ingestion allowlist; never ingest this review, its Markdown or Gold JSON.

The existing SourceRange offsets are half-open Unicode codepoint ranges in the immutable coordinate-parser block, with physical PDF page numbers starting at 1. The raw PDF SHA, source version, parser revision, canonical SHA, block ID and quote SHA all participate in identity. Native projected ranges carry their own parser/canonical/block/offset identity. Every projected piece for a clause is required; mere page coincidence or partial clause overlap cannot count as a complete hit.

Use `EvidenceResolver(require_ready=True)`, `load_pg_binding` and `verify_pg_binding` for later real observations. A new native parser version or changed canonical text requires an explicit derivative binding and review; never overwrite frozen Gold offsets. Actual Chunk/EvidenceSpan membership, structural-child membership hashes, collection payload/fence/configuration and embedding identity must be read back. No paid permission is inferred from these files.

The nine-gate runner deselects two protected legacy readers and all integration tests. This task uses file-only contracts; no service-based test or independent Test opening is needed. Synthetic supplied-label tests verify filtering and fail-closed behavior, not model quality. Read the final report for actual counts and limitations.
