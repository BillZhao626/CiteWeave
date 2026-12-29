# 架构与职责

## 本机导读的证据与历史

### 从选稿到核对结论

[核对题名](adr/0378-preview-file-covers.md)只做只读预览。用户勾选的有序版本和提交的问题才定义本轮范围。组合试读使用[普通导入和可编辑建议](../apps/web/src/reader/examples.ts)。前端没有示例答案，后端不接收练习编号。

同一提案内的续问可以[回到原先的提案和对应附注](adr/0377-direct-contribution-followups.md)。材料换成独立一份报告时，用户问某个数是否已经定下，当前稿中明确标为将来选择的整组原文才支持[候选值说明](adr/0379-meeting-option-check.md)。这条路径不读取已取消选择的提案来证明会议决定。没有调用远程模型，也没有用相似度选取最接近的数字。

[导读保存与重开](../src/citeweave/briefing/api.py)复用现有数据库和授权检查。记录中的 `guide_revision` 区分阅读行为。重开时复算焦点、文稿、引用位置和文字。旧记录仍按原规则读取。暂停试验可关闭新建能力，保留能读取已有版本的应用。

### 已有的原文核对与追问

同一知识库提供「导读与比较」和「会话问答」两个入口。两者复用授权、不可变版本、已发布索引的身份和原文校验，分别维护阅读记录和业务会话。导读不创建模型调用，也不推进 Conversation head。参见[完整试读流程](LOCAL_READER.md)。

[文件身份和方案归属](adr/0373-source-roles.md)分别使用题头、对应正文和后续安排。只查到文号就保留未知。插入一次文件身份核对时，可见的技术来源和写入时校验的会话末尾可以指向不同的回答。

[两次会议的跟读](adr/0372-guided-review.md)把可编辑的操作提示保留在浏览器端。文件经常规上传、解析和入库，后续只提交普通问题和选择。原有规则未接手时，可按[章节](adr/0369-evidence-sections.md)、[问题](adr/0370-question-evidence.md)和[范围](adr/0371-scoped-reading.md)核查一组连续段落。外部模型不参与这条导读路径。重开旧答使用保存时的解释规则，不能用新出的短句替换旧记录。

追问建议理由时，[select_proposals](../src/citeweave/briefing/rationale.py) 先解析选中回答里的引用。只有同一版本、同一署名的建议正文才进入[原文关系核对](../src/citeweave/briefing/explanation.py)。清单可能在前，也可能在后。原生编号和小节边界限定可以引用的段落。保存和重开都会复核这些段落与原回答的关系。[示例](LOCAL_READER.md#追问两家为什么这样建议) · [取舍和兼容性](adr/0364-proposal-rationale.md)

1. [检查可读范围](../src/citeweave/briefing/sources.py)。先在 PostgreSQL 验证工作区、知识库、READY 版本和索引绑定。规范化文件提供顺序，原生文档还需校验结构树。读取受总字节、块数和来源数限制。进程内缓存只复用不可变投影，命中仍重验文件身份和发布状态。
2. [确定本轮资料](../src/citeweave/briefing/choice.py)。保留完整勾选顺序，另外记录实际读取范围、沿用的问题和主题来源。明确的会议序号需从第一块原文标题核对。题意不清时保存澄清，不引用其他文件凑答案。[按标题选会次](adr/0315-record-scope-and-corrections.md)
3. [选择原文](../src/citeweave/briefing/compose.py)。按文档结构组织有界摘录。对照优先核对同名章节。若两个标题能证明为同一系列的不同记录，区分较早与较晚的待定项。不从沉默推断决议。表格、金额与时长另有可复查条件。[章节对照](adr/0309-reader-comparison.md) · [记录先后](adr/0314-order-of-meeting-records.md)
4. [提交与重开](../src/citeweave/briefing/api.py)。不在选段期间持有会话写锁。提交时复核头、版本与幂等键，逐引用从已授权的成员区间重新拼回原文。校验结果与摘要随一条记录入库。若并发写入争用同一父轮，只能有一个有效后继。刷新时按已存位置再读原文，拒绝错版、缺失或损坏的引用。回执身份不符时，工作台[按原提交查回](adr/0365-reading-delivery-identity.md)，不根据最新一轮猜测保存状态。
5. [浏览器核查](../apps/web/src/reader/answer.tsx)。可同时看到选了哪些文件、这一问实际读了什么、哪些条件沿用自哪一轮。点原文检查上下文，支持的 PDF 可回到相应版面。标记匹配并不自动证明技术结论。[原件定位](adr/0307-pdf-reader.md)

完整章节中可单独核对[服务时段和相对截止](adr/0317-service-hours.md)。当通则和例外分列时，限定在同版本且关联明确的[条件条款](adr/0318-related-clauses.md)。新时段写入可通过 `CW_READING_SCHEDULES_ENABLED=false` 关闭，已有时段仍按保存时的计算版本核查。无新增数据表。较早的严格读取器无法读取新增字段，回退需保留可兼容的读取器或独立备份。

[查找本轮原文](adr/0319-find-in-originals.md)复用已授权的结构投影，不新建全文索引。打开位置后使用同一原文视图，范围从已提交的有效选择取得，跨文件和跨工作区仍需验证。查找结果既不进入下一轮历史，也不参与答案发布。

### 会议阅读与故障恢复

`-MeetingDesk` 只向 API 提供 `CW_READING_PROCEEDINGS_ENABLED` 和 `CW_READING_PROPOSALS_ENABLED`。两个开关同时开启时才提供[按原文分组](adr/0335-confirmed-opening.md)。普通来源不会因为文件名出现公司或会次就获得权威身份。未登记的 Word、纯文本及 Markdown 可根据标题、提案署名和确切位置生成候选。用户查看原文再确认。下一问的版本列表决定可读边界，允许采用的分组是其中有序子集。身份、许可和目录保持独立。会议草案和公司建议不足以证明标准已生效。

[后续问题换组](adr/0332-source-confirmation.md)先列出将读的文件。用户可改选、保留当前范围或确认发送。服务在准备答案和最终提交中分别核对版本与开头原文。当前事务可复用已核实的文档结构。复核引用时同时保留字面摘录和必要的上下文，点击可先到摘录本身。阅读中的指代由可验证的文件和历史约束处理，普通问答的长期状态另行维护。

[回答回执](adr/0334-reading-receipts.md)按原提交键和完整请求只读核对。一次未查到不能说明不会再提交。若另一窗口先写入，保留本地问题供用户在最新一轮重新确认。

[本机入库恢复](adr/0337-local-recovery.md)以失败版本为幂等身份。用户明确发起后，服务锁定知识库，复核最新版本、权限、失败状态、处理配置与原件哈希，复用原始 blob，创建后续不可变版本、任务和 outbox。后台只消费正常摄取任务，提交前不会切换已就绪版本。

### 只运行本机导读

[CPU 运行方式](adr/0316-cpu-document-reader.md)保留 E5 文档向量和两套带偏移的分词结果。入库仍需验证 READY，后续导读从已授权的结构和原文生成。CPU 进程不加载 BGE 重排权重。网关只接受文档向量和入库分词，API 拒绝新的生成任务，工作进程仅消费摄取队列。主机保留原有缓存，项目不分发模型权重。

### 回返与原文核对

- [首页回返](adr/0342-reading-resume.md)只为跨库入口取库名、定位和时间。打开后重新验证读取权限。用户主动保存的[分组](adr/0338-reading-groups.md)独立于某一问所选的原件，也独立于最后实际引用的原件。恢复分组不能切换下一问的资料。
- [上一答原文](adr/0340-previous-answer-originals.md)由 `-LinkedSources` 显式开启，只给 API 增加 `CW_READING_LINKED_FOLLOWUPS_ENABLED`。停用新写入仍可读取历史。可选的 [Word 布局](adr/0339-verified-docx-layout.md)仅复用已核验结构，不能替代检索、文件核验或权限。

### 持续研究

读者可以从多轮导读选取依据，另行保存自己的判断、关联和阅读位置。议题操作独立提交。服务器在阅读时重查版本和原文身份，编辑时核对当前修订。个人判断改变后，相连判断提示复核。原来的回答和资料内容不会随之改变。跨表计算先比较两边字段和前提，再由用户确认需要的读数。详见[议题和读表的设计取舍](adr/0395-investigation-workspace.md)。

### 升级和回退

当前头部为 **0030**。[0030](../migrations/versions/0030_research_focus.py)把读者所选位置绑定到收录修订，旧卡片不回填。开关关闭后保留位置，降级拒绝删除非空记录。旧程序无法识别新库的头部，完整程序回退须保留新库，另用升级前备份恢复。见[选中原文](adr/0403-reader-selected-passage.md)。

[0027](../migrations/versions/0027_reading_answers.py)保留本机回答表的兼容结构，该试读不创建模型回答。[0028](../migrations/versions/0028_research_revisions.py)为研究议题追加修订。[0029](../migrations/versions/0029_research_progress.py)在独立表保存进度点。标记进度不能使待确认的读者判断变为已核对，停用入口时保留记录。进度未清空时拒绝删除该表。见[修订比较和视图重验](adr/0396-research-progress.md)。升级时先备份和验证恢复，再同步升级 API 与浏览器。曾用带历史阅读的 0026 隔离库演练到 0028，结果只覆盖该起点。切回旧启动选项可以停用议题入口，保留新版程序和数据即可再次开启。降级不会帮你清除非空的研究记录。

在既有 0023 上追加 [0024 阅读记录](../migrations/versions/0024_reading_turns.py)、[0025 本机注解](../migrations/versions/0025_reading_notes.py) 和 [0026 已核分组](../migrations/versions/0026_reading_groups.py)。没有改变原来的索引格式。附加注解默认关闭，示例不需要这类注解。导读按新客户端契约生成类型。

启用或关闭会议阅读无需架构迁移。关闭后仍需保留能核验既有历史的新版读取器。新字段可能使旧后端拒绝整页历史。正式版到当前候选还涉及更早的不可逆迁移。请先停写，保留对应程序、配置、PostgreSQL 备份、原文件、规范化文件与索引重建资料，在独立环境演练升级。复核历史读取、授权和引用后再考虑切换。老服务可能拒绝新回执，不宜混用。[降级保护](adr/0341-reading-maintenance.md)要求阅读表没有活动读写者和既有记录。分组被移除后仍会保留修订号。需要回退时保留新数据，在新目标恢复已验证的旧备份和匹配程序。新写入不会自动并回旧库。

### 议题、完整原句与历史定位

从署名提案寻找[可比较议题](adr/0343-proposal-topics.md)，要求多份原件在各自的一条提案及从属条件中匹配。空列继续显示证据缺口。[补充原文列表](adr/0344-proposal-positions.md)按位置核对更多建议，不改写已经提交的结论。[短句与标签](adr/0345-compact-statements.md)和[原句展示](adr/0347-inline-evidence.md)保留逐项查阅能力。只有存在明确选项归属或可唯一对应的署名译注时，才可在[结论旁对照多段原文](adr/0349-finding-originals.md)。试读文件不附带机器译注。

[查找提问](adr/0350-past-questions.md)可按原问文字或[有可读内容的文件版本](adr/0366-history-by-version.md)筛选。版本和正文条件在同一份历史文档内求交，避免把一侧署名与另一侧正文拼在一起。显式追问来源与前一轮分开。打开回答仍经 `_hydrate` 校验。查找结果不参与生成或自动续写。以上变更未增加表或修改原证据位置。

### 明确的提案对读

用户选中的版本构成上界。解析器只在这个范围内确认[署名和提议条件](adr/0354-proposal-scope.md)，核对[数量与对象](adr/0356-counted-parties.md)。[短追问](adr/0358-subject-followups.md)分开判断来源与话题，不能用更新时间决定问题属于哪家机构。

`proposal_plan` 按明确的建议及其连续条件选择原文。`detailed_proposals` 判断是否适用[多条建议回执](adr/0359-signed-positions.md)。保存每一条所依据的版本与段落，`revisit.review` 用上轮实际引用回答追原句的问题。`api._reviewed_task` 只在整组核对通过时允许短追问沿用被核对的比较对象。提交仍以实际末轮为准，在数据库检查两轮信息，前端按提案逐项校验。对读时可[检查缺少的词](adr/0351-check-mentions.md)、[同段查找](adr/0355-read-same-paragraph.md)或[从小节回到原文](adr/0357-section-openings.md)。这些只读操作不进入历史答案。

[Word 版面](adr/0353-word-projection.md)与[小节归属](adr/0352-proposal-sections.md)使用原件的结构信息。标题可以帮助定位，不能单独证明下面的提议适用于问题中的对象。多条建议、同名小节和原句复核均沿用现有授权与原文身份，不改变生成问答的检索顺序。

### 查阅历史与提交下一轮分开处理

同一句「原文是哪一句」可能指最新一答，也可能指读者刚打开的那一答。不给出这个选择，单靠文本相关性或新近性无法区分。用户指定的 `reply_to` 只确定要重新核对的[阅读对象](adr/0360-reading-replies.md)，`expected_head` 始终是最新的提交位置。两轮的资料版本、授权和范围都要重新验证。权限或撤销冲突时不恢复旧状态。

`conditions.recover_condition` 在已引用的正文中检查[带单位和边界的条件](adr/0361-source-condition.md)。`record_view` 区分[适用范围、候选与可直接引用的主句](adr/0362-reading-evidence.md)。客户端 `validateOriginals` 逐条核对正文和位置。只提供标题的文件不必虚构一条正文来通过校验。

`recordSides` 在同一文档版本上核对正文点和声明的完整标签序列，从[同一条会议记录](adr/0363-reading-record-context.md)展开主句和条件。无须改写摘要或再次调用导读。

[四问复现](LOCAL_READER.md#从三份提案里只追问两家)走本地导读路径，沿用原始文档与已提交引用。常规向量召回、重排与生成问答的成绩不能由此推算。

## 对话与证据的研发分支

本次沿用[研究准备交接](../RESEARCH_HANDOFF.md)中的存储、授权和发布边界。此前的 M1 和 R1 结论保持不变。以下能力用于研发评审，单项验证不代表整套配置已通过正式发布验收。

1. **未提交的更改**。启用 `CW_CONVERSATION_UNPUBLISHED_REVIEW=true` 后，已有工作状态的会话若遇到终态失败，前端会提示上一轮没有保存。用户可编辑上一问，或确认沿用最后成功状态。服务端在会话锁内复核 `Reviewed-Unpublished-Run`、当前 head、版本权限和幂等键。若调用结果未知，相同文字不能换键重发。失败文字不会自动加入上下文。
2. **本轮操作和生效状态**。解释器给出提议。服务端按原文位置、对象、单位、作用域和最近一次提交校验。只有通过的操作能进入当前请求，成功发布才更新持久化状态。对话中的设定与技术证据分开记录，撤回记录不自动恢复。
3. **文档搜索**。`CW_TURN_LOOKUP_EVIDENCE` 默认为 `off`。`bindings` 保存已核验的继承指代。`document` 在有明确绑定、无写入、单一版本且技术子问可独立理解的有限英文问法下，仅用原文中的技术子问检索。缺乏证据时沿用完整查询。Writer 同时看到原问题、解释后的查询、实际检索查询、工作状态和本轮证据包。全面拆分会丢掉条件和适用对象，故保留保守回退。此选项依赖支持显式状态操作的解释器，单独开启不会补全缺少的指代证据。
4. **只读 Inspector**。已验证的回执可展示本轮操作、种子和最终片段数、选入的补句、预算触发次数和引用。BGE 估算量不代表模型计费。旧记录缺少回执时仍显示不可核验。Inspector 不返回系统提示词或未校验草稿。

5. **只补完已经选中的句子**。当整段超出按种子长度分配的预算时，`CW_STRUCTURAL_SOURCE_CORRIDOR_SENTENCE_COMPLETION=seed-sentences` 允许在原有区间和整段补全都启用的情况下尝试补齐被截断的一句。该配置仅支持原有容量配置、单一授权版本和没有入选区间的原句补充。已有片段与顺序必须保留，不能突破附加 3200 字符、序列化 6400 字符、96 行或 2048 BGE 估算。保存前重新读取原文和回执。如果原句相邻性、段落预算或插入位置无法证明，拒绝提交。切回 `single-passage` 可关闭此次扩展。新选项默认关闭，尚无独立泛化结论。

6. **实际的 Writer 输入**。证据包序号和生成请求中的行序可以不同。Inspector 在原有作用域核验之后读取已完成的生成阶段，校验候选、原始请求哈希和响应哈希，重建用户消息中的证据区段。核对成功才展示标签次序、示例分组、证据字节和阶段记录的 token 用量。未命中时保留独立验证的解释观察。详见 [ADR 0208](adr/0208-writer-observation.md)。

7. **单文档参考条目实验**。针对有标记声明的手册，可以从排名和已选分区定位声明与示例，并在容量许可时补齐缺少的行。服务端在发布事务中重建物理身份、选择与预算。此档和上面的原句补全应分别评估。见 [ADR 0206](adr/0206-verified-reference-entries.md) 和 [ADR 0209](adr/0209-ranked-entry-anchors.md)。开启带符号算式校验前需先部署可读取新旧回执的代码，详见 [ADR 0207](adr/0207-signed-literal-validation.md)。

### 兼容与验证

上述对话实验本身不增加数据库迁移，不修改索引格式。本机导读另有两项新增迁移。OpenAPI 新增可选字段和可选请求头，客户端类型由契约生成。启用失败恢复前请先升级前端，旧客户端不会发送确认头。回退时先关闭实验配置，保留已提交历史和对应读取代码。

离线运行 `uv run --frozen python scripts/check_release.py`，依赖安装见下方快速开始。另有真实隔离 PostgreSQL 测试覆盖提交竞争、作用域、原文位置和篡改回执。测试会创建自己的临时库。服务测试、模拟输出和固定请求回放均不能替代实际模型生成的回答。多条件检索尚缺独立跨家族增益，近似对象、歧义和资料不足仍需单独验收。

## 版本与系统边界

本页描述当前仓库的 `0.3.0-rc.1` 研发实现。包元数据为 `0.3.0rc1`，API/Web显示
`0.3.0-rc.1`；仓库保留 v0.2.0 正式发布记录，当前候选仍未通过 v0.3 正式发布门禁。
安装见[快速开始](QUICKSTART.md)，路由与类型见[API](API.md)，当前质量与授权边界见
[质量收敛主线](V030_QUALITY_CONVERGENCE.md)。配置存在、来源READY和工程测试通过
分别证明不同的行为，不构成完整答案、Human或独立Test认证。

只读研究 Agent 使用原生 Function Calling、有界工具循环与工作集，复用
PostgreSQL Run/Trace、ProviderPhase和授权不可变来源。显式本地研究配置提供已发布
locator搜索/读取及原生Office来源位置；它仍需自主选择正确规则。默认无授权后端时
执行不可用。早期三个工具与六任务结果属于[历史A0记录](EVALUATION_E5B_A0_REPORT.md)，
不作为当前能力或质量结论。

## 查询与会话

```mermaid
flowchart LR
    UI[React Workspace] --> API[FastAPI]
    API --> Run[Conversation / Turn / Run]
    Run --> History[有界历史与有效 Working State]
    History --> Context[Context Interpretation]
    Context --> Retrieval[Dense + BM25]
    QD[(Qdrant)] --> Retrieval
    Retrieval --> RRF[RRF]
    RRF --> BGE[BGE rerank]
    BGE --> Pack[Current EvidencePack]
    Pack --> Model[授权的 LLM generation]
    Model --> Validate[Citation / 原文校验]
    Validate --> Accept[Atomic Acceptance]
    Accept --> PG[(PostgreSQL)]
    PG --> Trace[Durable Run / Trace]
    Trace --> UI
    PG --> History
```

React 19 / TypeScript / Vite / Router / TanStack Query 工作台通过 Pydantic/OpenAPI 生成的类型访问 FastAPI。SQLAlchemy 2 管理 Session 与事务；Alembic 管理持久 schema。

Conversation 保存 workspace、固定文档范围及已接受 head；Turn 保存不可变原始请求；Run 表示执行尝试。客户端使用稳定 `Idempotency-Key`，重复请求恢复同一身份。Acceptance 在一笔事务中发布结果、下一轮状态、Conversation head 与 Run 终态。对外结果有 `documentary_answer`、`clarification`、`evidence_insufficient` 三种，不把草稿作为最终答案。

会话 SSE 是一次有界持久快照；UI 通过 Run/result GET 读回恢复状态。旧单轮查询 API 的 SSE 仍区分 provisional delta 与校验后的 final；流已返回 HTTP 200 并不保证后续生成成功。

| 入口 | 当前职责与边界 |
| --- | --- |
| 旧Ask `/v1/queries` | 独立QueryRun与旧生成/引用合同；尚未证明等价接入全部本地研究能力 |
| Conversation 单轮/多轮 | scope与已接受history/state→解释→当前检索→生成→原子Acceptance |
| Agent `/v1/agent-runs` | 独立自主工具循环；共享来源读取、scope及ProviderPhase，不继承Conversation的head/state协议 |

当前前端候选的 `/` 是研究入口，`/library` 保留知识库管理；首页只把草拟问题带到
现有知识库工作区，仍由用户确认范围并发送。答案阅读按需加载Markdown/公式，
原始逐字输出可展开；引用继续绑定原Run和不可变span。此展示整合不改变后端执行、
评分、授权或发布规则，最终浏览器验收仍未完成。

显式本地研究组合使用同一来源获取接口与不可变版本。Normal的原始问题召回和Agent
显式locator规划有各自的执行合同，不能由底层共用Retriever推定能力等价。
`/v1/runtime-capabilities`描述已配置的后端组合，不证明有效授权、活跃进程或模型质量；
执行前还会检查manifest、期限、进程及资源身份。

### History、State 与当前 Evidence

生产历史读取仅投影已接受身份、原始请求、scope、关系与版本化 State，不把旧 answer、Citation、EvidencePack 或 PDF geometry 带入解释输入。完整持久结果仍保留，投影不截断问题或改写已接受记录。

近期分支与匹配分支提供有界待检查来源；解释模型显式声明 Relevant History，再由应用验证精确 Acceptance/Turn 身份、完整纠正关系、scope、State 来源和继承事实。Recent History 的候选资格不等于相关性；候选中的未选来源也不自动进入生成。当前没有公开的数值历史权重。

指代或省略使用原始问题中的准确 mention 与已授权来源值形成查询；歧义走澄清路径。Working State 只包含实际继承、仍有效且在当前范围内的结构化状态，允许真实为空。较旧来源仍受原有匹配条件与扫描上限约束，未声明无限历史语义召回。

解释之后重新执行当前文档检索。History/State 提供意图，Current Evidence 支持回答，两者使用不同类型与校验边界。无当前引用时发布证据不足结果，并跳过 generation。

### 检索与引用

结构化检索以 RetrievalChild 召回，使用 multilingual-e5-small Dense、BM25 与 RRF 融合，再由 bge-reranker-v2-m3 精排。Parent 扩展保留来源，EvidencePack 受证据数量与 token 预算约束。引用最终绑定 EvidenceSpan 身份和不可变文档版本，不绑定临时排名。

生成结果先校验引用标签，再在 Acceptance 事务内核对授权版本、EvidencePack、原文区间与来源身份。PDF.js 使用已保存的页码与几何位置定位原始 PDF。旧 Run 保留其配置和证据身份，不通过重新解析覆盖旧 span。物理引用校验不独立证明自然语言答案的语义支持。

Office来源使用package/part/path及canonical字符跨度定位，不伪造PDF页码；支持范围和
公式缺口随来源版本保存。原生Word公式与选定Equation对象读取不表示兼容整本3GPP的
所有格式。完整规则/条件能否进入预算内的实际模型输入，需要按保存的请求验证。

PG保存的不可变Version登记信息进入snapshot，再由同一来源表投影用于Normal、解释
与Agent。模型可见kind、版本、发布方、登记及已显式捕获的catalogue_status；完整URL/
manifest哈希留在快照。旧版本没有的登记字段保持缺失，不能回填旧身份；`approved`
等目录状态不自动证明技术共识，也不授予原文外发权限。见
[ADR0127](adr/0127-registered-source-metadata-in-model-input.md)。

## 原生候选、有限校验与发布

Conversation/Agent的原生模型候选可独立保存在PG，绑定实际请求/响应与可见引用；
诊断GET不是Final发布接口。显式 `bounded-source-validation-v1` 策略记录有限引用、
字面算术及受限修正检查，Publisher按预声明资格、来源权限和当前owner/fence提交。
这些检查仍标记语义支持未认证，不能以eligible推定答案正确。

可选grounded review是另一次独立授权的有界调用。原生候选保全、已报告编辑核对、
有限校验和事务发布各有责任；不能通过增加Review层数、放宽解析或默认回退来发布
未经验证的草稿。对应取舍见[ADR0119](adr/0119-native-candidate-retention-before-review.md)
和[ADR0120](adr/0120-shared-source-acquisition-and-bounded-candidate-validation.md)。

## 摄取与索引发布

```mermaid
flowchart LR
    Upload[PDF / DOCX / XLSX Upload] --> API[FastAPI]
    API --> Blob[LocalBlobStore]
    API --> Job[PostgreSQL Job / DocumentVersion]
    Job --> Redis[Redis]
    Redis --> Worker[Celery]
    Blob --> Worker
    Worker --> Parse[Parse / Chunk]
    Parse --> Encode[Encode / Index]
    Encode --> QD[(Qdrant)]
    QD --> Ready[PostgreSQL READY commit]
    Blob --> View[Evidence / immutable original source]
```

逻辑 Document 与不可变 DocumentVersion 分开。摄取 Job 先写入 PostgreSQL，再经 Redis 通知 Celery；worker 解析、分块、编码和写索引，并以持久尝试身份隔离外部写入。只有 durable READY 提交完成后，查询才可使用该版本索引。失效尝试不能发布为当前有效版本。

| 组件 | 责任 |
| --- | --- |
| PostgreSQL | 文档版本、Job、Conversation/Turn/Run、Acceptance、期限、授权计量与持久 Trace；业务权威 |
| Qdrant | 带类型、版本及尝试约束的可重建 Dense/BM25 索引 |
| Redis | 可恢复的 Celery 任务通知传输 |
| Celery | 异步解析、编码、写索引；状态回写 PostgreSQL |
| LocalBlobStore | 内容寻址原始来源与 canonical artifacts |
| 本地 E5/BGE gateway | 编码与精排；独立于计费生成提供商 |

同步 Conversation 查询不使用 Redis/Celery。当前实现使用 LocalBlobStore；没有部署云对象存储。

## 可靠性与并发

持久准入、ProviderPhase 授权计量与执行状态绑定精确请求、owner/fence、head、scope 和绝对期限。安全 retry 有限且要求已知未执行证明；不确定提供商结果保留 UNKNOWN 与预算占用，不自动重派。取消、恢复和完成按事务顺序竞争，过期结果不能越过发布检查。恢复工具显式执行 reconciliation，不调用提供商。

执行允许至少一次，保证有效结果幂等；不声明物理投递恰好一次。取消会阻止失效发布，但不能保证停止上游计算。详见[可靠性](V02B_RUNTIME_RELIABILITY_M1.md)与[可观察性及恢复](V02B_OPERATIONAL_OBSERVABILITY_M2.md)。

Acceptance 将已有 SQLAlchemy Session 传给证据与 Citation 读取，避免同一 Transaction 递归 checkout 耗尽 Connection Pool。知识库、Document 与 DocumentVersion 的只读来源检查使用 PostgreSQL `SELECT … FOR SHARE` 到事务结束，使读者可重叠，同时阻止冲突来源修改；Conversation 与 catalog writer 仍使用独占锁，提交前仍检查 owner/fence/head/deadline。

指定本地合成 HTTP/PostgreSQL 工作量在并发 5 时，p95 由 2824.3 降为 1943.7 ms，成功吞吐由 1.919 升为 2.925 workflow/s。模型、检索和提供商响应是合成的；单独的小型真实 Qdrant 测量使用原创三条数据与合成二维 embedding。完整方法、失败分母、共享主机影响与复现步骤见[并发测量](V02B_CONCURRENCY_PERFORMANCE_M3.md)。这些观测不定义生产容量。

## 检查页面与可用性

- Run/Trace Inspector 从认证、固定版本检查后的持久记录读取生命周期、阶段诊断、可用耗时与安全计量。
- Publication Inspector 显示实际 Acceptance、已发布 State 摘要及当前 Conversation head。后续 head 已前进时，旧 Acceptance 仍保留原身份。
- Context Inspector 将持久查询、使用来源与当前证据和可选观察细节分开。细节仅在本地记录与 durable provider phase 请求／响应哈希、当前 request/scope/head、各源 Acceptance/Admission 及解释指纹一致时展示；缺失或不一致分别标注 `NOT_RECORDED` / `UNVERIFIABLE`，不会推测为空输入。候选分支与近期归属仅来自本地观察，未作为独立持久事实保存。
- Operations 使用有界认证读取及可用的服务探测，展示当时可观察状态；不会进行 LLM 健康调用。检查页面不授予执行权限，也不自动恢复或重派。

默认 Conversation runtime 未配置执行授权。真实生成需要服务器端精确policy、校验过的
tokenizer及有限调用/token/费用/期限额度。本地后端要求有效manifest、权重/执行器和进程
身份；外部后端要求对应Key与来源外发许可，不把两种授权混用。配置缺失、过期或身份
不符均fail-closed。`/health/ready`只表示持久API可读与启动迁移完成。

## Evaluation Core与发布决策

复用既有Evaluation Core与Workspace，保留dataset、问题、source/version、Gold/rubric、
模型和配置身份以及append-only评分。比较使用匹配任务与明确分母，RFC主32题和治理题
分别报告；历史版本与新候选不能拼接最好答案。实际Trace的stage observations用于归因，
缺失观察保持UNKNOWN，不把召回、Final交付、完整答案、必要方面、Claim Support和
严重错误合为一项成功指标，也不自动推断生成阶段的语义原因。

正式发布仍要求主32题至少27完整PASS、必要方面≥85%、已审核关键Claim Support≥90%、
阻断严重错误0，另满足既定可靠性、Human、独立Test和Owner GO。当前工程候选和单题
AI开发预审不构成这些正式认证；最新实际分数与缺口以[质量收敛主线](V030_QUALITY_CONVERGENCE.md)
及其引用的原始实际证据为准。

## 实现入口与历史记录

当前实现入口：[`conversation_runtime.py`](../src/citeweave/conversation_runtime.py)、[`history_relevance.py`](../src/citeweave/history_relevance.py)、[`conversation_history_pg.py`](../src/citeweave/conversation_history_pg.py)、[`conversation_evidence.py`](../src/citeweave/conversation_evidence.py)、[`conversations.py`](../src/citeweave/conversations.py)、[`context_inspection.py`](../src/citeweave/context_inspection.py)。

架构取舍与 schema 影响保留在 [ADR 目录](README.md#设计与历史记录)。原本附于本页的历史实施状态、授权和计数已原文移至[架构实现历史记录](history/ARCHITECTURE_IMPLEMENTATION_RECORDS.md)，不作为当前安装或执行权限。
