# ADR0050 — Bounded release candidate governance and AgentOps roadmap

Date: 2026-10-12. Status: accepted for local engineering governance; RC decision
is recorded separately after actual gates. No publication/default activation.

Problem: long-running experiments, broad offline integration deselection and a
postpaid V2 candidate leave product readiness ambiguous. Passing unit tests does
not establish autonomous research quality; absent Human Gold does not prohibit
ordinary isolated engineering delivery.

Decision: preserve existing RAG/A0/Core contracts, publish an explicit capability
matrix using STABLE_CANDIDATE / EXPERIMENTAL_DEFAULT_OFF /
ENGINEERING_VERIFIED_ONLY / NOT_VERIFIED / BLOCKED. Classify every collected
integration node, run release-critical ownership-safe paths, and record synthetic
versus real Provider evidence. Use one new bounded6/30/5CNY experiment, existing
ProviderPhase/campaign budget and exact receipt-derived V2; progressive gates and
complete denominator remain mandatory. Select Broad/Bounded/No RC from results.

Alternatives: broad release based on test counts is rejected; indefinite freeze
pending scientific certification would block unrelated engineering without evidence;
rewriting Runtime/Core/ledger or adding LangGraph/MCP/Memory would not repair
current evidence consumption. Single-machine reliability precedes Kubernetes.

v0.4 priorities: reproducible critical CI, controlled concurrency baseline,
long-task fault recovery, optional OTel adapter referencing existing Trace,
backup/upgrade/readback/rollback and actual quality feedback. Numeric performance
targets are prospective, not achieved claims. See V04_ENGINEERING_ROADMAP.md.

Migration impact: no new durable schema in this task. Existing0015 is additive;
business DB remains stopped/unmigrated. Migration0015 explicitly refuses downgrade
(`agent_receipts_are_durable_use_fix_forward`), preserving Agent audit data and
links. Rollback requires a verified pre-upgrade full backup/restore or fix-forward;
owned tests must verify this refusal and preserved data instead of bypassing it.
Public API types remain generated. Raw receipts stay ignored; review exports use
the same five-format identity/hash/relative-link contract.
