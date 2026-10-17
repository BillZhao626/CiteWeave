# ADR0063 — Bound nonblind Development Human submissions

Status: implemented for local review; actual Human submissions remain zero.

The Owner requires a readable actual-output review with visible AI_PROVISIONAL
suggestions, editable choices and subsequent real Human metrics. The existing
`import_human` contract deliberately requires independent blind review. Calling
that importer with `independent_blind=True` after showing AI suggestions would
misrepresent exposure. Requiring a prescribed roster would also contradict the
Owner's follow-up.

Use the existing Evaluation Core `ReviewPlan`, `JudgeInput`, `StructuredGrade`,
`HumanReviewer` and `bind_assessment` through a separate, explicit
`development-human-submission-v1` adapter. It accepts only Development plans and
declares `DEVELOPMENT_WITH_AI_VISIBLE` and `independent_blind=False`. The old
independent importer, Gold approval and Test custody policies remain unchanged.
There is no prescribed reviewer count.

Each plan binds the actual execution, exact visible final, all visible conversation
turn lines, actual sent requests, proposed Gold, rubric and segmentation. Missing
finals stay empty and execution failures stay failures. Raw model output and Gold
are separate review fields. All nonempty answer lines are retained as review units;
these are not claimed to be automatically discovered atomic claims. A real reviewer
must classify every line as CRITICAL, ANCILLARY, STRUCTURAL or UNSURE, with a reason.
Unknown roles keep the critical-claim denominator incomplete.

The existing portable HTML/Markdown/JSON/CSV pack carries these plans and blank
submission forms. CSV identity columns are immutable; duplicate, missing and
cross-receipt units fail before any write. Agreeing to UNSURE or rejecting an AI
suggestion does not become PASS. A formal import additionally requires explicit
real submission, reviewer identity, timezone timestamp and a separately supplied
Owner identity attestation. Hash binding records a declaration; it does not itself
authenticate the person. The agent never creates this attestation or submits the
blank forms as Human.

Imports write to a fresh private directory, preserving the original packet, runs,
Gold, AI suggestions and prior submissions. Metrics retain missing planned tasks
and aspects, separate execution cohorts and separate source-version governance.
Subsets cannot satisfy the fixed33 gate. Answer review does not create formal Gold
approval, independent Test evidence, blind calibration or an automatic GO.

Alternatives rejected: weakening the old blind importer; treating local draft
choices as submitted Human records; inferring names/times; replacing failed answers
with references; introducing a second assessment platform or business tables.

Migration impact: file contracts only, no PostgreSQL schema or defaults change.
Historical plans and exports are read without mutation. New packs include the
explicit Core plans and blank forms; older verified packs remain valid intermediate
evidence. Restricted tests and actual original/extracted browser/package checks are
required before delivering a new pack.
