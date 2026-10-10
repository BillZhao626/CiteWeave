# CiteWeave v0.3.0 Evaluation Foundation — E0

状态：本轮 Owner 授权的 E0 基础实现；规范为 **DESIGNED / IMPLEMENTED，Human Design Review pending**。这是后续评测工作的规格，不改变正式发布身份；最新发布仍为 v0.2.0。正式模型评测、Judge 校准、封存确认和 Agent Runtime 均未授权或完成。

本轮从 `9846007dc8fb77715f18ded05e5fd8357e22c108` 的工作树开始。只调查本次评测相关代码和公开资产，没有重做全仓审计，没有访问 `审计私有/`。历史 Human v6、UNKNOWN 上界及 ec9 PENDING 原样保留。当前未提交的精确源文件字节构成 E0 candidate 身份，不能称为新发布版本。

## 交付与阅读顺序

| 交付物 | 权威入口 |
| --- | --- |
| 实际资产、暴露与审核身份，方法取舍 | [资产清单](V03_EVALUATION_ASSETS.md) |
| 正式覆盖矩阵、样本规模、split / Gold / Judge / 统计治理 | [Benchmark 与治理](V03_BENCHMARK_GOVERNANCE.md) |
| 指标、缺失分母与非独占失败归因 | [指标与归因](V03_METRICS_AND_ATTRIBUTION.md) |
| 源码身份、生产路径、逐执行收据 | [实验与认证](V03_EXPERIMENT_CERTIFICATION.md) |
| 存储、替代方案、迁移影响 | [ADR0033](adr/0033-evaluation-foundation-file-receipts.md) |

这些文档形成一个整体契约。设计接受、Owner 封存材料开封、付费预算和实验执行是不同授权；某个字段写 APPROVE 或某个哈希匹配都不替代人类授权。

## 六层体系与证据边界

| 层 | 测量对象与核心分母 | E0 能力与解释范围 |
| --- | --- | --- |
| L1 | 授权、精确版本、事务、幂等、fencing、取消、UNKNOWN；分母为预登记动作或计划执行 | 复用既有契约和 PG；Runner 核对 accepted bundle 身份并读回。Durable Acceptance 表示完成，不表示答案正确 |
| L2 | 必要证据覆盖、Dense/BM25→RRF→Reranker→Pack 的保留/增加/损失 | 纯评分器以完整 AND 支持组 / OR 替代组计算；分支不强行视作串行漏斗。组件真实 Trace 采集完整度仍需 E1 补齐 |
| L3 | 逐 claim 正确、逐 Gold aspect 完整、claim–evidence 支持、归属、合理拒答/错误拒答/过度回答 | 规则物理验证与外部 HUMAN/JUDGE 标签分离。没有审核标签或校准引用就 MISSING / UNCERTAIN；不调用模型自动填充 |
| L4 | 指代绑定、改写保真、纠正、历史污染、噪声/冲突/反事实/版本/跨分布 | 已实现版本化评分输入；正式新数据、闭环分支和模型 Campaign 未完成。历史12views仅诊断 |
| L5 | 工具选择、参数、依赖、重复循环、终态、安全与任务完成 | **DESIGNED ONLY**。Task.kind=AGENT / mode=agent_task 是保留接口；E0 preflight 与 Conversation 收据转换拒绝执行。没有 Agent evaluator / Runtime / 成绩 |
| L6 | 所有计划、attempt、accepted、失败、缺失、超时删失、阶段耗时、资源与成本 | 基础报告给状态分母、接受/全尝试延迟样本与中位数、已知估算费用及缺项；质量成功任务成本、资源/吞吐 profiling 和尾延迟正式测量为设计后续项 |

Unit、integration、diagnostic、regression、independent confirmation、challenge、real-model benchmark、profiling 各自报告证据类别，禁止跨类别汇成一个 PASS。E0 的 controlled product 不建立真实模型/Judge 质量、真实 Qdrant 检索质量或生产容量结论。

## 冻结顺序与契约

先定义观察及原始来源、可反驳假设、控制变量、指标、硬约束、接受/失败/停止条件，再定义 Dataset / Task / Gold / Rubric，最后冻结 Experiment / certification。运行后不得改任务、指标版本、split、分母、阈值或主要假设；变更产生新 experiment，历史保留。

`src/citeweave/evaluation/foundation/` 的 Pydantic 文件契约使用独立 schema revision、extra=forbid、有限数字与严格状态，不增加业务 HTTP 路由或数据库事实。

| 文件契约 | 必需绑定 |
| --- | --- |
| Task / Dataset | family、source IDs / lineage / correlation、变体、split、暴露、来源版本/hash/许可、难度/轮数/必要证据数；未登记源不能执行 |
| Gold | task、aspect、answerability、审核状态；HUMAN_REVIEWED / ADJUDICATED 必须有独立 receipt reference。引用只是身份，可信审核来源需要 Owner 治理 |
| Rubric / Metric | 指标id+revision+实现模块字节hash；每 experiment 每指标只允许一个 revision，missing 留在计划中 |
| Certification | 实际 Git HEAD + 当前未提交源码、Prompt、新增/删除文件、迁移、部署/锁/API文件；实际 dataset/rubric/fixture/config 哈希由 preflight 核对 |
| Experiment | 预登记 hypothesis、arm 配置差异、task/family/repeat/mode、所有计划执行、数据/Gold/rubric/cert 的精确引用 |
| ExecutionReceipt | 精确计划键及 manifest/cert；Durable conversation/turn/run/acceptance IDs、类型、状态、耗时和artifact hashes。受控 token/cost 不冒充真实 usage |
| Score / ScoredExecution | metric revision、方法、状态、分子/分母/单位、证据引用；score 绑定 receipt 和 rubric bytes |

`preflight()` 验证当前字节及实际结构化输入，检查计划任务/Gold/指标 membership、历史模式和 source inventory；E0 只允许 CONTROLLED_PRODUCT / PROVIDER_FREE_ONLY，拒绝 sealed 与 Agent。外部版本映射必须来自被绑定的 source resolver/fixture，不猜测 DV UUID。Runner 的本地受控 client 证明范围见[实验协议](V03_EXPERIMENT_CERTIFICATION.md)。

`compatibility.load_legacy()` 只读四个明确公开的历史 allowlist。原数据、Gold、分组替代证据和 range 原件不变，输出保留原 SHA；public-protocols 的历史 test 改为新体系暴露 Regression 标签，原 split 不重写。DEV proposal 不自动提升 Human Gold；旧 Human approval loader 和已冻结的 Judge/Rubric 继续按旧契约使用。`ranking_compatibility()` 委托旧指标，包含 empty Gold/去重语义回归测试。

## 报告与统计

聚合首先校验 receipt 精确属于计划、manifest、certificate、arm/task/family/repeat/mode，再校验 score 指向同一 receipt / rubric / metric version。重复、额外、错绑定记录拒绝进入报告。没有 receipt 的计划为 NOT_RUN，已有 UNKNOWN 继续为 UNKNOWN；失败/UNKNOWN 不允许 MEASURED 或 N/A 的质量评分。

每 arm 显示 planned / attempted / accepted / not_run 与每指标 measured / missing / uncertain / invalid / N/A。`known_unit_denominator` 保留已知缺失评分的单位分母，`denominator_missing_executions` 显示尚无单位分母的计划数；`observed_micro_value` 仅在实际测得子集的计数上计算，不能代表全部计划。同时报告测得执行均值与等权 family 均值、已测/计划 family 数，避免更多 views 的 family 支配结论。`complete` 只表示没有缺失评分，不等于质量 PASS。N/A 只能依据运行前定义的领域适用性，不能把难样本或失败改为 N/A。无需一个综合分覆盖安全、正确性和成本。

配对保留 task/family/repeat/mode 和双方缺项；同一指标/版本/单位的 accepted scores 可计算 candidate-control 差值，同时保留双方分母。输出 claim 数不同并不导致差值被伪装为缺失。来源独立性、arm随机化、盲审、family/来源簇 bootstrap 等统计方法见[治理](V03_BENCHMARK_GOVERNANCE.md)，E0 只输出描述性配对，不输出胜者/置信结论。

受控 profile 中 provider_calls=0、token/cost=None。数据库中的合成 accounting 是链路验证观察，不是模型消耗。未知费用保留 cost_missing；known_estimated_cost 只表示已知子集，不是完整总账。cost_per_successful_task 当前为 None：需要预冻结的语义成功定义、完整质量审核和包含失败/重试的全部真实费用后才能实现。估算费用不能称实付账单。

## 非付费入口与验证

从项目虚拟环境执行，输出必须为全新 ignored 目录：

```powershell
.venv/Scripts/python.exe scripts/evaluation_foundation.py --output .runtime/evaluation/e0/example
# 可选：本项目本地 PostgreSQL 已可用；创建/迁移/删除 UUID 测试数据库。
.venv/Scripts/python.exe scripts/evaluation_foundation.py --output .runtime/evaluation/e0/product-example --product-path
```

第一条冻结实际代码、fixture 依赖与配置，生成 NOT_RUN/MISSING 报告和删除必要证据的组件反例，不调用业务模型。第二条只运行真实 FastAPI / ProductionRuntime / PostgreSQL 的受控测试，注入 FakeModel、MockTransport、SyntheticAccounting；不加载真实检索模型，不访问 Qdrant/Redis，不迁移应用数据库，不启用 provider。产物包括每个真实 durable Run 的原始公开 readback；它们与 diagnostics experiment 分别标识，不能把测试成功拼成 benchmark 成绩。

测试首先建立缺失模块 RED，再实现规则；独立审阅另外复现来源别名泄漏、内部 sealed 泄漏、缺 source inventory、UNKNOWN N/A 洗白、claim 分母不同比较、主要指标 revision 歧义、序列化失败空文件等行为 RED。反例涵盖必要 Evidence 删除、物理有效而语义 FAIL、来源/版本/授权替换、Judge 缺失/不确定、计划缺项、Prompt/产品源码新增修改删除、UNKNOWN 与 lost POST receipt。具体当前结果在 [HANDOFF](../HANDOFF.md)；失败日志与完整 receipts 仅保存在 ignored `.runtime/evaluation/e0/`。

文件存储先序列化再 exclusive-create，拒绝覆盖历史和路径逃逸；无新增 schema/migration/service。中途磁盘失败的部分文件需隔离并记录失败，不把这个文件层宣称为业务账本或 crash-atomic publication。业务 Acceptance / Provider accounting 权威仍为 PostgreSQL。

## E1 / E2 精确停点

E1：Owner 审阅本规范/ADR/公开开发样本范围；补齐有限的真实组件 observation adapter 与 SourceRange→产品不可变 DV/Span 映射、审核 Gold；生成盲审 packet，校准 Judge（模型版本、prompt/rubric hash、人工二次评分、关键错误漏检/不确定/分歧回流），冻结非付费或另行有限付费身份/预算/期限。先公开 Development diagnostics，再固定 Regression。E0 不自动执行任何这一阶段。

E2：在 E1 单独通过后，Owner 管理新的未见来源/任务连通分量，批准 sealed 开封边界、独立审核 Gold、固定候选和完整配对计划，并另行授予每 provider/Judge 的有限预算、calls/tokens/cost/deadlines。执行正式 Confirmation 与跨结构/领域 Challenge，保留全部失败/UNKNOWN/缺失与来源簇不确定性，条件不足不输出总体结论。Agent 的20families仅未来矩阵预留，必须另立 Runtime/task-safety 规格和授权。

完成 E0 后停止；不自动提交、push、创建 PR、发布、执行 E1/E2，或调整检索/Prompt/默认 runtime policy。
