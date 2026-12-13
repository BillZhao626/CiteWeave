# CiteWeave Memory 面试练习

## M1 收尾：按 F2 / F4 讲真实工程证据

2026-12-13。框架采用作者本次给定的定义：F2＝定位→需求→取舍→边界；
F4＝现象→定位→验因→修复→验证。最终量化结果、完整回答和采用决定见
[M1 收尾报告](M1_MEMORY_CLOSURE.md)。下面的源码都是本项目当前实现，
不把历史召回、状态合法、物理引用正确或页面展示当作回答质量证明。

收尾结果：冻结 Memory Strict **2/4→2/4**，净改善 **0/6父案**，决定 **HOLD**。
定点 L01/16 真实恢复/利用 False，但浏览器撤回后的下一轮仍未发布。43次请求完成，
保守安全费用¥0.818150，五个余槽封存。面试中应同时讲清这项收益与没有过采用门槛的事实。

| F2 技术选型 | 定位 | 需求 | 取舍 | 边界 |
|---|---|---|---|---|
| 持久 Memory | [Conversation / Acceptance](../src/citeweave/conversation_models.py) 和 [发布事务](../src/citeweave/conversations.py) | 记住用户明确设置；更正、撤回、回返后仍能说明当前值来自哪里 | PostgreSQL 保存权威事件和状态；Working State 是可重建投影，模型上下文只是一轮输入 | 不是模型 KV Cache；未做跨用户、跨会话自动共享 |
| 状态选择 | [exclusive roles](../src/citeweave/state_use_contract.py) | 继承值、识别更改目标、恢复合法旧项不能混为一件事 | inherit / replace / invalidate / restore 使用互斥的原生角色，校验后才物化 | replace / invalidate 只需身份，不授权继承旧值；模型声明不是已提交状态 |
| 纠正与恢复 | [原键恢复](../src/citeweave/state_restoration.py)、[替换](../src/citeweave/state_replacements.py)、[reducer](../src/citeweave/conversation_history.py) | True→False 的更正、主题切换后原键恢复、明确撤回后不复活 | 保留原始来源、原键及改变来源；区分 ACTIVE、RETIRED_RESTORABLE、INACTIVE_NOT_RESTORABLE | 可恢复资格不等于当前问题相关；被替换或撤回的旧别名不能成为后备值 |
| 长会话上下文 | [PG 有界读取](../src/citeweave/conversation_history_pg.py)、[选择与投影](../src/citeweave/conversation_history.py) | 控制历史成本，同时保留状态来源和完整纠正关系组 | Recent 是候选；Relevant 是实际选择；状态提供当前任务前提，当前文档支持技术事实 | 召回率提高不等于正确利用；本阶段不重新优化文档 Retrieval |
| 输入组织 | [decision_first_messages](../src/citeweave/decision_context.py) | L01/16 已有合法 False，却被模型忽略 | 保留完整 JSON、冲突和原系统契约；把当前任务与状态提前，并用最终决策检查连接对象、值、来源和角色；不增加模型阶段 | 是有实际失败依据的单次输入修正，不是自动挑值器；默认仍关闭，是否采用由冻结回答对照决定 |
| 可观察性与预算 | [Context Inspector](../src/citeweave/context_inspection.py)、[本次启动器](../benchmarks/cw01_closure.py)、[累计预算测试](../tests/test_cw01_budget_boundary.py) | 能核对真正发送的输入、原生决定、最终回答和费用；旧授权不被重新使用 | 使用同一个追加账本累计开发、确认和浏览器请求；COMPLETED 按可证明 usage 结算，UNKNOWN 保留风险并阻断后续派发 | 48 次 / ¥1.50 是本次总上限；旧 277 次及余量封存；估算和保守上界都不是供应商账单 |

**F4 故障故事：合法 False 已可见，回答仍不知道当前配置。**

1. **现象。** 历史 L01/16 对“回到 release gate，XPASS 现在是否使套件失败”
   给出 strict/default 两种条件，并称实际配置未知。完整实际输入中已有更正后的 False。
2. **定位。** 顺序检查 offered → 原生 Interpreter → 校验/物化 → Writer 实际上下文
   → 回答/发布。初版 decision-first 的新原生输出仍是 shift / none / 空 state_uses，
   说明仅把状态移近开头不足以保证语义绑定。另一条精确旧 wire 的新基线发明了未提供
   的导航别名，在现有校验处停止，不能算作有效状态使用或可用回答。
3. **验因。** 比较真实请求和响应哈希；新基线请求与原先 L01/16 完全相同，保留模型
   非确定性的实际差异。区分语义失效和另一个空索引的环境故障：后者只做既有资源恢复，
   不改文档检索算法，也不拿失败的快速响应当延迟收益。
4. **修复。** 只使用一次主要修正：在原系统契约末尾要求先辨识当前对象，False/0/disabled
   是有效值；返回时同时声明原 ID、实际来源、return 和 required；撤回与替换只用目标身份；
   不发明来源或导航别名。没有改 reducer、来源守门、Writer 或旧模型输出。
5. **验证。** 新实际产品回答明确应用 `pytest xfail(strict=False)`，原生 restore_value
   只选择合法来源，Acceptance 在原 key 下激活 False；完整 Writer 输入和输出均保留。
   这只证明一个已曝光开发位置被修好。冻结六父案、普通问题保护和全分母结果决定能否采用，
   不能把这一个例子外推为 Memory 普遍提升。

**F4 追问：撤回之后为什么不能检索到旧原话就继续用？**
现象是旧值仍存在于不可变审计历史；定位时同时检查最新 scoped key、active 标记、
changed_by 和来源更正链；验因要区分“主题切换退场”与“明确撤回/被新值替换”。
修复应阻止旧别名的非法继承，保留事件供审计；验证要看当前答案确实不再声称有约定值，
并检查下一轮 Acceptance，而不是只看目录里少了一个 ID。本阶段沿用已有实现，不增加状态类型。

口述时报告开发与冻结确认的各自样本数、首轮失败、发布率、Token/延迟与费用；
注明实施者审阅、真实前缀回放和从空会话执行的差别，不声称独立盲评或完整长链均已通过。

## CW-01 补充：从可见到正确利用

以下为本次授权前的早期检查点，保留当时尚未派发的事实；最新 F2/F4 定义和结果见上节。
沿用“原理—取舍—项目证据—追问—局限”结构，不扩写整套题库。
[本轮事实与采用边界](CW01_RESULT.md)。

**Context Engineering / Query Understanding。** 当前任务、事实来源、活动值与
可恢复资格是不同信息。L01/16 的实际输入已有合法 False 和原始来源，模型仍选择
shift、空来源和空操作；Writer 据此回答两种条件，无法应用已约定设置。最早偏差
出现在 Interpreter 声明，不应再用召回率概括。追问：为什么不能确定是位置造成？
这只是输入组织假设，尚无真实配对；不能从一次错答推断模型内部原因。

**Memory Utilization。** ACTIVE、因主题切换退场但可恢复、明确撤回/被替换而不可恢复
必须区分。资格目录是可选操作的合法边界，不代表已经相关或已被选用。L01/17 是
上一轮未恢复后的级联失败；不能放宽来源契约，把未完成的撤回算通过。
[原资格证明](../src/citeweave/state_restoration.py) ·
[原声明解码](../src/citeweave/state_use_contract.py)。

**可口述的真实故事。** “我先找到包含正确状态的实际模型请求，再对照原生 JSON、
当前检索、完整 Writer 输入和发布结果，确认首个错误不是召回。我的最小候选只把
任务与有效状态放在审计历史之前，保留所有 JSON 值、冲突和校验器，默认关闭。
它每次增加1156字节，两个原请求均容纳于既有上限，但没有付费确认。我还发现旧
累计预算策略与独立新批次冲突，按作者要求停止派发，所以没有把单元测试或页面
改善当作模型质量收益。” 深挖时给出
[输入函数](../src/citeweave/decision_context.py)、
[真实回执诊断器](../benchmarks/cw01_diagnosis.py)、
[预算拒绝检查](../tests/test_cw01_budget_boundary.py)。

**RAG 端到端评价。** 候选可见、原生选择、校验采用、Writer 实际可见、原文语义支持、
用户收到的最终结果逐步比较。六个父案全部未执行，因此不存在两个父案净改善的
采用证据。家族隔离、已曝光材料、actual-prefix 与从空会话运行分别留痕；物理引用
身份、语义支持和完整可用性分开报告。发布前完整长程验收仍待做。

2026-12-12 更正：本轮 System Quality 驱动器原来只为 `candidate`/`guidance`
传入 recall policy，B/D 字母臂实际仍是 current-v1 recall，只有 lifecycle
开关生效。6/11→4/11 等真实回答统计保留，不能称作完整 lexical-v1 因果比较。
已修正字母映射并逐次保存 RuntimePolicy；此前独立 Memory 研究的16组主确认
等成果不受这个字母臂错误影响。显式写入、活动状态纠正与长会话仍分开验收，
不能拿 Evidence 收益替代 Memory 生命周期通过。

S05 的后续最小 Oracle 干预分别检查重复纠正和非原话事实。只去掉
`corrections` 的重复项仍被 `state_write_reference` 阻止；同时换成当前
原话后，原 reducer 能在同一 key 下退役 true、激活 false，并保留来源。
这否定了“只放宽重复纠正检查就能修好”的方案。它不是新模型或实时会话
通过；应继续检验 Interpreter 的单一操作声明和精确事实抽取，保留守门。

用项目的一条真实轨迹讲清设计。解释阶段先决定当前问题依赖哪条历史，检索阶段从当前授权版本取得证据，发布阶段把答案和下一轮状态绑定到同一个 Acceptance。先用 D01 讲出这三个动作，再用 H08 讲为什么候选增加仍可能回答错。面试资料分布与技术阅读见[专项来源表](MEMORY_RESEARCH_SOURCES.md)。

## 24 道核心问题

|题目|考察点、原理与常见取舍|CiteWeave 的证据、深入追问与局限|
|---|---|---|
|1. 模型上下文、产品 Memory 和 KV Cache 有什么区别？|上下文是本次调用的输入。业务 Memory 管理可跨调用重建的状态与历史。KV Cache 复用推理中间计算。前缀缓存要求稳定前缀，业务状态还需处理权限和更新。|从 [RuntimeCalls.request](../src/citeweave/conversation_runtime.py) 拆出实际 wire bytes 与 Provider usage。主确认完整双阶段配对的输入中位数是 7,401 和 7,863。追问怎样证明缓存命中与成本下降。项目用 Provider usage 计量，未跑缓存命中实验。|
|2. 短期、长期、情景、语义和程序记忆怎样划分？|短期/长期按生命周期和作用域划分，情景记录事件，语义保存抽象事实，程序记忆保存可复用步骤。可根据用途并存。|会话 AcceptedHistory 保存用户轮次和事实来源，Working State 是活动任务状态。H14 显示文档范围失效的隔离。追问用户偏好跨会话是否共享。目前只验证了会话内方案。 [状态类型](../src/citeweave/conversation_contract.py)|
|3. Conversation、Turn、Run、Acceptance 各负责什么？|使用稳定请求身份、一次执行身份和发布身份处理重试、取消、幂等与读回。单表消息日志实现简单，复杂发布需要分离阶段。|D01 两个产品 Run 绑定不同 Acceptance，后续只读查看已提交 head。追问已有 Run 时同一个 Idempotency-Key 再次提交。 [持久化核心](../src/citeweave/conversations.py) · [HTTP 入口](../src/citeweave/conversation_api.py)|
|4. Memory 的读范围为什么要包含不可变文档版本？|知识陈旧和多租户泄漏都可能发生在语义相似时。先以 workspace、conversation、KB 和 version 做硬过滤，再评分。|H14 旧 restic 历史不会进入只绑定 pytest 的本轮。追问从双版本收窄到单版本时，关系链上的旧来源怎么办。项目测试了范围隔离，未模拟所有应用级租户策略。 [历史 PG 读取](../src/citeweave/conversation_history_pg.py)|
|5. 哪些信息应该持久化为结构化事实？|原始事件可保留供审计。长期可复用约束应有明确写入意图、来源和稳定槽位，避免每轮自动沉淀临时数值。|完全实时 D01 的首轮回复正确，旧轮后来也被找回，但当时没有记录 `strict=True` 的结构化事实，T5 在返回校验处停止。追问怎样提升真实写入召回且不扩大无意持久化。 [写入物化](../src/citeweave/state_fact_writes.py) · [解释验证](../src/citeweave/conversation_interpretation.py)|
|6. 怎么处理用户纠正和新旧设置？|时间排序只能表达先后。用明确的替换关系表明哪个槽位失效，保存原出处和使其失效的操作。|H11/H12 两侧都用更正值，输入和使用状态各为 1。追问同时纠正同一来源多个字段，哪些仍可继承。这里依赖已有状态项；未验证自由文本冲突提取。 [状态 reducer](../src/citeweave/conversation_history.py)|
|7. 如何回到旧主题而不捡回过期状态？|保持原事件，并区分主题切换造成的退场与显式纠正。返回时重新校验范围和当前意图。|H03 基线有 return 标签却缺实际来源，属于守门失败；候选用旧用户轮建立返回关系。追问旧主题的选中是否必须写回活动槽位。本批验证了返回路径和已有状态的纠正。 [解释路径](../src/citeweave/conversation_interpretation.py)|
|8. 为什么分近期候选、全部候选与实际 Relevant History？|近期窗口便宜，相关候选寻找长距离线索。上限应分别控制候选、选择和模型输入。|D01 浏览器显示 2 个 Recent 与 1 个 Relevant。当前实现为 N=2、C=8、K=2，按完整关系组处理。追问如何在候选很多时保持必需来源。 [有界选择](../src/citeweave/conversation_history.py)|
|9. 何时优先 SQL 词法查询、BM25 或 Dense？|精确命名适合词法检索，BM25 用词稀缺性和长度归一化调权，Dense 帮助同义和跨语言，代价可能是索引、编码和额外访问。|主确认纯最近两轮命中 1/12，近期加 BM25 旧轮 12/12，PG 候选 12/12。BM25 只测召回；S05 的语义改写漏在词法阶段。追问怎样做真实语义检索对照，并测增加的成本。 [PG SQL](../src/citeweave/conversation_history_pg.py) · [BM25](../src/citeweave/retrieval.py)|
|10. 如何区分召回正确和意义用对？|分别记录 offered、declared、validated/used。历史实体正确但绑定对象错误，属于解释失败。|H08 找回预热配置却用近期重复次数。S02 提示后同时混入两个计数并仍以条件答复处理。追问如何检查模型究竟复制了哪个来源。 [实际解析](../src/citeweave/history_relevance.py)|
|11. 如何快速证明首个失败环节？|固定问题、历史、范围与模型，从候选、解释输入、检索、证据、生成和发布找第一个偏差。Oracle 干预适合分离上游可用性和下游利用。|D01 显式加入旧轮后，真实回答由默认 XPASS 不失败变为 strict=True 下失败。D02/D03 未见旧轮也可借文档答对。追问如何减少模型非确定性。 [对照驱动器](../benchmarks/memory_study.py)|
|12. 简单窗口、摘要和全量历史如何比较？|窗口最容易推理和限额，摘要压缩成本但需检查条件和冲突，全量历史覆盖高却消耗输入并增加误关联。候选中的历史原文应保留身份。|H04 25 个历史问题原文共 1,428 字节，候选保留的问题原文 310 字节。该比值仅用于原文分量，真实模型 Token 另计。追问摘要如何保留版本、否定和引用。 [有界历史投影](adr/0028-bounded-accepted-history-projection.md)|
|13. 如何设计上下文预算？|先为系统、用户要求、输出、推理、证据和工具 schema 预留，再加入高价值历史。PG payload、wire bytes、模型 token 分层测量。|主确认候选历史读取从 6 到 7 个计数 SQL 往返。生产仍有组、行、字节、时间和活动项的各自限制。追问超量词法组是否去掉一半。当前方案整组放弃可选补充。 [预算与 Provider 入口](../src/citeweave/conversation_runtime.py)|
|14. 怎么解释 compaction 和持久业务状态共存？|压缩只服务即将执行的上下文。可重建业务状态应由权威数据维护。摘要可以创建新的派生视图并带可解释源标识。|旧答案重几何曾把历史读推到 206 KB，AcceptedHistory 只保留消费者要的状态和身份；该数据是 ADR 的历史真实观察。追问 opaque compaction 能否用于审计。 [ADR 0028](adr/0028-bounded-accepted-history-projection.md)|
|15. 怎么避免取消或过期的执行发布旧状态？|Admission 绑定 expected head，执行持有 owner、fence、deadline，发布时事务再次验证。乐观冲突允许安全重试有明确授权的阶段。|本轮真实 PG 回归包含发布、冲突、历史作用域及状态保护。浏览器已看见最终答案与下一轮状态的一致发布。追问同一模型的调用结果已返回却丢失了提交 ACK。 [发布事务](../src/citeweave/conversations.py)|
|16. Redis、Qdrant、PostgreSQL 分工如何证明可靠？|PG 作为业务权威；Outbox/Redis 允许至少一次通知；Qdrant 点先写隔离索引，只有 READY 的指针曝光。失去 worker 时由租约和 fence 约束。|Hyperfine 未通过字形映射时挡在 READY 前，使用已核验的独立投影重走真实入库。追问旧 Worker 复活和部分点入库。 [入库守门](../src/citeweave/ingestion.py) · [入库状态](../src/citeweave/ingestion_state.py)|
|17. Provider UNKNOWN 怎么处理？|发出前保留身份和预算，发出后丢失观察保留不确定风险。依据应用 ledger、收到的终态或者供应商正式记录恢复。|首批 H02 有一次外部 UNKNOWN。另有产品 UNKNOWN 来自解释或引用守门。两者有不同含义。追问两个实验臂生成出相同 wire 时怎么安全比较。 [Provider ledger](../src/citeweave/conversation_provider.py) · [实验账本](../benchmarks/memory_study.py)|
|18. 历史答错时如何防止事实污染？|只读上一轮经过验证的意图来源，技术事实由当前文档支持。用户陈述可成为任务前提，但需要与文档断言区分。|H15 植入“仅大小相同就免校验”的旧结果，两侧从当前 PDF 得出大小和 mtime 同时匹配。追问怎么证明旧错误没有送到 Writer。 [历史投影](../src/citeweave/conversation_history.py) · [当前证据上下文](../src/citeweave/conversation_evidence.py)|
|19. 引用物理正确和 Claim Support 如何验证？|验证 quote、页码、字符偏移、版本/权限；再检查原文是否真的支持结论和全部条件。|D01 点击 E9 在 pytest.pdf 第 11 页高亮对应句。H05 即使引用规则正确，也用错了当前设置。追问一条引用只能证明复合声明的一半，如何评分。 [文档结果类型](../src/citeweave/conversation_contract.py)|
|20. Recall、Precision 和最终质量如何合并汇报？|分别声明分母，保留无 Gold 的拒答组和缺失结果。比较端到端交付率、内容和引用。|主确认 12 个含 Gold 位置里，候选 recall 3→12，实际 durable used 3→8。Strict 覆盖全部 16，9 对双方已接受结果在 Strict 上未变化。追问如何记录跨组的一条多成员来源。 [评分实现](../benchmarks/memory_study_metrics.py)|
|21. 怎样比较 latency 和 token 而不把失败当成快？|按完成两次阶段且已发布的配对报告延迟，失败单列。区分 PG 读、模型、运行总时间，测多次之后再谈服务 SLO。|主确认 7 个完整双阶段配对，中位总时间 13.86 和 14.45 秒。历史读 16.46 和 23.11 ms。追问 P95 的可比样本量和 GPU 排队。小批次无 SLO 结论。|
|22. 怎样从产品界面证明选中的历史确实用过？|把显示字段绑定真实 Provider 输入/输出哈希和已发布决定。缺回执呈现缺失，避免推断候选。|v10 导航形状曾使观察不可核验。新路径重算应用决定并与 Acceptance 指纹对比，D01 明确显示 relevant 和原文。追问 tampered draft 的完整性如何检测。 [只读验证](../src/citeweave/context_inspection.py)|
|23. 大规模需要什么索引和治理？|先量化有限会话的读开销，再比较 PG FTS 索引、按用户分区、增量向量和跨会话状态。硬权限、可删除性和重建仍是关键。|现候选只扫描已许可的有限会话，最长验证到 30 个前缀，未进行大规模压测或索引写放大试验。追问连接组递归可能有哪些最坏情况。 [SQL 和成员限制](../src/citeweave/conversation_history_pg.py)|
|24. 如何决定采用一个有部分收益的研发候选？|明确保护行为、成本上限、回滚和泛化门槛。分清根因诊断、整系统实测和正式发布。|保留显式 `lexical-v1`，默认仍为 `current-v1`。第二轮提示在 6 题 Strict 3/6 两边相同，完整配对增加输入，保留为负结果。追问最优下一步。应在真实首轮测哪些合法约束能留下可用信号。 [ADR 0143](adr/0143-bounded-lexical-conversation-recall.md)|

## 三个可以讲的项目故事

### 1. 长距离忘了严格门禁

D01 的几轮间隔后，用户只说 “Back to the CI release gate”。实际候选有两个近期问题，缺少带 `strict=True` 的第一轮。基线回答根据 pytest 默认规则说 XPASS 不会阻止测试通过。Oracle 用相同来源和问题显式提供旧轮，完整产品回答反转。保留旧最近窗口，在 PostgreSQL 的有界读后额外提供两个最多的词法关系组，选中与发布仍走原校验。候选在浏览器的第 5 轮恢复了该前提，E9 回到固定 pytest.pdf 第 11 页。真实全程运行的副例更难，第一轮没有可继承的信号，词法已找回仍被守门拒绝。讲明研究收益是候选可达性和特定回答，写入覆盖是下一层问题。 [PG 读取](../src/citeweave/conversation_history_pg.py) · [Context Inspector](../src/citeweave/context_inspection.py)

### 2. 找回预热，模型仍绑定了正式运行次数

H08 的候选确实带回 “hyperfine --warmup 3”，解释器却选择近期的 “run count”，Writer 用 `--runs` 给条件性 Yes。先比对同轮候选、实际声明、检索问题和最终回答，才能把问题定位到上下文利用。给候选增加以真实来源 ID 标注的词法提示，在 6 个新场景对比。S02 中两侧仍混用预热和正式次数；提示对必要方面没有净增，6 题 Strict 都为 3/6，完整配对的输入中位数由 7,929.5 到 8,143。保留没有提示的候选选项。 [解释请求](../src/citeweave/history_relevance.py) · [备用任务](../benchmarks/memory_study_reserve.json)

### 3. 把纠正权、证据权和执行权放在各自的边界

H11 和 H12 的已标注前缀都显式替换旧状态项；两条链只沿当前活动状态回答。H15 则将错误旧结果保留在存储里，两臂都通过当前 restic PDF 纠正“只比较大小”的错误。并发对照发现三条重复 Writer wire 在一侧进行中时触发了另一侧的保护，记录同一请求哈希和不重发的依据，然后对新题串行执行。涉及旧状态、旧答案和未清账请求时，都要能指出业务权威与准入条件。追问可以从 `reduce_state` 讲到 `core.accept`，再说明为何正确的原文引用仍无法挽救错绑的用户前提。 [状态 reducer](../src/citeweave/conversation_history.py) · [发布事务](../src/citeweave/conversations.py) · [隔离守门](../src/citeweave/source_policy.py)

## 递进自测

本指南原有数字属于上一轮冻结开发研究。2026-12-11 新增实测见
[System Quality 报告](SYSTEM_QUALITY_REPORT.md)，不要合并分母或把已曝光题再称独立确认。

本轮可以补讲的真实经历：合法英文与中文首写通过 typed fact/put 契约
留下带引入 Turn/Acceptance 的 scoped constraint；原20轮基线首写为空，
新20轮首写真实活动。但长距离回返仍未恢复旧 true，纠正 false 换了 key，
旧 true 已因主题 shift 退场，不能说成功替换活动旧项。S05 的自然语言
更正因 correction/withdraw mention 不同被旧校验拒绝，下一轮还用了旧 true。
撤回轮没有活动值可撤，正确默认解释不构成真实撤回成功。两个完整父会话
都未通过全链验收，候选不设为默认。

面试追问应打开 [memory_lifecycle.py](../src/citeweave/memory_lifecycle.py)、
[state_fact_writes.py](../src/citeweave/state_fact_writes.py) 和实际 published-state：
为什么契约提示能改善首写，却不能保证稳定语义槽位？identity-only dependency
修正为何必须保留原验证、精确来源和操作回执？为什么题目中的 false 被正确回答，
仍不算 same-key correction？怎样区分主题退场、显式替换与撤回？当前实测各有何证据缺口？

新的负结果不能改写旧 H11/H12 已标注前缀的成功；旧 authored replay 也不能
证明新空会话生命周期。真实长会话两臂分别18/20、17/20发布，必要方面均17/26，
完整父案均0/1。首写是实际进展，Memory closure 仍为 PARTIAL。

2026-12-12 的独立 Evidence 后续固定旧 Memory，不能算 Memory 收尾通过。
S05 已用原始实际 Interpreter wire 做四个本地最小干预：只去重复仍被捏造的
当前事实挡下，只修逐字事实仍被重复纠正挡下；两者都修才局部通过同 key
替换和准确来源验证。这是 Oracle 解释诊断，没有新的自然纠正 PASS。
面试时应说明为何不能靠放宽来源校验或自动删重复来宣称修复。
[后续实际范围](EVIDENCE_SOURCE_CORRIDOR_RESULT.md)。

**2026-12-12 新实际修复，旧成绩不变：** 独立 `replace` 把模型选择的活动ID和新原话
绑定到原 key，再走原来源与 reducer。原 S05 从空会话重跑，首次取得活动 True→False
真实替换和第三轮实际使用，原三标准1/3→3/3、父案0/1→1/1；第三轮从浏览器发送。
不能把模型发出操作当作写入成功：冻结双语题同时继承旧 True，被原 guard 拒绝，
父案0/1。全批4/5发布、1/2父案Strict；20轮与真实撤回仍未获新验收。没有删除矛盾
旧事实、回放代替实时写入或放宽来源校验。追问：结构化操作为何减少重复声明，却
不能保证模型不提出矛盾继承？[源码](../src/citeweave/state_replacements.py) ·
[真实正负结果与复算](MEMORY_REPLACEMENT_RESULT.md)。

后续针对双语失败的实际契约修复：将旧项用途显式分为 `replace_target` /
`invalidate_target` 的操作身份和 `inherit_value` 的事实继承，三个角色互斥；新设置
仍须当前原话。原失败加旧事实仍拒绝，不能自动删冲突。保留接口下S05三次真实
输出与旧输入字节、实际delta均一致。冻结的新表达三轮由模型原生发出目标替换、
随后新值继承，6/6必要方面并发布3/3；一个原正确普通题2/2且Pack1937完全相同，
无状态写入。小样本支持独立显式使用，仍不替代20轮验收或默认晋级。
追问：引用来源只证明目标身份时，为何不能把旧值自动加进检索查询？
[版本化契约与实际证据](ADR_GROUNDED_STATE_REPLACEMENT.md)。

**历史回返补充（实施时的本地证据，后续实测见下）。** L01第11轮的旧来源缺失可由
既有lexical-v1补齐，但合法事实仍可能被写入另一个状态键。`restore_value`
显式引用已退休项，沿用原键并提出新身份；旧快照不被改写。原键最新身份后来
被纠正或撤回后，更早的历史别名也不能继续作为当前约束继承。来源合法性与
状态绑定有效性必须分别证明。完整来源组超出旧8成员边界时，需要显式、对照
一致的资源方案，不能截掉纠正链来凑成功。本地状态控制不等于真实长会话通过。

### 最新实际链路与可讲的边界

最终PC01前五轮从空会话完成真实写入、主题切换、原键恢复、True→False同键替换
和撤回，11/11方面；第六轮却提出继承已撤回False，被原校验拒绝。输入增加有效
状态用途后，另一真实请求发布了笼统拒答，仍未通过原标准。不得把该修正覆盖原失败。
L01第11轮沿首轮键恢复约十轮前的True，第12轮替换False、第13轮确实继承；第16轮
候选里有合法False，模型却选择shift且无历史，第17轮return没有来源而被拦截。
新20轮为16/20发布、19/26方面，完整父案失败。这里的最早失效点是Interpreter
对已提供状态的决策，不能误称检索器没有召回，也不能靠放宽provenance通过。

真实浏览器新会话GUI01改用hyperfine：写入`--warmup 2`，第二轮没有重述数字，
模型原生沿实际状态ID/Acceptance继承并正确解释`--prepare`。2/2发布、4/4方面；
它支持跨主题可用性，但warmup文档此前曝光，不能当作广泛未知领域泛化。
五个新配对父案Strict3/5→3/5，组合不晋级；S05、exclusive-v1的独立正向结论保留。
[完整分母、成本和实际入口](PRODUCT_FINAL_RESULT_20261212.md)。

面试时用三个问题串联源码与真实过程：

- **恢复为何不能直接复活旧ID？** 退休可能只因主题切换，也可能已有更新身份或撤回。
  `restore_value`只沿合格来源提出原键的新身份，reducer仍验证最新绑定。
  [资格与投影](../src/citeweave/state_restoration.py)。
- **历史被看见为何还会失败？** L01/16的真实模型输入已包含合法来源；native输出
  不使用它。继续加Recall或重排无法直接修复这一轮。保留原输出、当前事实和状态
  三者身份，不能事后把shift改成return。[用途解码](../src/citeweave/state_use_contract.py)。
- **撤回后怎样保护正确性？** 旧值不能作当前约束，身份引用也不等于继承。
  Guard正确拦截不等于用户得到了好答案；需另测状态说明与正常技术回答的协同。
  input-only有效状态提示只减少错误机会，不代替来源检验或宣称已解决长链。

1. **30 秒。** 解释实际场景、三个主要身份和哪种信息属于历史意图。
2. **90 秒。** 从 D01 问句出发，口述候选组怎样产生，为什么 recent=2 会漏掉第一轮，怎么区分 PG 查询开销与总推理开销。
3. **3 分钟。** 打开 `conversation_history_pg.py`，解释 admitted Turn、head、owner、fence、scope、group closure。假想新增跨会话检索，列出需要重新验证的权限。
4. **3 分钟。** 展开 H08 与 S02。指出原始历史、模型实际选择、Writer 看到的查询和用户答案各自是什么，并设计能区分“没有看到”和“看到后选错”的对照。
5. **5 分钟。** 白板设计纠正、版本过期和记忆撤回。讲同时发生取消、超时、重试时为何不能直接写下一轮 head。
6. **5 分钟。** 回答“请上线到百万用户”。定义受保护正确性、成本和可观察门槛，解释这组开发样本能够验证什么、还需要什么样的真实规模与独立数据。
