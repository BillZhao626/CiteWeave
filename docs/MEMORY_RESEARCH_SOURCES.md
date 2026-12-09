# CiteWeave Memory 专项来源与岗位考点

北京时 2026-12-09 至 12-10 核对。按职位原页或面经原帖身份去重，优先保留可核查细节。代码 M 记忆与更新，R 检索与证据，B 上下文、延迟或成本，S Runtime、持久化和可靠性，E 评测与可观测。每条资料可命中多个考点。计数仅描述这批有意选取的材料，无法估计市场占比或企业面试频率。

|资料类别|条目数|M|R|B|S|E|
|---|---:|---:|---:|---:|---:|---:|
|招聘|8|6|5|2|7|4|
|公开面经|4|1|1|1|0|2|
|二手面经|1|1|1|0|0|1|
|模拟练习|3|2|3|2|1|1|
|技术题解|1|1|0|1|1|1|
|合计|17|11|10|6|9|9|

职位中的 Memory/System 要求直接连接上下文检索、状态持久化与可运维性。面经中的追问落在一个更窄的点上，如何证明选对了历史、答案受当前证据支持、错误结果能定位和恢复。本轮用 D01 的 Oracle 对照、H08 的错误绑定、H14 的隔离、实际 Token 和请求账本连接这些考点。技术文献独立列在下方。

## 岗位与面试样本

- 1. **招聘 · Letta · Research Engineer / Scientist, Memory**。研究长期记忆、多 Agent 共享及面向应用的实验。索引摘录可读。（M E） [资料原页](https://jobs.ashbyhq.com/letta/fc0ae0d3-bc03-4afd-ab79-299444885e88/)
- 2. **招聘 · Mem0 · Research Engineer, Agent Memory**。记忆与召回研究，兼顾 API、数据契约、评测和延迟成本。原页直开受限，使用已索引招聘正文。（M R B S E） [资料原页](https://jobs.ashbyhq.com/mem0/63632678-661b-41d1-9cbd-ad91361bc956)
- 3. **招聘 · Anthropic · Staff+ Software Engineer, Memory & Search**。从后端到工具和界面负责 Memory/Search，要求 Agent、检索和上下文设计经验。（M R S） [资料原页](https://job-boards.greenhouse.io/anthropic/jobs/5456453008)
- 4. **招聘 · OpenAI · Software Engineer, Search Infrastructure**。检索和排序编排、延迟分析、来源归属、可复现 A/B 和可靠发布。（R B S E） [资料原页](https://openai.com/careers/software-engineer-search-infrastructure-san-francisco/)
- 5. **招聘 · Smartsheet · Sr. Software Engineer I, Agent Engineering**。Runtime 负责 orchestration、子 Agent、memory、context management 和 MCP 接入。（M S） [资料原页](https://job-boards.greenhouse.io/smartsheet/jobs/8412206)
- 6. **招聘 · Helios · Staff/Senior Software Engineer, Agent Engineering**。要求生产 Agent、检索、证据治理、持久化和非确定故障诊断。索引摘录可读。（M R S） [资料原页](https://jobs.ashbyhq.com/helios-intelligence-platforms/918087ca-da9b-4606-a58e-e9030a4db56d)
- 7. **招聘 · Harvey · Senior Software Engineer, AI Platform**。建设共享的 context management、session state 和 memory 平台。索引摘录可读。（M S） [资料原页](https://jobs.ashbyhq.com/harvey/d00dc18e-862b-4391-a3f1-5cd49c07f8e7/)
- 8. **招聘 · OpenAI · Engineering Manager, ChatGPT Search Infrastructure**。跨团队检索编排、服务、实验、评测和可观测性。该条用于系统设计取舍。（R S E） [资料原页](https://openai.com/careers/engineering-manager-chatgpt-search-infrastructure-san-francisco/)
- 9. **公开面经 · 迅雷 Agent 一面**。自述问到召回相似历史后如何复用旧方案，以及 rerank 的作用。（M R） [资料原页](https://www.nowcoder.com/discuss/932392798559432704)
- 10. **公开面经 · 字节 Agent 二面**。公开记录列出上下文窗口总 token 的追问。与面栈转载按同一条计。（B） [资料原页](https://www.nowcoder.com/feed/main/detail/675f834ce9fa4a29b2c413d87241e6bb)
- 11. **公开面经 · 美团 AI Agent 一面 · 可验证性**。公开叙述着重如何证明 Agent 有效。二次转载和汇总排除。（E） [资料原页](https://www.nowcoder.com/feed/main/detail/a826dc9c857e4351bde7dc1d43840072)
- 12. **公开面经 · 美团二面 · 可信输出**。提到采纳率、识别幻觉和证明报告可信。与上一条的原帖不同。（E） [资料原页](https://www.nowcoder.com/feed/main/detail/886316b114144a8da0ef3438ba028588)
- 13. **二手面经 · 快手 Agent 开发复盘镜像**。公开镜像整理了项目上下文分层、检索过滤、重排与效果衡量。作为转述看待。（M R E） [资料原页](https://github.com/Lvyizhuo/MyProject-SDAgent/blob/master/docs/%E9%9D%A2%E7%BB%8F/%E7%89%9B%E5%AE%A200-%E5%BF%AB%E6%89%8BAgent%E5%BC%80%E5%8F%91%E9%9D%A2%E7%AD%8B.md)
- 14. **模拟练习 · 月之暗面 Agent 岗整理**。模拟与解题资料，覆盖工作状态、长期召回、工具返回预算和图式编排。（M R B S） [资料原页](https://www.nowcoder.com/discuss/922643334898647040)
- 15. **模拟练习 · 字节 AI Agent 一面整理**。整理的长会话裁剪、摘要、增量记忆和检索预算题。（M R B） [资料原页](https://www.nowcoder.com/discuss/933733520864706560)
- 16. **模拟练习 · 携程 Agent 项目一面整理**。用于练习 paired A/B、无答案与多证据联合覆盖。（R E） [资料原页](https://www.nowcoder.com/discuss/958352057415602176)
- 17. **技术题解 · 阿里云开发者社区 · Agent 记忆基础概念**。社区作者用记忆生命周期和分层题解讲成本、最终一致、更新和评测。（M B S E） [资料原页](https://developer.aliyun.com/article/1782904)

## 技术来源如何改变实验

|阅读材料|具体采用|本轮边界|
|---|---|---|
|OpenAI Goals、迭代研发、ExecPlan|启动时固定成功条件和预算，把首败、决定、当前里程碑写进可续接计划。主要机制与验证分开提交。|主指标预先冻结。首跑的并发护栏干扰保留，另做新题串行复验。 [Goals](https://developers.openai.com/cookbook/examples/codex/using_goals_in_codex) · [迭代研发](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex) · [ExecPlan](https://developers.openai.com/cookbook/articles/codex_exec_plans)|
|OpenAI Conversation state、Compaction|把对话连续性、实际输入 Token 和可审计业务状态分别度量。回答预算同时记录输入、输出与推理用量。|API 延续身份仍涉及历史输入计量。压缩项可缩小工作上下文，但不透明内容很难逐条证明证据权限、引用与撤销关系。 [Conversation state](https://developers.openai.com/api/docs/guides/conversation-state) · [Compaction](https://developers.openai.com/api/docs/guides/compaction)|
|Agents SDK Sessions 与两个 Cookbook|阅读 SQLiteSession 对 `session_id` 的用量限定和按插入顺序读取，以及最近 N 个用户轮次裁剪、摘要交接、按阶段和阈值 compaction 的例子。以近期窗口作简单对照。|保留 CiteWeave 的 AcceptedHistory 紧凑、可追溯投影。暂不写自由文本摘要，避免重复派发、丢失条件或污染。 [Sessions](https://openai.github.io/openai-agents-python/sessions/) · [SQLiteSession 源码](https://github.com/openai/openai-agents-python/blob/main/src/agents/memory/sqlite_session.py) · [短期状态](https://developers.openai.com/cookbook/examples/agents_sdk/session_memory) · [可靠压缩](https://developers.openai.com/cookbook/examples/agents_sdk/building_reliable_agents_memory_compaction)|
|LangGraph Memory 和 Persistence|区分线程 checkpointer 与跨线程 Store。将 Working State 投影和有范围的过去用户轮次分开显示。|坚持会话、知识库与不可变版本三层隔离。跨会话记忆和偏好生命周期尚无本项目证据。 [Memory](https://docs.langchain.com/oss/python/concepts/memory) · [Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)|
|MemGPT|借用有限工作上下文与外部历史的分层思路。回合存储可大于任一模型请求。|使用既有 PG 有界读，省去模型分页工具和多次执行开销，仅在实际缺口触发历史增加。 [论文](https://arxiv.org/abs/2310.08560)|
|Mem0|把摄取、提取、合并和访问分开考虑。比较原始历史、结构化信号和准确性／成本的不同责任。|CiteWeave 不需要跨会话事实提取。优先复用已接受用户轮次与同事务状态，跳过向量记忆服务和额外写入模型。 [论文](https://arxiv.org/abs/2504.19413) · [开源实现](https://github.com/mem0ai/mem0/blob/main/mem0/memory/main.py)|
|Zep / Graphiti|时态知识图谱将事实的有效区间和失效关系建模。本轮对照用户纠正、部分失效与范围变窄。|单会话现有不可变 Acceptance、状态项替换与来源关系足以表示本批纠正。没有加入图数据库或推断全局知识真伪。 [论文](https://arxiv.org/abs/2501.13956) · [Graphiti](https://github.com/getzep/graphiti)|
|LongMemEval 和 V2|按历史定位、陈旧更新、当前前提与缺证将能力拆开。借鉴 turn/session 粒度、检索度量和人工标注任务，加入 Oracle 与前提缺失负例。|样本是初次执行的 CiteWeave 技术问题和作者构造前缀。没有运行公开榜单，也没有拿它当独立盲测。 [论文](https://arxiv.org/abs/2410.10813) · [评测实现](https://github.com/xiaowu0162/LongMemEval) · [V2 论文](https://arxiv.org/abs/2605.12493) · [V2 实现](https://github.com/xiaowu0162/LongMemEval-V2)|
|近期补充材料|Redis 研究区分原文、提取与混合召回。Obsolete Facts 讨论召回正确内容后仍需处理旧事实。Anthropic 的 JIT 写法强调按需加载高信号内容。|本轮用 H08/S02 观察“有候选仍错绑”的现象，用 H15 分离旧回答和当前证据，用同预算 BM25 作为离线竞争方法。以上来源的准确率和速度不迁移到 CiteWeave。 [Redis LongMemEval](https://redis.github.io/redis-ai-research-public/longmemeval-agent-memory/) · [Obsolete Facts](https://arxiv.org/abs/2610.36308) · [Effective context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)|

## 技术资料与版权

本轮实际入库三个 PDF 从固定上游版本生成，正文索引仍以该投影的不可变版本 ID、页码和字符位置为准。清单记录原始提交、许可、SHA-256 和来源标注。Hyperfine 的首个投影触发字符映射守门，迁移到已有核验过的同上游版本修订投影。首次入库失败留存，修订绑定发生在该组任何 Provider 派发前。 [pytest 跳过与 XFAIL](https://docs.pytest.org/en/8.4.x/how-to/skipping.html) · [pytest 参数化](https://docs.pytest.org/en/8.4.x/how-to/parametrize.html) · [restic 0.17.3 restore](https://restic.readthedocs.io/en/v0.17.3/050_restore.html) · [Hyperfine 上游固定 README](https://raw.githubusercontent.com/sharkdp/hyperfine/12fec42098642a19855ead34c8cb1e0be28c8ead/README.md)

供应商计量选用已验证 deepseek-flash 调用。账户只核对可用性与覆盖额度。费用使用公共 CNY 高峰未命中价建立保守上界，实际扣费以账单为准。 [DeepSeek 模型与价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) · [余额接口](https://api-docs.deepseek.com/api/get-user-balance)
