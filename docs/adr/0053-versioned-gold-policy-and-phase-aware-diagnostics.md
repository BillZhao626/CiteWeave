# ADR0053 — Versioned Gold policy and phase-aware diagnostics

Date: 2026-10-15. Status: implemented for offline preparation; actual Human Gold pending.

The Owner approved eleven evaluation policy changes, not 182 individual Gold answers.
The current exposed candidates contain optional detail treated as mandatory, missing
conditions, independent facts classified as joint reasoning, and tool requirements
that do not distinguish a planned call from a supplied terminal observation.

We retain Core Task/Gold, evidence groups, ReviewPlan/StructuredGrade, AgentTrace,
semantic_vector, ArtifactStore and the existing CLI. A versioned GoldPolicy sidecar
binds the case, Gold and new rubric by version/hash. It declares question anchors,
optional details, capability, history authority and a ToolLifecycle. It cannot mark
Gold HUMAN_APPROVED or declare performance measured. Dataset v4 is a new exposed
projection: original questions, prefixes, splits and source bytes stay unchanged.

The policy rubric reuses existing semantic metric definitions and adds two RULE
metrics: phase_tool_policy and phase_retry_safety, version owner-policy-20261015-v1.
Pre-call REQUIRED stays REQUIRED. After supplied ERROR/DENIED/TIMEOUT/EMPTY, the
fixture observation is not fabricated into an actual call and does not require a
new call. Retries require an explicit safe finite contract; denial is not retryable.
Tool selection/schema/arguments/authorization/dependencies/result consumption remain
separate from final correctness and evidence support. The CLI binds synthetic
scenario identity/version and final output before reusing Core's replay checker.

The diagnostic checks exact evidence range identity and AND/OR coverage, source
context membership, task/Gold/rubric/aspect denominators and complete tool metrics.
History is not CURRENT_AUTHORIZED_SOURCE. Physical coverage never substitutes for
semantic entailment. Semantic verdicts remain supplied labels, not an answer keyword
classifier. Output is provisional PASS/FAIL/PENDING/NOT_RUN; formal quality is always
NOT_MEASURED. The current Agent adapter consumes the existing synthetic sandbox
trace, not a new native Agent runtime or proof that a live task succeeded.

Question-anchor presence is a structural check. Human review must still decide
whether an aspect is relevant and whether a source entails a claim. Identical
quoted words with a different version hash cannot satisfy a required range.
Shared sources/families remain exposed and correlated; independent Test is absent.

The existing five-format exporter gains an optional policy projection, complete
before/after changes, separate full/telecom matrices and a changed/disputed filter.
The reverse diff reconstructs every old case hash. Sorted JSON rendering makes
fresh construction and canonical reload byte-identical. No-policy exports retain
their prior contract. The auxiliary PDF occurrence verifier handles one separately
canonicalized superscript only with a preceding standalone marker and matching glyph
geometry; it records the removed glyph and does not rewrite offsets or source bytes.

Alternatives rejected: changing Core Gold serialization would invalidate historical
hashes; editing old Gold/scores would destroy lineage; a second evaluator or native
tool framework would duplicate existing infrastructure; case-ID/keyword scoring
would incorrectly claim semantic generalization; requiring tool narration would
confuse execution evidence with the user's requested answer.

Migration impact: no Alembic, business database, OpenAPI, product runtime, default
prompt, ranking, acceptance or ledger changes. Existing artifacts remain readable.
New candidates need their bound sidecars and rubric for policy diagnostics. Old Judge
scores are retained and are not directly comparable under changed required aspects
or rubric; a separately authorized, version-bound regrade would be a new artifact.
Actual Human approval, independent Test custody and any real paid execution remain
separate gates.
