# CiteWeave Memory 与多轮 Context Engineering 专项

**采用决定。** 保留 `lexical-v1` 作为显式研发候选，默认 `current-v1`。第二轮 `lexical-guidance-v2` 保留为可复验的负结果。正式发布标签仍为 v0.2.0。

## 产品链路和机制

`Conversation` 持有范围和已发布 head，`Turn` 记录原始要求，`Run` 记录一次执行，`Acceptance` 事务提交当前答案和状态。Interpreter 在固定范围内区分 Recent History、明确选择的 Relevant History 和活动 Working State。解析当前意图后重新检索已 READY 的文档，组装 EvidencePack，再由 Writer 生成。引用绑定当前范围内的版本与位置，语义支持需要另核。 [权威状态](../src/citeweave/conversations.py) · [执行入口](../src/citeweave/conversation_runtime.py) · [证据链](../src/citeweave/conversation_evidence.py)

现行 Normal Conversation 在解释前用 scope 和 head 读取历史，此时通常没有区分任务的信号。超过最近两轮的旧前提需要通过关系或活动状态来源才能进入候选。D01 的实际基线漏读用户的 `strict=True`，按 pytest 默认规则回答 XPASS 不会使测试失败。显式补入同一旧轮后，真实 Oracle 回答正确。D02/D03 的文档可独立支持答案，找回旧轮未改变主结论。

`lexical-v1` 从已准入的当前 Turn 取搜索词。在同一会话、固定版本范围内，以至少两个共同的英语词素补充最多两个未提供的旧关系组。保留原候选顺序，连同纠正或依赖关系一起提供。超额可选组整体放弃。模型仍须声明实际相关来源，系统仍会验证精确的可继承信号。该机制只增加一次有界 PostgreSQL 查询。无迁移、外部记忆索引、额外模型阶段或前端布局变更。 [ADR 0143](adr/0143-bounded-lexical-conversation-recall.md) · [PG 候选](../src/citeweave/conversation_history_pg.py) · [历史选择](../src/citeweave/conversation_history.py)

## 同题结果

首批使用 8 组开发诊断，其中 6 组有真实 Oracle。确认 16 组、备用 6 组、串行复验 6 组预先冻结，分别保留曝光状态。常规比较用同一服务配置、DeepSeek Flash、文档版本、输出任务和限额。测量阶段用户问题走真实 `POST /v1/conversations/{conversation_id}/turns`，观察与发布均由实际产品负责。表中多轮前缀是通过持久化核心回放的作者标注意图，其中旧回复明确标记为控制数据。两条完全实时的前后轮链单独记录。长前缀有 23、25、26、30 个已接受回放轮。各轮完整实际输出与失败收录在本地核验包中。

|指标|主确认 · 当前 → 词法补充|串行复验 · 当前 → 词法补充|
|---|---:|---:|
|候选包含所需旧轮，有明确 Gold 的位置|3/12 → 12/12|1/4 → 4/4|
|候选 Turn micro Precision|3/28 → 12/38|1/10 → 4/14|
|模型声明所需旧轮|3/12 → 9/12|1/4 → 4/4|
|已发布 Trace 实际使用所需旧轮|3/12 → 8/12|1/4 → 4/4|
|Strict|8/16 → 10/16|2/6 → 5/6|
|必要方面覆盖|15/28 → 20/28|4/10 → 8/10|
|Strict 胜 / 平 / 退（候选）|4 / 10 / 2|3 / 3 / 0|
|没有用户答案的配对数|7|1|
|持久接受|12/16 → 13/16|5/6 → 6/6|
|历史读中位数，毫秒|16.461 → 23.111|13.253 → 19.873|
|历史读 SQL 次数|6 → 7|6 → 7|
|历史读负载中位数，字节|2,716.5 → 4,035.5|2,716.5 → 5,339|
|双阶段且两侧已发布，配对数|7|5|
|上述配对实际总输入 Token 中位数|7,401 → 7,863|7,262 → 8,115|
|上述配对 E2E 中位数，秒|13.86 → 14.45|14.03 → 15.21|

先按冻结成功条件对实际正文和当前引用进行非盲开发审阅。Strict 要求已有公开结果并覆盖必要方面，给定前提必须应用正确。未评估的开发位置明确保留为缺失。主确认的 9 对双方均接受结果在 Strict 上全平。H01/H10/H13 有一侧 Writer 的完整请求哈希与另一侧相同，第二个阶段被试验账本的防重复派发护栏挡下。另有 H02 连接异常、H03 返回来源校验、H06 引用校验、H07 未供给的导航别名。串行复验保持候选代码和打分规则，将同题两侧先后执行。五对双方均成功发布中有两项真实内容改善。样本规模和并发负载仅支持探索性结论，未测服务 SLO。

### 如何解释收益与失败

- **I01、I03。** 当前 I01 按“若 KeyError 在允许列表中”给条件性 Yes。候选找回 `(ValueError, RuntimeError)` 后回答 KeyError 是普通失败。I03 的 26 轮前缀里，基线借用了近期的 “shell pipeline” 并给条件答案；候选选中远处 `--shell=none` 后正确回答该次测量不会展开波浪号。
- **I02。** 候选正确继承了 `--delete --include /foo --dry-run`，双方实际 Writer 输入都缺少删除还受筛选限制的句子。两侧都把总则扩大到范围外，属于材料性技术错误，已有物理引用不足以挽救答案。此轮只运行问答。
- **H05、H08 及备用 S02。** H05 提供了正确的 `never` 旧轮，解释器仍选择空历史。H08 真正找回了 `--warmup 3`，却选用近期的运行次数。第二轮给真实候选 ID 附加场景提示，备用集 Strict 3/6 两侧相同，必要方面 7/10 两侧相同。4 个双方完成双阶段的配对中实际总输入中位数 7,929.5 → 8,143。S02 两侧仍以条件分支混用预热和计时次数。
- **真实写入的缺口。** 第一条实时 D01 链有四轮已发布，返回时找回首轮，却没有可继承的 typed signal，最终由 `topic_return_provenance_required` 阻止。第二条三轮实时链明确要求本会话记住 `strict=True`，首轮正确作答，但仍没有生成活动记忆项。最终答案正确拒绝把 XPASS 当作发布许可，却把已知 strict 配置重新表述成条件。这两例将下一步定位到写入准入及后续来源重绑定。
- **状态和隔离。** H11/H12 两侧各一次有效更正投影并使用，I04 串行复验同样生效。H14 不展示范围外旧设置，H15 不沿用错误旧回复。受测主确认与串行复验共 220 条已发布引用中，逐条扫描的版本范围误绑为 0。I01 认证后按同一 Key 重提交返回相同 Run，前后结果字节相同，账本零增量。未授权读为 401，跨会话访问为 404。

### 竞争方案和研究判断

以 12 个主确认 Gold 位置计算，纯最近两轮召回 1/12，近期加 BM25 旧轮 Top2 召回 12/12（候选 44 条），全部有范围的用户历史 12/12（95 条），词法补充在真实 Runtime 12/12（38 条）。BM25 和全历史是离线位置对照，没有答案得分。开发 Oracle 6/6 看见正确位置，5/6 最终使用。两轮采用简单有界方案，延后跨会话来源和摘要写入。英语词法缺少稳定的中文和同义表达覆盖；主要材料来自三个软件工具的手册。 [官方资料、论文取舍与岗位数量](MEMORY_RESEARCH_SOURCES.md)

## 产品浏览与证据

浏览器真实操作从工作区打开已有会话、查看持久答案、点击 E9，并检查 Context Inspector 中的 Relevant/Recent/Working State。D01 的演示采用回放前缀和实际焦点回答。pytest.pdf 第 11 页有原文高亮，D01 已发布答案有 8 条当前引用，Inspector 显示 49 条新检索片段、1 条明确相关旧轮、2 条近期候选、0 活动项。完全实时 D01 焦点视图显示 UNKNOWN、未发布、无检索结果。浏览器看到的发布地址是 `/runtime/publication?run=41a2dd96-9ea0-4988-a8af-c57d0c6d2b28`，观察地址是 `/runtime/context?run=41a2dd96-9ea0-4988-a8af-c57d0c6d2b28`。这些 ID 属于该次隔离库。

导航版解释的旧 Inspector 路径遇到扩展 wire 时显示不可核验。本轮将实际用于发布的 typed draft 保存在可选本地回执。检查仍绑定实际 Provider 哈希和不可变来源，重算的解释必须匹配已发布指纹后才能显示。旧的不可核验记录和实时失败保留原状态。 [Inspector 验证](../src/citeweave/context_inspection.py)

## 授权、复现与检查

本轮共保留 **154 次**外部派发，153 次 Provider 完成、1 次外部 UNKNOWN。预算实际预留 ¥9.809656，按已知用量高峰未命中价及未知情况最坏预留计算上界 ¥2.100132。只读余额探测、SQL、重放和浏览器读回不计模型请求。账本数据与真实扣费分开。没有重复发送 UNKNOWN 的请求。 [DeepSeek 费率](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)

- 基线产品复制 checkpoint 为 `6c879f9`，首次词法候选为 `b0f4607`，导航 Inspector 核验为 `9fbdf21`，第二轮提示为 `e02d2f3`，串行驱动器为 `7e882cc`。三个冻数据文件按原始字节保存。原工作树的未提交成果保留。复现词法候选使用 server-owned `RuntimePolicy.history_recall="lexical-v1"`；常规回滚配置为 `current-v1`。
- 发布入口 `scripts/check_release.py` 已跑后端 Ruff、2974 个离线通过、145 个跳过和 558 个集成未选；前端 104 通过，lint、typecheck、build 和生成契约一致。真实 PostgreSQL 单独 76 通过。离线跳过主要是隔离工作树缺少历史私有回执或 tokenizer，以及 Windows 的 symlink 条件。前端有既有 chunk-size 提示。
- 从指定 worktree 运行 `python -m benchmarks.memory_study --help` 查看活体实验参数。依据 `scripts/ci_owned_services.py start` 准备独占 PG、Qdrant、Redis 与本地模型网关，传入生成的服务配置、固定来源目录和 rights JSON、本地官方 tokenizer 及新忽略输出目录。现行、候选对照使用 `--group serial --arms current candidate --max-calls 24 --max-yuan 1.8`；加入 `--live-demo` 时用独立更高的有限 cap。每组的历史首跑不得覆盖。
- 无模型复算运行 `python -m benchmarks.memory_study_metrics --root <study-root> --assessment <adjudication.json> --out <metrics.json>`，从本地核验包解开的原始目录和评分可还原分数、候选命中、延迟和费用上界。已入库的 PDF 与许可记录一起提供。不同日期的活体 Provider 回复可能变化；历史包可核对原执行字节。
- **下一轮最高价值任务。** 针对明确“记住”的用户约束做来源可验证的写入准入检查，执行完全实时的首轮、切题、回返和显式纠正。保留无写入意图的独立负例，监测无意入库与陈旧前提。I02 的条件限定和生成语义验证需要单独评估。当前证据适合研发候选，不足以晋级默认或正式发布。

[面试题、项目故事与自测](MEMORY_INTERVIEW_GUIDE.md) · [研究和岗位来源](MEMORY_RESEARCH_SOURCES.md) · [执行计划](MEMORY_EXECPLAN.md)
