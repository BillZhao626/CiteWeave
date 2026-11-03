# Registered source metadata in the existing evidence projection

The saved 381a47e RAN1 generation request contains the original #125 v0.8.0
title but its sources table contains only filename and version identity. The
immutable PostgreSQL Version already has registered kind, version label,
publisher and manifest identity. Omitting that registration prevents the model
from distinguishing a registered meeting report from a vendor contribution.
The incorrect #126 answer also demonstrates a separate model error; adding
metadata is not evidence that this error will disappear.

Capture normalized `VersionRow.source_metadata` in an optional
`StructuralBinding.source_metadata` field. Project it through the existing
sources table, Interpreter catalogue, Agent initial/listed catalogues, search
observation and metadata tool. Reuse the pure `prompt_source` and
`source_registration` helpers in the existing metadata module. Pack selection,
dependency serialization and validation use the same projection. Count the
complete projection against unchanged character/token/wire limits; a large
registration may reduce admitted evidence, never increase a cap.

The model sources table projects kind, version label, publisher, registration
and an explicitly captured catalogue status when present. Keep the complete normalized registration, URL and manifest SHA in the
immutable snapshot and the explicit metadata-tool response. The URL/archive
path is not the meeting title; the hash proves custody rather than a technical
condition. This fixed semantic projection avoids spending rule budget on long
opaque identifiers. An actual selected-seed replay first reproduced the saved
Polar Pack exactly, then exposed loss of its complete primary node with the
full diagnostic metadata. Preserve that failing receipt; require complete-node
protection for Polar/LDPC and the actual meeting opening title under the original
budgets. Optional Polar opening units may no longer fit and are reported absent.

The retained original RAN1 import preflight contains `catalogue_status=approved`,
but the stored Version metadata does not. Accept an optional original catalogue
status only with manifest registration in the metadata schema for new uploads.
Do not infer it from a question, filename or another source. Preserve old
normalized metadata bytes when the optional field is absent. Old immutable
versions are not enriched or backfilled; using the retained manifest status in
a real product answer still requires a newly registered immutable version and
source-bound acceptance. Catalogue status alone establishes no technical consensus.

Metadata remains registered provenance, not body evidence, semantic support,
Human Gold or outbound permission. Missing historical capture is `None`;
explicit current unclassified registration is `{}`. Never infer registration
from a filename, heading or generated answer. Historical Pack strings remain
byte exact when their bindings lack this field. Recheck captured registration
against immutable SQL at structural reads. New documentary acceptance cannot
omit a nonempty existing registration. Existing source/ACL/READY/fence/UNKNOWN
guards stay in force.

Alternatives: adding a general Prompt instruction would not deliver the missing
data; extracting status from body/title would manufacture registration; a new
metadata service or second context store would duplicate the PG authority.
Repeating independent source-table serializers risks the same projection loss,
so replace the four existing generation/validation serializers with one helper.

No SQL column, enum, constraint or migration changes. This is an additive,
optional field in the existing JSON/API DTO; old stored payloads remain valid
and are never rewritten. Regenerate OpenAPI and TypeScript together. Existing
React consumers accept the additive field; no page, component or stylesheet
needs modification. The quality mainline owns these generated contract files;
the separate UI worktree must regenerate from the integrated backend instead
of restoring an older copy. See `docs/V030_QUALITY_CONVERGENCE.md`.

Rollback the code and generated contracts for future Runs. Keep every actual
request, old score, source registration and historical JSON. Already accepted
new Runs remain readable with the new DTO. Old-code model parsers with
`extra=forbid` cannot read the new field: rollback must therefore retain the
additive read compatibility or use a fix-forward deployment. This is not a
claim of data-compatible downgrade to an old executable.

Verify original licensed/synthetic fixtures, bounded Pack behavior, old-payload
replay, forged/omitted registration rejection, production runtime and durable
accept/readback. Saved-real-input replay is diagnostic; real Polar/RAN1/Agent
quality requires fresh separately authorized inference and source assessment.
