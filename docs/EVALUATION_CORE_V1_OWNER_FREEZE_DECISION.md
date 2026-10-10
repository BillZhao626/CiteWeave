# Evaluation Core v1.0 — Owner restricted engineering freeze

Decision: **E3_CLOSED_RESTRICTED_ENGINEERING_FREEZE**, recorded 2026-10-10.

Authority is the Owner's explicitly supplied task, “CiteWeave v0.3.0 — E3 Restricted
Freeze Approval & E4-A Human Gold / Judge Calibration Readiness”, section 2.2:
“接受E3-Final的CONDITIONAL GO，在已验证的、受限的工程范围内冻结Evaluation Core v1.0，并结束E3工程阶段。”
This records that instruction; it does not invent a reviewer identity, independent
human audit, signature, review duration or scientific endorsement. The supplied
instruction's SHA256 is retained in the ignored E4-A custody receipt.

Accepted engineering scope: shared Core contracts; RAG R1–R5; deterministic Agent
A1–A5 adapters; versioned Gold/Rubric/Metric/Score; offline regrading; compatibility
and descriptive version comparison; protected local Evaluation Workspace; Human/Judge
import and calibration preparation. Agent scope is deterministic evaluation only.

| Bound object | Verified identity |
| --- | --- |
| Repaired E3 source | `94b16b3f6dbb916d92f3c57d1844399d2a70fb9a` |
| E3 audit handoff | `936de72e33fb3ae0a820663365fbe3bc1c21c7d2` |
| 311-file certificate | `d143c6805e27db4399cbd3bf6646dcf5b6625ca131aa3a19e481d69d6a9ea221` |
| rubric-core@2 | `dd679a7a5cad995a98e951e1d77391fdaca23cd5f5dce6e14b92fc14b3257808` |
| E2 execution candidate | `e26fe4bd07c73f48ae52e5cb4fa72bdacbd79d0f` |

The working tree was clean before recording. Every certificate source file was
rehashed and matched. This governance decision changes no frozen Core source bytes
or historical certificate. The decision commit's actual author/committer identity
and timestamps are recorded by Git; they identify the recording operation, not an
authenticated Owner or independent reviewer. Configured recording identity:
`BillZhao626 <232730853+BillZhao626@users.noreply.github.com>`; operation performed
by Codex. No time was supplied for the Owner's original review, so none is invented.

**CONDITIONAL GO remains restricted to file workflows and verified owned isolated
environments.** Database isolation is VERIFIED. **DB_RECOVERY_PARTIALLY_VERIFIED**
remains: exact preincident schema, ACL and sequence evidence is incomplete. No
business database migration or restoration is approved. PG/browser startup requires
explicit local `CW_TEST_POSTGRES_ADMIN_URL`, generated owned UUID identity and
the E3-Final admission/cleanup checks; ordinary business-app startup is excluded.

**HUMAN_GOLD_PENDING / JUDGE_CALIBRATION_PENDING / BENCHMARK_CERTIFICATION_PENDING**
remain. This approval does not approve scientific validity, paid dispatch, E2 restart,
UNKNOWN retry, private/Sealed access, production changes, real Agent execution,
publication or v0.3.0 release. E4-A separately authorizes provider-free source checks,
candidate revisions, review materials, synthetic controls and local logical commits.

Evidence and accepted limits: [final acceptance](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md),
[independent audit](EVALUATION_CORE_V1_INDEPENDENT_AUDIT.md),
[DB review](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md),
[ADR0038](adr/0038-evaluation-final-audit-safety-and-scoring.md).
Historical pending-approval statements in those audit reports describe their original
delivery time; this later explicit decision closes only that Owner engineering gate.
