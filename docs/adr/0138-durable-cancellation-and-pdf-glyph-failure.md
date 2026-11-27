# ADR 0138 — Durable cancellation readback and invalid PDF glyph rejection

The original turn submission can still be waiting when a separate cancel request fences its executor. PostgreSQL has committed `CANCELLED` by the time the executor reports the late-result conflict. The submit adapter now reads the same authorized Run and returns its public cancellation with HTTP 200. The Run has no accepted result, and a dispatched phase with uncertain settlement still blocks retry. Scope denials and the 503 contract for unavailable outcomes remain observable.

Treating the late conflict as a generic transport failure made the caller recover an outcome already committed. Returning every terminal observation after an exception would change the lost-receipt contract for accepted or failed Runs. The readback is limited to the committed cancellation of the same Run. It introduces no redispatch or schema migration.

PDFs can map a glyph to NUL, which PostgreSQL text cannot store. Both PDF adapters now reject that mapping before constructing canonical blocks. Dropping or replacing the character would report a different source quote and invalidate offsets. Valid glyphs, coordinates and existing persisted versions keep their existing parser identity. Correcting the source PDF requires an independently registered document version.
