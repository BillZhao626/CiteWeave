# ADR 0093: Portable E2E receipt directories

Status: adopted for new local evaluation runs; answer-quality improvement is
not implied (2026-10-22).

In the frozen quality35 cohort, one unchanged H3 multi-turn task failed before
its first Provider call: the absolute admission receipt filename was 261 UTF-16
code units. The harness had already admitted a durable Run before it discovered
that Windows could not create that file. The original failure, deadline and
receipts remain unchanged. A later short-phase, new-identity supplement is
independent and does not replace the failed cohort result.

New campaigns register one `case-directories.json` map before execution. Full
arm and task identities map deterministically to `cases/c-<20 hex>` below the
execution directory. The map detects duplicate identities and hash collisions;
the execution manifest binds its digest. Each actual row records the relative
artifact directory. Task IDs, Run IDs, Provider IDs, source identities and raw
receipt filenames are not shortened or changed.

Execution reuse, paired readback and review readers use the same resolver. It
checks the map, manifest, row identity and path, rejecting traversal, symlinks,
junctions and inconsistent mappings. Historical runs without a registered map
resolve to their exact original `arm/task` directory. No historical file moves.

Before `core.admit`, `execute_task` checks the longest required receipt paths
against a conservative portable 240-UTF-16-unit limit and verifies directory
writability with one exclusively created, fsynced temporary probe. Only that
new probe is removed. A still-too-long or unwritable root fails before durable
Run admission and Provider dispatch; it is not made successful by extending a
deadline or bypassing a fence.

Alternatives rejected: Windows-only extended-path prefixes would leave ordinary
readers and archive consumers incompatible; truncating task IDs would weaken
identity; merely preflighting the old layout would diagnose the failure without
making this multi-turn task executable. The stable short layout plus early
preflight handles both concerns without a new artifact platform.

There is no business schema change, API change, Alembic migration, source/Gold
change, budget reset, or authority change. Local tests cover deterministic maps,
legacy bytes, map/manifest/row tampering and rejection before admission. Final
answer quality and real E2E outcomes remain separately evaluated.
