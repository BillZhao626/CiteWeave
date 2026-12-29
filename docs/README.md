# 工程文档

## 试读与核查

[试做一次提案追踪和场测对照](RESEARCH_WORKSPACE.md)，了解[跨表配对与研究记录的处理](adr/0395-investigation-workspace.md)。

从[试读两次报告、两份提案或两份日常纪要](LOCAL_READER.md)开始。查看[安装说明](QUICKSTART.md)、[导读接口](API.md#本机导读)和[数据边界与迁移](ARCHITECTURE.md#本机导读的证据与历史)。

## 当前研究准备交接

- [简洁入口](../RESEARCH_HANDOFF.md)、[六项真实瓶颈](RESEARCH_BOTTLENECKS.md)、
  [路线与未运行实验](RESEARCH_ROUTES_AND_EXPERIMENTS.md)、[原始研究资料](RESEARCH_SOURCES.md)、
  [Git、默认配置与复现命令](RESEARCH_GIT_AND_RUN.md)。M1/R1 均 HOLD，新增推理授权为零。

## 当前评测数据恢复与人工 Gold 准备

- [交付报告与审核操作](EVALUATION_RECOVERY_REPORT.md)、[版本化状态](EVALUATION_RECOVERY_STATE.json)、[执行计划](EVALUATION_RECOVERY_PLAN.md)
- [ADR0052](adr/0052-exposed-dataset-preparation-and-human-review-import.md)：176任务单元/182审核视图，132复用+50新增；新人审0，独立Test0/容量70，Provider/Judge0。

## 当前Owner批准的本地受限RC

- [Candidate B批准合同](V03_BOUNDED_RC_CONTRACT.md)、[本地候选准备](V03_RC_FINALIZATION.md)、[Release Notes](V03_RC_RELEASE_NOTES.md)
- [V04 M0/M1交接](V04_M0_M1_HANDOFF.md)、[ADR0051](adr/0051-local-prerelease-critical-ci-and-performance-baseline.md)

历史验收证据：

- [V03 RC验收报告](V03_RC_READINESS_REPORT.md)、[能力矩阵](V03_RC_CAPABILITY_MATRIX.md)
- [492项集成审计](V03_RC_INTEGRATION_AUDIT.md)、[配置与回退](V03_RC_RELEASE_AUDIT.md)
- [V04工程路线](V04_ENGINEERING_ROADMAP.md)、[ADR0050](adr/0050-bounded-release-candidate-and-agentops-roadmap.md)

Previous: [A1 capability closure report](EVALUATION_A13_REPORT.md), [state](EVALUATION_A13_STATE.json), [plan](EVALUATION_A13_PLAN.md), [ADR0049](adr/0049-final-phase-and-receipt-working-set.md). Engineering complete; simple real final protocol verified,4COMPLETED/4FAILED and24 requests; autonomous NIST/USGS primary FAILED, A1 closure not allowed. Postpaid parser/whole-span candidates provider-free only, task cap exhausted, defaults off, science pending.

Previous: [A1.2 grounded closure report](EVALUATION_A12_REPORT.md), [state](EVALUATION_A12_STATE.json), [preregistration](EVALUATION_A12_PLAN.md), [ADR0048](adr/0048-observed-source-research-and-exact-quote-budget.md). Engineering complete; 8 real FAILED, primary visible multi-document final0; observed source binding/forward clauses verified, V2 real NOT_SENT/NOT_VERIFIED; paid task cap exhausted, defaults off, science pending.



Previous: [A1.1 actual recovery](EVALUATION_A11_REPORT.md), [state](EVALUATION_A11_STATE.json), [preregistration](EVALUATION_A11_PLAN.md), [ADR0047](adr/0047-context-efficient-agent-and-bounded-source-windows.md). Engineering complete; tables consumed and bounded clauses acquired; full autonomous multi-document grounded final NOT_VERIFIED; v2 real NOT_SENT, science pending.
CiteWeave 是面向技术文档的证据问答工作台。最新正式发布为 [v0.2.0](https://github.com/BillZhao626/CiteWeave/releases/tag/v0.2.0)；`main` 持续开发发布后的 Unreleased 改进。当前产品入口如下，历史文件中的阶段状态、授权与计数仅属于记录时点。

## 当前产品与开发

| 入口 | 内容 |
| --- | --- |
| [快速开始](QUICKSTART.md) | 锁定依赖、离线检查、隔离服务烟测、Windows 本地工作台、停止与备份 |
| [架构与职责](ARCHITECTURE.md) | 查询与摄取、History/State 与 Current Evidence、数据权威、可靠性与检查页面 |
| [API](API.md) | 当前会话、结果、Trace、Context、Publication 与 Operations 路由；生成类型 |
| [A0.1验收报告](EVALUATION_A01_REPORT.md) / [计划](EVALUATION_A01_PLAN.md) / [状态](EVALUATION_A01_STATE.json) / [ADR0045](adr/0045-native-agent-loop-recovery-and-judge-consistency.md) | 真实原生工具观察→后续模型→最终答案闭环已验证；8新Agent：5COMPLETED/1REFUSED/2安全FAILED，14Provider请求、11工具/9OK；完整五格式11位置审核包，Human0/科学PENDING，所有默认不变 |
| [E5-B/A0报告](EVALUATION_E5B_A0_REPORT.md) / [计划](EVALUATION_E5B_A0_PLAN.md) / [状态](EVALUATION_E5B_A0_STATE.json) / [ADR0044](adr/0044-a0-read-only-agent-and-e5b-quality-controls.md) | 8RAG：6Accepted/2UNKNOWN；6真实Agent：1完成/5失败，index修复后仅无付费真实工具回放，完整原生闭环未验证；Judge1SCORED/1INVALID/2NOT_RUN；五格式18任务完整审核包，所有默认不变、科学PENDING |
| [E5-Dev报告](EVALUATION_E5_DEV_REPORT.md) / [计划](EVALUATION_E5_DEV_PLAN.md) / [状态](EVALUATION_E5_DEV_STATE.json) / [ADR0043](adr/0043-e5-dev-interpretation-and-paragraph-candidates.md) | 12新回合10Accepted/1UNKNOWN/1FAILED；SHOULD段落覆盖改善但未产生after答案；6新未校准Judge仍有必要条件误判；所有默认不变，预算子限耗尽、科学PENDING |
| [Development恢复报告](EVALUATION_DEVELOPMENT_RECOVERY_REPORT.md) / [执行计划](EVALUATION_DEVELOPMENT_RECOVERY_PLAN.md) / [状态](EVALUATION_DEVELOPMENT_RECOVERY_STATE.json) / [ADR0040](adr/0040-development-recovery-wire-budget-and-bounded-rerank.md) / [ADR0041](adr/0041-development-line-continuation-and-owned-reuse.md) / [ADR0042](adr/0042-development-diagnostic-views-and-review-identities.md) | 12个实际新回合：7Accepted/4UNKNOWN/1FAILED；21调用含2次未校准Judge；MUST续行与上下文计量改善，SHOULD等错误保留；Human0、科学认证PENDING，无后续付费授权 |
| [E4-B/C准备度](EVALUATION_E4BC_FINAL_READINESS.md) / [专家意见](EVALUATION_E4BC_EXPERT_CONSENSUS.md) / [Gold治理](EVALUATION_E4BC_GOLD_GOVERNANCE.md) / [真实Pilot](EVALUATION_E4BC_REAL_RAG_PILOT.md) / [Judge](EVALUATION_E4BC_JUDGE_CALIBRATION.md) / [平台闭环](EVALUATION_E4BC_PLATFORM_AND_FLYWHEEL.md) / [状态](EVALUATION_E4BC_STATE.json) | 两份完整但未认证的专家副本；9题原文对照；新Development实验1Accepted/1UNKNOWN/7未运行，3调用；Human/Judge0，科学认证待补 |
| [Owner受限冻结](EVALUATION_CORE_V1_OWNER_FREEZE_DECISION.md) / [E4-A Gold质量](EVALUATION_E4A_GOLD_QUALITY_REPORT.md) / [审核操作](EVALUATION_E4A_REVIEW_OPERATIONS.md) / [科学准备度](EVALUATION_E4A_READINESS.md) / [Judge与E4-B协议](EVALUATION_E4A_JUDGE_PROTOCOL.md) | E3已受限关闭；9项原文核验候选/3项修订，真实Human/Judge仍0，2来源组件不足；本地审核入口与下一阶段精确授权条件 |
| [Evaluation Core v1 Freeze Candidate](EVALUATION_CORE_V1_FREEZE.md) / [架构](EVALUATION_CORE_V1_ARCHITECTURE.md) / [契约](EVALUATION_CORE_V1_CONTRACT.md) / [指标](EVALUATION_CORE_V1_METRICS.md) | E3统一RAG/Agent工程核心；Human Gold/Judge/Benchmark认证仍PENDING |
| [E3-Final独立审计](EVALUATION_CORE_V1_INDEPENDENT_AUDIT.md) / [数据库安全](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md) / [最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md) / [ADR0038](adr/0038-evaluation-final-audit-safety-and-scoring.md) | 修复候选94b16b3；CONDITIONAL GO，自有隔离环境验证，历史恢复证据部分验证；Owner受限批准见后续决策；科学认证仍待审 |
| [评测工作台操作](EVALUATION_CORE_V1_PLATFORM.md) / [验证与恢复记录](EVALUATION_CORE_V1_VALIDATION.md) / [E4 Gold/Judge交接](EVALUATION_E4_GOLD_JUDGE_READINESS.md) / [ADR0037](adr/0037-evaluation-core-v1-platform.md) | 离线重评分、版本比较、人工审核/校准导入、只读UI、隔离启动和正式科学准入 |
| [运行可靠性](V02B_RUNTIME_RELIABILITY_M1.md) | 幂等、有限 retry、UNKNOWN、取消、fencing 与显式恢复的实现记录和验证 |
| [可观察性与恢复](V02B_OPERATIONAL_OBSERVABILITY_M2.md) | 持久 Trace、阶段诊断、只读 inspection 与隔离恢复测试 |
| [并发测量](V02B_CONCURRENCY_PERFORMANCE_M3.md) | SQLAlchemy Session/Connection Pool、PostgreSQL 共享读锁、本地合成测量及复现限制 |
| [发布验证记录](V02_RELEASE_READINESS.md) | v0.2.0 发布前的源码检查与真实服务烟测；属于该发布的历史记录 |
| [贡献指南](../CONTRIBUTING.md) | 原创与许可、契约、迁移、测试、提交与公开审计 |
| [语料](CORPUS.md) / [数据声明](DATA_NOTICES.md) / [第三方声明](../THIRD_PARTY_NOTICES.md) | 官方来源、哈希、原创 fixtures 与再分发边界 |
| [项目来源](PROVENANCE.md) | 个人独立实现与非公开材料排除边界 |

## 设计与历史记录

设计接受不等于功能已经实现或当前运行已获得授权。历史付费预算不可用于新执行；当前安装与默认可用性以[快速开始](QUICKSTART.md)为准。

| 记录 | 阅读范围 |
| --- | --- |
| [E2 真实系统质量报告](V03_E2_SYSTEM_QUALITY_REPORT.md) / [预注册](V03_E2_PREREGISTRATION.md) / [Development Benchmark](V03_E2_BENCHMARK.md) / [有界真实测量 ADR](adr/0036-development-system-benchmark.md) | E2_PARTIALLY_COMPLETE / PROVISIONAL_DIAGNOSTICS_ONLY；60族/68轮计划中1Accepted、1UNKNOWN、66未运行；真实证据损失/历史来源错误、费用与资源恢复均留收据，Human/Judge/独立确认待审 |
| [E2 Agent 质量契约](V03_E2_AGENT_QUALITY_CONTRACT.md) | 复用任务、证据、Trace、成本和配对比较；当前进入条件未满足，没有Agent实现或授权 |
| [E1-B 真实组件与 Gold 质量](V03_E1B_REAL_COMPONENTS.md) / [Benchmark 准备](V03_E1B_BENCHMARK_READINESS.md) / [E2 预注册](V03_E1B_PREREGISTRATION.md) / [实际执行记录](V03_E1B_EXECUTION_LOG.md) | E1B_IMPLEMENTATION_COMPLETE / REAL_COMPONENT_VERIFIED；隔离真实摄取/检索与 Provisional 范围诊断已验证，Human Gold/Judge/正式认证仍待审 |
| [真实组件验证 ADR](adr/0035-provider-free-real-component-verification.md) | 现有产品路径、精确双层冻结、委托观测、独立 Gold/语义边界；Human architecture review pending |
| [E1-A 真实证据与有效性](V03_E1A_REAL_EVIDENCE.md) / [覆盖建设计划](V03_E1A_BENCHMARK_PLAN.md) / [人工审核与反例](V03_E1A_VALIDITY_AND_REVIEW.md) / [预注册](V03_E1A_PREREGISTRATION.md) | 上轮本地适配交付与当时 E1A_PARTIALLY_COMPLETE 状态；真实链路后续结果见 E1-B，Human Gold/语义判别仍未完成 |
| [真实证据适配 ADR](adr/0034-real-evidence-review-observation-adapters.md) | 范围并集、只读观测、人工收据与独立适配身份；Human Review pending |
| [E0 评测基础](V03_EVALUATION_SPEC.md) / [资产](V03_EVALUATION_ASSETS.md) / [Benchmark 与治理](V03_BENCHMARK_GOVERNANCE.md) / [指标](V03_METRICS_AND_ATTRIBUTION.md) / [认证](V03_EXPERIMENT_CERTIFICATION.md) | 当前评测基础、受控验证与后续 E1/E2 提案；正式语义认证和封存确认尚未完成 |
| [评测文件 ADR](adr/0033-evaluation-foundation-file-receipts.md) | 独立文件收据、业务 PostgreSQL 权威、兼容和迁移取舍；Human Review pending |
| [产品范围](V02_BLUEPRINT.md) / [技术基础](V02_FOUNDATION.md) | 产品目标、长期取舍与路线 |
| [会话设计](V02_CONVERSATIONAL_RAG_ARCHITECTURE.md) / [首个切片](specs/07_V02_First_Conversational_Slice.md) | Conversation/Turn/Run、状态提交、上下文与证据边界的设计基线 |
| [评测方法](specs/08_V02_Conversational_Evaluation.md) / [比较协议](V02_COMPARISON_PROTOCOL.md) | 人工接受的比较方法与执行限制 |
| [开发方法](AI_DEVELOPMENT_PLAYBOOK.md) / [工程治理](ENGINEERING_GOVERNANCE.md) | 任务、审阅、验证与交付约束 |
| [架构实现历史记录](history/ARCHITECTURE_IMPLEMENTATION_RECORDS.md) | 原 ARCHITECTURE 的实施增量、旧授权与当时验证；原文保留 |
| [上下文与证据 ADR](adr/0007-memory-and-documentary-evidence.md) / [有界上下文 ADR](adr/0008-bounded-conversational-context.md) | 历史意图与文档事实支持的类型边界 |
| [可靠性 ADR](adr/0023-runtime-reliability-and-recovery.md) / [Trace ADR](adr/0024-operational-trace-and-recovery-inspection.md) | 有效结果幂等、失效结果阻断与持久诊断 |
| [事务 Session ADR](adr/0025-acceptance-evidence-session.md) / [共享读锁 ADR](adr/0026-shared-conversation-scope-readers.md) | 连接池与锁争用修复及不变约束 |
| [解释输入 ADR](adr/0027-production-interpretation-wire-origins.md) / [历史投影 ADR](adr/0028-bounded-accepted-history-projection.md) / [历史相关性 ADR](adr/0029-explicit-candidate-history-relevance.md) | 精确来源、轻量只读投影与显式相关来源选择 |
| [运行观察 ADR](adr/0030-read-only-runtime-observations.md) / [发布检查 ADR](adr/0031-read-only-publication-and-reliability-inspection.md) / [上下文检查 ADR](adr/0032-read-only-context-observations.md) | 可复用、认证且只读的检查页面与观察可用性 |

其余带版本前缀的 Spec、ADR、计划和复盘保留各自历史时点，不替代当前产品描述。原始机器报告、下载语料、模型、数据库和本地运行记录不随源码发布；依赖这些本地产物的复盘脚本不是公开安装或 CI 入口。
