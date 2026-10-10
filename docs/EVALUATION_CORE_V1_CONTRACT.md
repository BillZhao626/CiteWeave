# Evaluation Core v1.0 — 数据与执行契约

E3-Final补充（rubric/metric@2）：同一metric/rubric/Gold id+version不得更换bytes，
同执行的不同ScoreRevision在比较中明确标记SAME_EXECUTION_REGRADING，不能算独立系统。
比较投影保留每个Dataset任务且不得重用执行receipt计作两次repeat。
Gold批准产生独立reviewed版本；初始Human导入须独立盲审。
正式语义MEASURED在regrade边界重放实际ReviewPlan/ReviewImport并复算对应分数，
检查task/execution/Gold/rubric/output/evidence/segmentation；仅status与hash引用不足。
Human身份真实性仍须Owner custody，工程代码不能代替真人证明。
见[最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md)及ADR0038；原v1收据不变。

本契约以原 [Evaluation Spec](V03_EVALUATION_SPEC.md)、ADR0033–0036 为基础，只冻结 E3 增量。所有模型沿用 Pydantic `Contract(extra=forbid, frozen=True, allow_inf_nan=False)`；嵌套对象在边界重验，canonical JSON（排序、UTF-8、换行）SHA-256 绑定内容。属性冻结本身不等于深层不可变，因此评分前后另行检查 input digest。

## 身份与生命周期

| 对象 | 身份与规则 |
| --- | --- |
| EvaluationTask / DatasetVersion / SourceIdentity | 沿用 Task/Dataset/Source；RAG/AGENT 共用。Source 版本/许可/hash，family/source_groups/correlation_keys、variant_of、split/exposure 保留。重命名不能消除关联或把暴露材料变成 Sealed |
| GoldRevision | 沿用 Gold。PROVISIONAL → 实际 ReviewPacket/ReviewDecision/HumanReviewer 收据重放 → HUMAN_REVIEWED 或 ADJUDICATED 新版本。Gold 适用 task/rubric/source 范围必须一致；不覆盖历史 Gold |
| RubricVersion | 沿用 Rubric；`rubric-core.json` 含精确 MetricDefinition 引用、critical_errors、review_policy 的原子判据和缺失政策。核心 rubric@1 是候选工程口径，不是人工认可的科学结论 |
| MetricDefinition | id/version、R1–R5/A1–A5、单位、明确分母、方向、任务适用性、方法证据等级、实现 hash。Score 的 metric_id/revision/unit 必须匹配本次计划 |
| ExperimentManifest / ExecutionReceipt / EvaluationRun | 沿用既有对象与 Runner。Core 不获得付费或恢复授权，ExperimentView 是读投影。请求、已完成费用、UNKNOWN、Not Run 不因重评分改变 |
| Environment / EvaluationInput | 环境 id/version/kind、scope、来源/工具目录/终态引用、REAL_E2 或控制类型；绑定原 task、execution、Gold、输出、Trace 与额外材料。ACCEPTED 必须有 output/trace；禁止 Sealed 输入 |
| Trace / Observation | 沿用 ComponentTrace、Runtime 观察；AgentTrace 增加逐步调用、状态前后 hash、依赖、消费、idempotency key、结果和终态。真假结果靠重放/校验，不靠最终文字 |
| ScoreRevision | 新 id/version、原 execution/task/input、rubric/gold/metric 引用、每项 Score、previous 与 differences；必须新身份，独占文件创建，不改原评分/输出。无综合分 |
| Assessment / ReviewDecision | 沿用 SemanticAssessment/ReviewMetricInput 与 Gold 决定，新增 ReviewPlan/StructuredGrade/ReviewImport。每次导入绑定精确 plan hash 和原子 unit ids；遗漏标签保持缺失 |
| FailureAttribution / ComparisonReport | 既有 stage findings 加 FeedbackCase：失败 → 诊断 → 可证伪假设 → 回归 → 对比 → 验证。产品修复未执行。比较保持完整计划、缺失、family/cluster/strata |

## 执行、评分与结果状态独立

业务 ACCEPTED 说明产品提交了最终结果；不意味着语义通过。沙箱 ACCEPTED 表示确定性执行收据完整，Task Success 单独评分。UNKNOWN、FAILED、NOT_RUN 等可测运行完成性或实际成本，不能产生 MEASURED/N/A 的质量成绩。

评分状态使用既有 MEASURED / MISSING / UNCERTAIN / INVALID / N/A。MEASURED 是定义单位上的观测；PROVISIONAL 的范围测量必须同时显示证据等级，不能解释为 Human 支持性成绩。零适用单位才可 N/A；缺 Trace、缺输出、缺标签、Judge 拒评不能 N/A。定义范围之外的指标拒绝进入 ScoreRevision。

Evaluator 接口为 `EvaluationInput -> tuple[Score, ...]`，由 `regrade` 统一检查输入不变性、任务适用性、单位、metric membership、状态和前序 execution。RAG adapter 委托实际冻结材料；Agent adapter 执行/重放纯内存目录。新任务类型通过同一输入/ScoreRevision/Store 接入，不需另造 Runner 或账本。

## Human / Judge 生命周期

ReviewPlan 列出所有原子 Claim、Necessary Aspect 或任务/会话单位。claim 类指标不得删减 claim 分母，完整性不得删减 aspect 分母。Gold-only 没有实际 Accepted 输出，不能伪造模型评分对。

Human 导入须有 reviewer、owner_attestation 引用、时间、盲审声明；作者不能自充独立 Human。身份真实性是 Owner custody 边界，JSON 不能证明某人确实审阅。两名不同盲审者的分歧保存；第三人仲裁绑定两个确切导入并覆盖全部标签。workspace-refresh 保存新输入、评分、审核引用、分歧/仲裁状态和父投影；分歧仍为 UNCERTAIN。

JudgeProviderAdapter 是可执行的中立结构化结果导入器，E3 无 HTTP 调用。JudgeIdentity 绑定 provider/model/version/prompt/rubric；真实外部结果必须引用原外部 accounting receipt。结果 SCORED / INVALID / REFUSED / UNAVAILABLE 与质量分独立，非 SCORED 不得夹带 assessment。原始 Provider body 不进入 API或安全错误；只保留 hash/分类。64KiB 输出上限不是付费预算。

`judge-request` 导出盲输入、同版 rubric、实际 context/cited excerpts、独立 source reference 和输出 schema。只发送该材料，不能发送含 Human 标签/批准声明的整个 ReviewPlan、ReviewImport 或旧评审。source reference 可帮助事实正确性，不能冒充实际 generation context。

## 离线重评分与比较

原 execution 不变，新 ScoreRevision 绑定新标准和前序评分；重新分段、Gold/Rubric/Metric 变化均需新身份。离线补不出的材料保持 MISSING，不重新生成。工作台刷新也输出新目录，由操作者显式切换配置。

比较键为 task/repeat/mode；task/source 内容、execution kind、Gold/Rubric/完整 metric refs 必须一致。固定历史前缀与 closed-loop 独立。变化标准需双方同版重评分后再比较；即使相同 task 名称，也不能忽略版本。仅 Accepted 且同单位 MEASURED 项计算 paired delta，缺失/UNKNOWN 保留在完整计划。

API 固定 `GET /v1/evaluation-workspace`，复用认证与 workspace UUID；不接受文件路径参数。未配置/无效投影 503，scope 不匹配 404，未认证 401。固定 workspace.json、4MB 上限、拒绝 symlink/junction/额外字段；原忽略目录没有文件服务路由。

Gold-only workspace refresh 重放批准并核对 exact Task/proposed Gold 引用，执行状态及旧分数不变。TaskView 明确区分当前 Gold 与 score_gold，防止审核标准变化被当成旧评分升级。合成审核不进入真实 Human 计数；外部 Judge result 引用与物理 call count 独立，无法观察后者则 MISSING。
