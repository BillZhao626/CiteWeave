# CiteWeave v0.4.0 — Production Reliability & AgentOps

2026-10-12，规划状态：**PROPOSED，未实现，所有性能数字是验收目标**。
输入为当前源码、[RC 执行计划](V03_RC_EXECUTION_PLAN.md)、既有 M1/M2/M3
可靠性与并发记录，以及本轮 RC 实测报告。目标岗位为杭州 AI 应用研发、Agent
工程、AI 平台和后端研发。当前授权材料没有完整 JD，仓库公开文档也未找到
可核验的岗位原文；下述映射依据 Owner 指定能力画像，不推断任何公司的拒绝原因。

版本优先补足“可测、可恢复、可解释、可重复部署”。保留 PostgreSQL 业务权威、
Qdrant 可重建、Redis 可恢复通知、Celery、LocalBlobStore 和现有 Evaluation Core。
不在本轮加入整套 v0.4 实现。里程碑次序以风险和依赖决定，日历工期待基线后估算。

## 交付顺序与验收合同

| 顺序 | 实际问题与源码入口 | 建议交付 | 可测验收及回归 | 岗位证据 |
| --- | --- | --- | --- | --- |
| P0 / M0 版本治理和可复现环境 | 集成测试长期离线排除；旧 smoke 固定 schema；默认 runtime 显式注入，安装成功不等于 Agent 可用。`scripts/check_release.py`、`scripts/smoke_release.py`、`deploy/`、`database_safety.py` | 将本轮逐例风险清单固化为 provider-free CI job；明确受限 RC surfaces、迁移/回退和授权启动方式 | clean checkout 锁定安装、API/TS 一致、全部 Release Critical 无未解释失败；新环境前后资源差分精确；首次失败/修复复验均保留；权限反例零泄漏 | CI 工件、可独立执行的复现命令、安装/升级/恢复报告 |
| P1 / M1 并发与瓶颈基线 | 同步 SQLAlchemy、HTTP 模型调用与有限连接池；旧 M3 为合成模型，不能代表 GPU 或 Provider。`api.py`、`db.py`、`conversation_runtime.py`、`model_client.py`、`structural_retrieval.py` | 冻结分层负载合同、阶段计时和资源采样，先测再作单因素优化 | 同硬件/版本/数据/负载三次复验；在选定可持续负载下 p95 至少降低20%或成功吞吐提高20%，另一指标退化≤5%；非预期错误<1%，授权/一致性错误0；不满足则记录无收益，不合并优化 | before/after 原始样本、火焰图/SQL plan、瓶颈归因、有效性说明 |
| P2 / M2 长任务故障闭环 | 已有幂等/fencing/UNKNOWN 工程证明，摄取的真实 broker/worker 中断需扩大有限覆盖。`ingestion_state.py`、`celery_app.py`、`worker_runtime.py`、`provider_phases.py`、`agent_service.py` | 原状态机上补 checkpoint 可读诊断、一次性人工恢复入口和有界对账，不新增账本 | 摄取分阶段 kill、重复投递、Redis 重启和 Qdrant 部分写入各3次；同键有效版本/最终结果最多1；READY 前不可见；旧 attempt 永不发布；有已派发不确定 Provider 时新调用0；全部资源归属与恢复可证 | 故障矩阵、真实进程 kill receipts、DB/外部索引差分 |
| P3 / M3 AgentOps 观测适配 | A13 工具 timeout 缺细分计时；现有 Trace 有身份但缺统一跨 HTTP/队列关联。`operational_trace.py`、`runtime_observations.py`、`agent_service.py`、`trace.py` | 可关闭的 OpenTelemetry 适配 + 结构化安全日志 + 分阶段指标，引用原 Run/Phase/Event | 每个测试请求可关联 request→execution→phase→tool→citation；故障类型覆盖100%计划项；已知秘密扫描0；exporter 断开不阻断业务；固定负载观测开销p95≤5%；缺失与采样显式标记 | 本地 trace 示例、指标 dashboard、导出中断回归、开销对比 |
| P4 / M4 单机受控交付 | Docker 镜像与 Windows gateway 分开；非 Windows/CPU-only 未完整证明；当前无灰度自动化。`deploy/`、`migrations/`、`.github/workflows/ci.yml`、`backup_restore.py` | 可复现单机部署、版本化配置、迁移前备份、受控停机升级、读回与恢复演练 | 连续3次新装/升级/回退；表/授权/已接受答案/引用/原文哈希一致；零远程付费；目标测试集 RPO=0，目标恢复≤15分钟（测得后才宣称）；镜像/锁/报告同 SHA | 可操作 runbook、镜像 digest、恢复时间线、失败保留 |
| P5 / M5 持续质量与安全回归 | Human0/Judge 未校准；引用合法不等于任务成功；复杂研究仍缺稳定证据消费。`evaluation/foundation/`、`agent_closure.py`、`agent_research.py` | Trace→归因→反例→修复→同条件比较→Release Gate；小规模真实 Owner 标注和独立留出任务 | 开发集与留出集独立身份；实际输出全 claim/aspect 分母；计划10份实际答案、2名独立评审及仲裁；Judge 至少20个真实配对，给混淆矩阵/分歧/区间，不用小样本宣称认证；权限反例0越权，注入失败逐例保留 | 标注 provenance、校准报告、可复核反例和 release quality gate |

P0 先于所有优化；P1 产出瓶颈后才选异步/批处理/缓存；P2 与 P3 可在边界冻结后独立交付。
P4 使用 P0/P2 的恢复合同，P5 复用 E3，不等待科学认证才能交付普通工程。
P5 真实评审依赖实际人员与新实验授权，不能由 AI 自动补齐。

## 并发实验设计

每次实验先保存 CPU 型号/核心、RAM、GPU/VRAM/驱动、OS、Python/Node/包版本、
Docker 限额、服务镜像 digest、schema head、模型文件 SHA、源码/配置/数据 manifest。
现有文档的16GB RAM/8GB VRAM是历史参考，不当作新测硬件事实。
固定原创 fixture 与已授权公共来源；固定文档版本、child 数量、查询集合、随机种子、
命中比例和页面复杂度。发布任何数据须另行逐项许可审核。

三种独立负载，不把合成 Provider 改善说成真实 LLM 提速：

| 负载 | 真实组件 | 测量目的 |
| --- | --- | --- |
| L1 API/DB | FastAPI/HTTP、PG，确定性 Provider/检索 | event loop、线程池、连接池、锁、事务与 SQL |
| L2 本地检索 | L1 + Qdrant + E5/BGE，模型预热和冷启动分开 | 编码/召回/RRF/精排/Pack、CPU/IO/GPU排队 |
| L3 受限真实 Agent | 已授权少量真实模型、实际工具和账本 | 输入消费、最终支持性、请求/成本/延迟；不作容量推断 |

闭环并发1/2/4/8/16，另作开放到达率1/2/5 requests/s；每档20次预热，
稳定测量5分钟、三次重复，遇到预算/资源/错误阈值提前停止并保存截尾。
用单调钟分别记录 enqueue→start、端到端、成功结果 GET、失败终止；所有尝试均进分母。
报告成功吞吐、p50/p95、排队占比、超时/拒绝/UNKNOWN、实际在途数与 RSS/CPU/GPU。
p99 在少于1000样本时标为不足；开放负载保留排队时间，说明协调遗漏风险。

PG 记录 checkout 等待、在用连接、事务时间、SQL次数/耗时、`pg_stat_activity`
wait_event/锁等待，固定 pool_size4/max_overflow2/timeout5s 基线。外部 IO 不跨业务事务。
Qdrant 分别计网络、dense/sparse与合并；RRF 是本地计算；BGE 记录 admission、batch大小、
等待/推理/VRAM，先比较batch1/2/4和并发1/2，不以无界异步堆积掩盖瓶颈。
各阶段存在包含关系，不把 SQL/事务/总阶段时间重复求和。

本轮新增诊断把USGS本地失败定位到原子证据绑定/Pack累计2秒期限：一次原子绑定约5.38秒，
Qdrant约87ms、BGE约1.90秒已完成；另一次带剖析的绑定约1.65秒，其中当前线程CPU约1.41秒。
Box几何校验是观察到的CPU热点。原付费失败缺少阶段证据，仍不能确认同因。
P1应先分别量化数据fetch/JSON解码、Pydantic几何校验、GC和主机竞争，再选择局部无语义变化的
优化；必须证明span/box/源版本/权限校验逐项等价。不能直接删除校验或扩大期限作为性能结果。
本轮5/6与1/2的探针成功率只是有限诊断分母，不能作为生产SLO或容量基线。

FastAPI 保留混合同步/异步：阻塞库进入同步路由或受控线程任务；异步调用必须使用实际
awaitable 客户端，禁止在 `async def` 中直接做同步数据库/HTTP 推理。
只有 L1 证明线程瓶颈且迁移收益超过维护成本，才局部引入 AsyncSession；每线程/任务独立
Session，事务边界、锁与 Acceptance 原子性不变。[FastAPI 官方说明](https://fastapi.tiangolo.com/async/)、
[SQLAlchemy Session 并发合同](https://docs.sqlalchemy.org/en/20/orm/session_basics.html)。

缓存先测命中空间：只缓存可重建的不可变版本/模型身份/查询配置结果，并包含 workspace、
授权 scope、版本、profile、模型和 tokenizer hash。授权判定/READY 与最终提交继续读 PG。
禁止跨租户答案缓存，禁止用 TTL 代替权限失效。Redis失效走有限降级；先比较进程LRU与Redis。
Provider 使用既有容量预留、每workspace/全局有限并发和429 backoff；未授予的并发提高不执行。

## 长任务恢复合同

| 阶段 | 重试与恢复边界 | 可复核证据 |
| --- | --- | --- |
| Blob/解析/本地编码 | 对内容hash与attempt幂等；有限次数/绝对deadline；确定性输入错误直接终止 | blob/canonical hash、lease、fence、阶段错误 |
| Qdrant写入 | attempt独占collection；允许重建自有失败attempt；只在PG READY后暴露 | point清单/config/count与PG index绑定，过期attempt读写拒绝 |
| Redis通知/Celery重复投递 | broker可丢可重复；PG outbox/lease决定有效执行；外部发送不持锁 | outbox、claim、heartbeat、重复/worker-loss演练 |
| Provider派发前 | 仅证明未派发或明确拒绝时按现有限额重试；先预留全部容量 | RESERVED/KNOWN_NOT_SENT与明确HTTP分类 |
| Provider派发后无确切结果 | UNKNOWN，保留费用风险；不自动重派，不从年龄推断失败 | request hash、DISPATCHED、尝试身份、原始终态 |
| 已完成但未Acceptance | 保守收敛，按已有合同处理；不得伪造结果发布或第二次调用 | 完成收据与原子提交/事务失败记录 |
| Worker恢复/人工介入 | bounded batch、只修已证明自有资源；显式授权，不无穷reconcile | 前后状态、operator action、无额外send证明 |

`acks_late` 允许崩溃时重复执行，因此必须靠业务幂等/fencing证明有效结果，而非宣称物理
exactly once。[Celery 官方任务合同](https://docs.celeryq.dev/en/v5.5.0/userguide/tasks.html)。
Agent checkpoint 复用现有 AgentRun Trace/ProviderPhase；是否持久化额外恢复字段需 ADR
和 Alembic，不能新增第二套 execution ledger。中断远程请求不等于撤销计费。

## AgentOps 与可观测性

采用一个相关身份映射：HTTP request_id → workspace → Conversation/Agent Run →
ProviderPhase/transport attempt → tool call_id → EvidenceSpan/DocumentVersion。
workspace/Run可出现在受控日志中；指标label不得包含无限UUID、问题、quote、凭据或完整URL。
已持久化业务Trace继续作为审计权威，OTel span保存关联键与耗时，不复制全文证据仓库。
[OTel 机制说明](https://opentelemetry.io/docs/specs/otel/overview/)。

阶段指标：API admission/DB pool与SQL/history/interpretation/retrieval/rerank/Pack/
LLM first byte及total/validation/commit/tool queue及execution；UNKNOWN/known-not-sent/
denied/format/citation/input-budget错误分别计数。Token cache hit/miss、估算/风险预留/账单
三列分离，Worker heartbeat/lease age、队列积压和缓存命中显式采样。

本地先用控制台/文件安全导出；Collector和后端另行按部署需要启用。
首版告警：任意越权或秘密泄漏立即阻断；UNKNOWN新增需处理；过去5分钟超时>5%、
队列等待p95超过总deadline一半、pool等待p95>500ms时告警。阈值是初始提议，
基线后修订并版本化。exporter失败只丢带标记的遥测，绝不阻止 durable commit。
质量退化用同版 Evaluation ScoreRevision 比较，并保留 missing，不从HTTP200推断成功。

## CI/CD 与受控升级

普通PR：锁文件安装→lint/format/type/生成契约→offline→自有PG critical→真实本地
Qdrant smoke→前端build/browser→秘密与许可证检查→镜像SBOM/依赖漏洞报告。
GPU/真实公共语料与付费任务是显式人工调度job，不能把秘密放到fork PR或默认 CI。
外部漏洞库不可用时标为UNAVAILABLE，禁止宣称依赖无漏洞。

发布候选冻结 commit/lock/image digest/schema/config；在空测试环境装旧版本，导入原创
版本与已接受结果，备份PG+blob与manifest，停写，升级，读取旧引用和权限反例，
再验证回退。首版采用受控停机，维护窗口和不可逆迁移写入变更说明；不声称零停机灰度。
可回退旧二进制时先证明兼容；否则恢复经验证的整套备份，不随意downgrade删除账本。
发布/Tag/Push始终需适用授权，本路线不产生授权。

单机 Compose 足以作为首个交付目标。Linux/CPU-only 或容器GPU gateway必须独立测，
不能由Windows通过外推。演示脚本使用原创PDF、明确合成或真实Provider标识、资源上限和
一键停止自有资源；默认不开付费、不启用实验Agent、不碰旧RAGFlow。

## 质量反馈与安全

实际Trace的失败先按授权、来源、召回、Pack、省略、协议、引用、语义、完整性、transport
分类，写可证伪假设与最小反例。回归输入绑定原SHA，修复用新实验身份；旧答案不改。
Owner 开发评分可以非盲，但身份/时间/曝光声明真实；独立Human需要实际不同人员与声明。
Judge评估分别检查aspect必要条件、否定/例外、机构归属、原文offset和实际context；Gold
只用于评估，不进入生产selector。保留遗漏、拒评和INVALID，报告精确分母。

独立留出任务至少覆盖不同来源、规范正反条件、partial answer、exact quote、恶意tool
notice与跨workspace/version边界。来源变化/不同模型backend alias需重建比较身份。
当前6任务小pilot不能成为泛化证明。支持性与完整性须看实际模型输入和最终答案，
EvidencePack存在并不足够。费用/质量基线变化触发人工review，不自动循环付费调参。

## 技术逐项取舍

| 技术 / 决策 | 项目问题与建议实现 | 替代方案 | 性能、安全、维护代价 | 替换或增加条件 |
| --- | --- | --- | --- | --- |
| React / TypeScript：采用并保留 | 已有真实工作台、引用和Trace；Pydantic/OpenAPI生成类型，Query状态恢复，清晰实验边界 | 服务端模板可简化只读页，但不能平移现有复杂交互 | bundle/状态恢复/浏览器兼容测试；token不可进入构建 | 简单只读导出用静态HTML；有测量的bundle瓶颈再拆包 |
| FastAPI：保留 | API-first和现有认证；先查同步IO边界，局部async | Django适合更多后台业务，但迁移当前领域流代价高；全async并非默认更快 | 线程池/loop阻塞、请求取消与事务边界 | L1证明调度瓶颈并有收益才局部迁移async客户端 |
| PostgreSQL：保留权威 | 状态、授权、Acceptance、ProviderPhase；pool/SQL/锁测量 | Redis或Qdrant不能替代事务权威；新增第二DB增加一致性成本 | 连接/锁/备份容量；迁移必须Alembic | 实测容量持续不足先SQL/index/pool，再评估读副本，不能分拆原子提交 |
| Redis：保留broker，缓存暂缓 | 通知可恢复；缓存仅在P1证明收益后且scope/hash完整 | 进程LRU更简单；PG可做小规模outbox通知 | 失效/隔离、内存淘汰和队列可用性 | 测得共享热点和足够命中率再增加缓存；不能存业务唯一状态 |
| Celery：保留 | 长摄取、有限worker与PG lease；补真实kill/重复投递 | 进程队列简单但恢复弱；工作流服务更重 | at least once、prefetch、公平排队、visibility timeout | 现状态机无法表达确切需求且迁移可证明时再评估替代 |
| Qdrant：保留 | 现dense/sparse与attempt隔离；查询计时/可重建验证 | pgvector可减服务，但需同数据召回/延迟/成本比较 | 独立容量、payload过滤、版本一致；不能先暴露未READY | 小规模实测证明PG内检索更优才迁移；冻结offset与citation identity |
| OpenTelemetry：P3采用适配 | 跨HTTP/worker诊断不足；沿用业务Trace关联，opt-in exporter | 仅结构化日志可先定位，但跨边界关联较费工 | sampling/基数/敏感数据/导出开销 | 多服务排障需要与P1开销门禁通过后启用；小部署不强制Collector |
| Docker：保留 | 单机隔离部署/镜像身份；修smoke与恢复runbook | 原生venv适合GPU开发但环境漂移更大 | 镜像磁盘/驱动/锁定base更新；volume不能全局清 | 跨平台GPU实际验证后扩展容器模型服务 |
| CI/CD：P0/P4扩展 | 当前离线与真实服务门禁分离；artifact关联源码SHA | 手工命令仍作本地fallback | runner成本、外部漏洞库、secret上下文 | 足够稳定后增加受控环境promote，正式发布仍需授权 |
| LangGraph：暂缓 | 当前4决策/6工具有限loop已有PG持久性；预算问题无需换框架 | 保留现runtime可减少重复状态/checkpoint | 第二套state/checkpoint迁移、调试、框架依赖 | 确需并行DAG/人工中断且现模型表达不了，先ADR与一致性迁移证明 |
| MCP：暂缓 | 现3个本地只读工具覆盖验收；不解决证据消费 | typed adapters保持更窄权限 | 外部tool信任、身份授权、版本变更和注入面 | 有具体跨应用需求与精确授权后增加单个read-only adapter；保留原scope验证 |
| Skills：按具体工作流采用 | 开发/交付可复用操作指令；不是生产执行账本或能力认证 | 仓库runbook/typed CLI更可测试 | 指令漂移、版本/来源与授权继承 | 重复人工流程可明确输入输出与审计时版本化，不把JD关键词当需求 |
| Memory：暂缓新组件 | 已有Conversation state/history，不能替代Current Evidence | 现有accepted-state投影与显式相关性 | 隐私、过期/纠正、跨scope泄漏、事实污染 | 跨会话长期偏好有真实用例再设计TTL/删除/纠正与独立权限；原文事实仍重新检索 |
| Kubernetes：暂缓 | 当前单机可控交付尚需完善，未测多节点容量 | Compose与有限进程足够首版 | 运维/安全/存储/GPU调度/回退复杂度 | 明确多节点高可用/SLO与容量需要、有维护预算并完成单机门禁后再评估 |

## 简历与作品集成果定义

可以展示的是可复核工程结果：本地可复现安装及受限RC决策、同负载吞吐/延迟改善、
真实worker-loss有效结果幂等、UNKNOWN不重派、跨阶段安全观测、迁移/恢复演练、
实际答案标注与回归体系。每条成果附源码SHA、硬件/数据/样本/失败分母及复现入口。
尚未执行的20%/15分钟等目标不得写成已实现；合成Provider、AI开发评分和Human空缺
必须随结果显示。未经认证不写“生产级、高并发、科学Benchmark通过、通用注入免疫”。
