# Evaluation Core v1.0 — Freeze Candidate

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

工程起点HEAD `6df1e3e`，E2候选永久保留 `e26fe4bd07c73f48ae52e5cb4fa72bdacbd79d0f`。E3源代码候选、精确源码certificate、冻结run、workspace/rubric hash在最终交接提交时填入本清单；工程验证记录不会改名为E2实验。

最终输出目录：`.runtime/evaluation/e3/freeze-run-01/`。代码候选与机器身份：**FINAL_IDENTITY_PENDING**（此占位必须在最终集中交付前由实际Git/运行收据替换）。

实际操作、测试计数、scope事故和恢复范围见 [验证](EVALUATION_CORE_V1_VALIDATION.md)。运行入口见 [平台](EVALUATION_CORE_V1_PLATFORM.md)，科学准入见 [E4 handoff](EVALUATION_E4_GOLD_JUDGE_READINESS.md)。架构、契约、指标和ADR0037一起组成v1候选，不另造“完整平台已认证”声明。

## 变更规则

- Task/source/range/execution/Gold/Rubric/Metric/Score的已冻结内容不覆盖。改变单位、分母、missing、判据、实现或授权范围必须新版本/ref/hash和新ScoreRevision；保存previous/differences。
- Gold/Rubric变化不能静默挪用旧Human/Judge标签。Judge或Prompt升级保留旧结果，并用同一冻结材料重新校准。科学缺陷在E4发现时通过新版本修正，不能倒改E2。
- 可选字段的兼容扩展需新身份、生成OpenAPI/TS和负面回归；结构/状态语义破坏变更需major contract和显式迁移说明。
- Baseline/Candidate必须共同任务/执行模式和同标准；不兼容则拒绝直接质量delta或双边同版离线重评分。UNKNOWN/NOT_RUN仍在完整计划，不能被删去提高分数。
- source certificate按实际bytes验证，包括新增/删除文件。代码提交与后续文档提交区分；提交hash不是执行授权。原始输入/输出/请求/账单/历史失败保持ignored，不为公开复现再分发未许可语料。

## v1.1与正式实验准入

可延后：大型BI、共享写数据库/分布式评测调度、托管服务、充分独立样本下的CI、真实Agent环境/工具执行、真实Judge transport的运营集成和完整Human编辑UI。当前已具备本地审核导入、Gold-only生命周期、结果/拒评/分歧/校准统计与工作台状态，不把这些工程工作留作Human停止点。

后续Agent Runtime可直接使用同一Task/Dataset/Environment/Execution/Trace/Input/ScoreRevision/Comparison，增加真实工具环境与可验证终态适配器，并独立授权副作用与预算。沙箱结果不能充当真实Agent成绩或绕过E2的Agent产品准入。

正式RAG Benchmark恢复须实际Human Gold、独立审核/仲裁、Judge真实校准及其可信使用范围、source split/leakage控制、已通过的质量与可靠性扩展门禁，以及新的精确候选/配置/预算/期限/风险授权。E2旧200CNY ceilings、未用额度、UNKNOWN与manifest失败都不构成恢复权。E3未执行产品排序/Prompt/Acceptance修复，没有push/PR/merge/tag/release。
