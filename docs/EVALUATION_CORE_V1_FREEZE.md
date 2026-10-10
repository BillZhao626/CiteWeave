# Evaluation Core v1.0 — Freeze Candidate

后续Owner决定（2026-10-10）：[受限工程冻结已批准，E3关闭](EVALUATION_CORE_V1_OWNER_FREEZE_DECISION.md)。当前 [E4-A材料与真实审核入口](EVALUATION_E4A_READINESS.md) 已交付；Human/Judge/Benchmark仍PENDING，历史DB恢复仍PARTIALLY_VERIFIED。下文待批准表述保留原交付时点，不能覆盖此后决策。

E3-Final（2026-10-10）独立审计后，新修复候选为
`94b16b3f6dbb916d92f3c57d1844399d2a70fb9a`，技术建议 **CONDITIONAL GO**。
数据库隔离 VERIFIED；历史事故完整恢复证据 PARTIALLY_VERIFIED。
当前适用 [最终验收与新证书](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md)、
[独立审计](EVALUATION_CORE_V1_INDEPENDENT_AUDIT.md)、
[数据库复核](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md) 和
[ADR0038](adr/0038-evaluation-final-audit-safety-and-scoring.md)。
新 frozen projection 为 `.runtime/evaluation/e3/final-audit-20261010/freeze-run-02/`，
rubric/metric@2；Human/Judge/Benchmark仍PENDING，Owner架构批准尚未作出。
下文保留原E3候选、证书与历史交付范围，不能把修复后的PASS回填原候选。

E3 交付对象为 **EVALUATION_CORE_V1_FREEZE_CANDIDATE**。这是可供最终 Human architecture review 的工程契约候选；不是 v0.3.0 Release、Judge 科学校准或正式 Benchmark 成绩。

| 独立状态 | 结果 |
| --- | --- |
| EVAL_CORE_V1_ENGINEERING_READY | READY，Gate A–F验证 |
| RAG_EVALUATOR_READY | READY，R1–R5规则/语义接口、真实E2离线回归；语义分缺Human保持MISSING |
| AGENT_EVALUATOR_CONTRACT_READY | READY，确定性纯内存工具轨迹；真实LLM Agent未验证 |
| OFFLINE_REGRADING_VERIFIED | VERIFIED，原E2执行/旧评分不变，新版本链与兼容比较 |
| PLATFORM_WORKSPACE_VERIFIED | VERIFIED，真实HTTP/认证/隔离PG/Chromium与CLI路径 |
| HUMAN_GOLD_PENDING | PENDING，实际0 |
| JUDGE_CALIBRATION_PENDING | PENDING，真实调用0/统计NOT_MEASURED |
| BENCHMARK_CERTIFICATION_PENDING | PENDING，代表性/独立确认/完整系统质量未认证 |

## 身份清单

工程起点HEAD `6df1e3e`，E2候选永久保留 `e26fe4bd07c73f48ae52e5cb4fa72bdacbd79d0f`。E3源代码候选和下列机器身份已实际读取及验证；工程验证记录不会改名为E2实验。

最终输出目录：`.runtime/evaluation/e3/freeze-run-01/`。代码候选与机器身份：

| 对象 | 实际身份 |
| --- | --- |
| E3 code candidate | `29ce5599b0942cc7211b20e1ccafd058a0474acd` |
| source certificate（310实际文件） | `8ed46f4eb8dee6149b022f0c8aab14704a303bd7c190d9d0b4dd181eed614a94` |
| workspace | `9eec3f61535575c9889e49b5f4affdab9cf2799cd967ce08a29b7abc770082c9` |
| rubric-core@1 | `b1b41d91829d18265fe4f3e66f32c68b9489c5206249f0967c2ef4e08278a35c` |
| validation-run | `77a4c77fa0509d2003b07518bf3a3b9c3e2e385064889eb507c1ffd7a5074f5b` |
| E2 original540JSON manifest | `df65cff45927bf2a01731b45f74e05ddd7f04a127dbad5ba72bff387cf05ade6` |

最终源码候选提交时严格verify_identity PASS。最后交接为独立文档提交，不更名该实验候选；之后核验全部310工作区source bytes及candidate→handoff允许源码路径零差异。严格认证函数要求HEAD等于上述code candidate；文档HEAD不是实验HEAD，不应绕过此检查。所有先前E3诊断run保留为冻结前草案，不与最终身份混合。

实际操作、测试计数、scope事故和恢复范围见 [验证](EVALUATION_CORE_V1_VALIDATION.md)。运行入口见 [平台](EVALUATION_CORE_V1_PLATFORM.md)，科学准入见 [E4 handoff](EVALUATION_E4_GOLD_JUDGE_READINESS.md)。架构、契约、指标和ADR0037一起组成v1候选，不另造“完整平台已认证”声明。

## 变更规则

- Task/source/range/execution/Gold/Rubric/Metric/Score的已冻结内容不覆盖。改变单位、分母、missing、判据、实现或授权范围必须新版本/ref/hash和新ScoreRevision；保存previous/differences。
- Gold/Rubric变化不能静默挪用旧Human/Judge标签。Judge或Prompt升级保留旧结果，并用同一冻结材料重新校准。科学缺陷在E4发现时通过新版本修正，不能倒改E2。
- 可选字段的兼容扩展需新身份、生成OpenAPI/TS和负面回归；结构/状态语义破坏变更需major contract和显式迁移说明。
- Baseline/Candidate必须共同任务/执行模式和同标准；不兼容则拒绝直接质量delta或双边同版离线重评分。UNKNOWN/NOT_RUN仍在完整计划，不能被删去提高分数。
- source certificate按实际bytes验证，包括新增/删除文件。代码提交与后续文档提交区分；提交hash不是执行授权。原始输入/输出/请求/账单/历史失败保持ignored，不为公开复现再分发未许可语料。

## v1.1与正式实验准入

可延后：大型BI、共享写数据库/分布式评测调度、托管服务、充分独立样本下的CI、真实Agent环境/工具执行、真实Judge transport的运营集成和完整Human编辑UI。当前已具备本地审核导入、Gold-only生命周期、结果/拒评/分歧/校准统计与工作台状态，不把这些工程工作留作Human停止点。

当前正式语义MEASURED采用已绑定Human审核；Judge-only结果保存为辅助UNCERTAIN，即使导入的校准报告有数值，也不自动提升为正式评分。E4可不改Core完成真实配对、统计和科学审核；若随后批准无人自动Judge评分，需显式版本化可信使用政策/评分器扩展，不能以一次校准import绕过准入。这项自动提升不属于本次冻结能力。

后续Agent Runtime可直接使用同一Task/Dataset/Environment/Execution/Trace/Input/ScoreRevision/Comparison，增加真实工具环境与可验证终态适配器，并独立授权副作用与预算。沙箱结果不能充当真实Agent成绩或绕过E2的Agent产品准入。

正式RAG Benchmark恢复须实际Human Gold、独立审核/仲裁、Judge真实校准及其可信使用范围、source split/leakage控制、已通过的质量与可靠性扩展门禁，以及新的精确候选/配置/预算/期限/风险授权。E2旧200CNY ceilings、未用额度、UNKNOWN与manifest失败都不构成恢复权。E3未执行产品排序/Prompt/Acceptance修复，没有push/PR/merge/tag/release。
