# Evaluation Core v1.0 — 架构冻结候选

当前E3-Final修复架构与限定冻结建议见[最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md)
及[ADR0038](adr/0038-evaluation-final-audit-safety-and-scoring.md)。新database_safety模块
只负责本轮自有测试资源准入/清理；正式语义评分重放绑定审核材料，比较拒绝遗漏任务及
重用receipt，并区分同执行重评分。生产schema/执行账本不变；初轮数据库恢复证据在
[独立DB复核](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md)中限定为PARTIALLY_VERIFIED。

E3 将 E0–E2 的文件评测基础扩展为可操作的共享核心。业务 PostgreSQL 仍是产品执行权威；评测文件保存冻结执行的引用、观察和新评分，不创建第二个业务账本。当前入口是现有 FastAPI/React 工作台、`scripts/evaluation_core.py` 和原有 Gold 审核 CLI。冻结结果见 [验收](EVALUATION_CORE_V1_VALIDATION.md)、[冻结政策](EVALUATION_CORE_V1_FREEZE.md)。

## 聚焦审计

起点实际为 `codex/v03-e2-system-benchmark`、干净 HEAD `6df1e3e`；E2 实验候选仍为 `e26fe4bd07c73f48ae52e5cb4fa72bdacbd79d0f`。没有将交接文字当作 Git 或收据证明。读取当前 Spec、ADR0033–0036 和公开 Development 收据，未读取私有审计或 Sealed。

| 分类 | 已有能力与处理 |
| --- | --- |
| 已实现并有验证 | Foundation Task/Dataset/Source/Gold/Rubric/Score、ArtifactStore、身份认证、Runner、实际 Runtime Adapter、exact EvidenceResolver、AND/OR 范围覆盖、物理 Citation、请求/费用/UNKNOWN、阶段观察。直接复用 |
| 实现但新用途需收紧 | 原语义评分依赖传入标签；补充 ReviewPlan 全单位分母、批准收据重放、Human 导入绑定、Judge 状态和同版兼容约束。历史函数及旧实验保持原样 |
| 有接口但未真实完成 | Judge Preparation 有盲输入、配对统计，没有真实人工/Judge 标签。增加实际导入、拒评处理、批次统计和审核投影；科学校准保留 NOT_MEASURED |
| 重复或可删除 | 不增加另一套 Runner/Experiment/Gold/Receipt、业务 ORM、调度器或数据库。E0–E2 历史脚本是可复核实验记录，不因 E3 而删除；新操作集中到一个 CLI |
| v1 必须补齐 | ScoreRevision、离线重评分、同版/异版比较、原子语义向量、确定性 Agent 轨迹、Human/Judge 生命周期、只读 Evaluation Workspace 和真实浏览器操作 |
| 延后 | 真正 Agent Runtime、真实 Judge 付费 transport、代表性样本/独立确认、充分样本的统计推断、托管多用户批处理、完整 BI。现有外部执行可通过中立导入边界接入 |

## 结构与数据流

```mermaid
flowchart LR
  F[既有 Dataset / Gold / Manifest] --> R[既有 Runner 与执行收据]
  R --> I[EvaluationInput / Trace 引用]
  I --> G[RAG 规则与语义适配器]
  I --> A[Agent 确定性轨迹适配器]
  H[Gold 审核 / Human 导入] --> G
  J[盲 Judge 请求 / 结构化结果导入] --> G
  G --> S[追加 ScoreRevision]
  A --> S
  S --> C[完整计划配对比较 / 反馈案例]
  S --> W[白名单 workspace.json]
  C --> W
  W --> API[认证与 workspace scope 的只读 API]
  API --> UI[现有 React Evaluation Workspace]
```

| 新模块 | 问题、复用理由、取舍与替换条件 |
| --- | --- |
| `foundation/core.py` | 原 Score 缺少整个评分版本的输入/前序身份；添加薄封套和 Evaluator callable，沿用原 Contract/Score/Store。替代方案是数据库评分表；当前单机本地评测无需迁移，出现正式共享写入需求时再评估 |
| `e2_regrading.py` | 把已冻结的真实 E2 材料接入离线评分，委托原 resolver、ranking 和阶段诊断；拒绝 manifest 漂移。替代重新跑模型会污染原实验，故不采用。其他 archive 格式可增加独立 importer |
| `agent_evaluator.py` | 尚无 Agent Runtime，因此使用纯内存工具目录、权限、状态和可重放轨迹验证尺子。允许 OR 工具和合法不同路径；无外部副作用。真实 Runtime 将提供自身冻结观察和结果校验器，不把此沙箱当产品 |
| `hybrid.py` | 原 Judge Preparation 缺少审核导入、批准绑定、拒评、分歧和批次版本约束；直接复用 ReviewPacket/approve_gold、SemanticAssessment、ReviewMetricInput、CalibrationPair。Provider-neutral 导入边界使 E4 transport 独立授权 |
| `comparison_v1.py` | 旧报告不提供完整计划的跨版本配对。新增的是既有 Manifest/Dataset/Score 的读投影，不可授权执行。保守描述统计优于当前 2 次尝试上的总体推断 |
| `workspace.py` | 原产品 Inspector 面向业务 Run，不能安全浏览忽略目录。严格白名单投影代替原始目录下载；固定文件、大小限制和 scope。未来规模扩大再考虑可查询报告存储 |
| `workspace_review.py` | 导入后的分数与审核状态需要真正进入 UI；新建投影和 ScoreRevision，保存父身份、输入和审核收据，分歧保留 UNCERTAIN。替代直接编辑原报告会破坏可复现性 |
| `platform_run.py` | 将现有能力组装为有限 provider-free 操作，生成版本对象、审核材料、两个 E2 回归和沙箱案例；不是第二套生产 Runner。CLI 保持集中、输出只追加 |

对应测试分别验证单位/版本/输入不变性、真实 E2 离线回放、权限/参数/终态、混合评分缺失与反例、不同口径比较、认证/路径拒绝、实际 CLI 和浏览器路径。详见 [ADR0037](adr/0037-evaluation-core-v1-platform.md)。

## 三种冻结层级

1. Engineering Contract：稳定身份、文件生命周期、可重放执行观察、追加评分、scope/API 和扩展接口。
2. Rubric / Metric：输入材料角色、原子单位、分母、缺失、版本和兼容规则的工程冻结候选；版本对象可运行，科学判别能力仍需 E4。
3. Scientific Validation：当前 Human Gold 0、真实 Judge 0、独立确认未完成。工程冻结不认证语义准确率、样本代表性或 Judge 可靠性。

E3功能未新增业务schema或迁移；首次浏览器隔离遗漏引发的临时schema事故已按验证记录恢复。生产排序、top20、Prompt、Acceptance、成本账本及公开package/API 0.2.0版本没有实现变更。没有增加Kafka、Agent framework、数据库、Redis/Celery调度或托管Evals依赖。
