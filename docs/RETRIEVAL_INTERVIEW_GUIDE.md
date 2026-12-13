# CiteWeave Retrieval · 26 core interview questions

## CW-01 补充：Grounding 与阅读体验

2026-12-13。沿用现有“失败位置—源码—实际证据—局限”的故事结构；不新增整套题库。

**看到证据为什么仍答不好？** 同一文档规则可以支持两个条件，但当前会话已约定
其中一个。L01/16 丢失合法状态选择后，Writer 即使把默认/strict 两条规则都引用
正确，仍没有解决用户的具体问题。这是上下文前提与文档事实共同组成任务正确性，
不能用 Pack 召回或 quote 逐字通过替代。R08 的固定空泛拒答还缺少实际选择集、
快照和 dry-run 信息请求；本轮未修复或重新计分。

**连续阅读怎样避免虚假引用？** 实际 PDF 的 block 可能只是一行。GUI01 的 E21
只包含一句前半段，E22 是独立原文身份。阅读端按已发布父节点的完整成员顺序展示
同页上下文；每个 block 先验证版本、源哈希、逐字 quote、codepoint 偏移与坐标。
本答案实际引用的区间分别高亮，其他文字作为阅读上下文。不能把邻文新增为证据，
也不能把跨 block 的两个偏移合成一个假的大范围。JS 用 `Array.from` 处理 Python
codepoint 偏移，防止 emoji 前缀造成 UTF-16 错位。
[服务](../src/citeweave/reading_context.py) ·
[显示与独立身份](../apps/web/src/citation-passage.tsx)。

**能宣称什么收益？** 实际1280×720页面正文由238px变428px，输入与长文滚动可用；
真实引用→PDF定位→连续段落→Context 路径保持。相同答案文本和引用 JSON 不变，
这证明阅读交互改善及内容保护。输入组织候选没有新模型结果，因此没有证明回答
质量提升，更不能外推广泛泛化。讲故事时把产品体验和模型质量两项证据分开。
[完整结果与未达到项](CW01_RESULT.md)。

Use the actual route and one failure to answer. The current implementation is
an independently implemented evidence RAG, not a claimed reimplementation of an
employer system. [Measured results and limitations](SYSTEM_QUALITY_REPORT.md) ·
[Research/JD/report provenance](RETRIEVAL_RESEARCH_SOURCES.md).

1. **从用户问题到最终答案，哪些阶段会丢信息？**
   Memory 决定当前前提，Interpreter 保留意图；Dense/BM25、RRF、BGE、seed、Parent 扩展和 Pack 分别可能丢证据，Writer 也可能误用已有证据，Acceptance 还可能拒绝发布。I02 的局部固定查询和实际产品查询失败位置不同，必须先看实际 wire。[执行入口](../src/citeweave/conversation_runtime.py)。追问：正确证据在 BGE5，为什么用户仍答错？

2. **Dense retrieval 在项目里具体怎么做？**
   常规研究组合使用固定 multilingual-E5-small 身份、query/passage 前缀和归一化向量，经授权版本的 Qdrant build 查询。双编码可预计算文档向量，但技术术语、否定和细小条件不保证正确匹配。本轮没有训练新 embedding。[身份](../src/citeweave/embeddings.py) · [检索](../src/citeweave/structural_retrieval.py)。追问：为何不能只说“用了 BGE”？本项目生成、embedding、reranker 是不同模型。

3. **BM25 的 k1、b、IDF 各解决什么？**
   k1 控制词频饱和，b 调整长度归一化，IDF 降低常见词权重。实际代码 k1=1.5、b=.75，查询每个不同词只投一票；词典和语料属于冻结快照。别把 Elastic 的默认 k1=1.2 当成本项目参数。[实现](../src/citeweave/retrieval.py)。追问：重复输入同一个标识符会加权吗？这里不会。

4. **中文和函数名如何处理？**
   英文/数字允许标识符中的点、下划线和部分路径字符；中文用固定 jieba、关闭 HMM。需要核对 tokenize 后的实际词项。分词不是实体绑定，更不能把 `--warmup 3` 解释成测量次数。[分析器](../src/citeweave/retrieval.py)。追问：保留函数名就解决了参数条件吗？没有。

5. **为什么用 RRF，而不直接相加 BM25 和 cosine？**
   两种分数的尺度不同。这里融合去重后的名次，按 1/(60+rank) 累加，固定 ID 打破平局。不能用 k=60 的论文先例宣称本语料最优。[融合](../src/citeweave/retrieval.py)。追问：重复命中同一分支如何避免重复投票？

6. **Cross-Encoder 与双编码有什么取舍？**
   BGE-reranker-v2-m3 联合编码 query/passage，更贵且只能重排已召回候选；现有研究组合给至多60个候选，pair 限额512 tokens。增加 CE 深度不会自动增加实际 Pack。[重排](../src/citeweave/structural_retrieval.py)。追问：正确证据被排到32，是否必定是 embedding 的错？

7. **如何防止 tokenizer 截断制造虚假的好结果？**
   文档构建、query、CE pair 和最终 Pack 分别有实际 token 检查。检查返回的 token 身份/计数，不把字符串长度当模型 token。本轮 BGE proxy、外部模型实际 usage、保守 wire 预留分别报告。[契约](../src/citeweave/structural_contract.py) · [计数](../src/citeweave/context_tokens.py)。追问：为什么保守预留远高于账单估计？

8. **父子检索的意义是什么？**
   小 child 负责可定位召回，Parent/邻居提供完整条件。扩展仍受版本、成员关系、可信结构、页和预算约束，不能把整页当作无条件上下文。[选择器](../src/citeweave/evidence_selection.py)。追问：扩展为什么会把不相关的快照统计放进 I02？预算分配顺序也要测。

9. **I02 的最早失败到底在哪？**
   上一轮 source-completed 查询的限定句是 BM25 1/BGE5，丢在四 seed；本轮真实四臂没有补入旧参数，限定句变成 BM25 26/RRF42/BGE32。不能拿前一种局部路径替代后一种产品路径。[实际记录入口](../benchmarks/system_quality.py)。追问：你如何证明不是 Writer 看到了限定句却忽略？比较实际 Writer Pack。

10. **为什么先试五 seed？失败后学到了什么？**
    第一失效点若是 seed cap，复用已有显式限额比重建索引简单。固定查询从2047降到1958 proxy tokens并补入条件；实际四臂仍全错。它证明了一个局部预算问题，没有证明完整产品获益。[ADR](adr/0144-system-quality-lifecycle-and-seed-budget.md)。追问：为什么不能写“Recall提升，所以采用”？

11. **第二轮具体改了什么，如何避免定制答案？**
    对最高排位 child 末尾未闭合的英文句子，使用已有原文成员关系和物理行几何，优先准入其已索引后继。没有 `restic`/`--delete` 等题目关键词，没有修改文本或 BGE 排名；仍是四个 seed 和原预算。Acceptance 重证版本/artifact/ordinal/连续关系。[机制](../src/citeweave/ranked_boundary.py)。追问：中文或大写开头的续行怎么办？当前保守地不适用。

12. **为什么没采用 Contextual Retrieval 或知识图谱？**
    已经在完整候选池里的句子，增加索引上下文不能直接修复 Pack 丢失。索引增强需要重建、来源映射和额外成本；图谱还需可靠关系抽取。本轮先选择更便宜、可回滚的选择策略。[研究取舍](RETRIEVAL_RESEARCH_SOURCES.md)。追问：什么失败才值得重新考虑它们？

13. **查询改写怎样保留用户约束？**
    当前 guard 的保守改写是原问题加真实继承事实，不允许自由添加删减。历史只能解释当前意图，不能代替文档证据。找回旧轮但不选择 typed fact 时，检索仍可能使用原问题。[解释](../src/citeweave/conversation_interpretation.py) · [选择](../src/citeweave/history_relevance.py)。追问：Oracle intent 和 Oracle evidence 分别定位什么？

14. **EvidencePack 的预算与生成窗口有什么区别？**
    普通 Pack 的原边界含 seed 3200 chars/1024 proxy tokens、最终6400序列化 chars/2048 proxy tokens、96 atoms；解释/生成模型另有真实 wire 和输出授权。只给更长模型窗口不会改变前面的选择上限。[预算](../src/citeweave/evidence_selection.py)。追问：五 seed 会不会抢走重要扩展？会，必须测普通问题。

15. **引用有效为何仍可能答错？**
    I02 引用了“删除所有目标文件”的真实句子，却漏掉筛选限定，把范围说大了。不可变版本、精确 quote/offset/物理位置证明引用身份，不能证明复合断言的语义支持。[身份验证](../src/citeweave/conversation_evidence.py)。追问：引用支持了前半句、没支持例外时如何打分？必要方面单独记缺失。

16. **如何评价多证据答案？**
    冻结各个必要方面与原文组，分别检查初召、重排、Pack、Writer和最终答案。对两个必要条件只检出一个，不应按“命中了文档”算成功。P02/R03含不同位置的条件；Strict要求全部。[数据](../benchmarks/system_quality_cases.json)。追问：多个相关轮能当独立样本吗？不能，父案为单位。

17. **Recall、MRR、nDCG、Strict 分别说明什么？**
    Recall 看必要组覆盖，MRR看首次相关名次，nDCG看排序；Strict再要求发布、全部必要方面和无材料性错误。本批次报告的是明确限定的证据组/去重单元口径，不冒充全语料通用 relevance 标注。[评分](../benchmarks/system_quality_metrics.py)。追问：缺失答案怎么计？完整执行分母中失败。

18. **如何建立强而公平的 A/B/C/D？**
    同模型、来源字节/版本、输出上限和可比预算。A旧Memory旧Retrieval，B只改Memory，C只改Retrieval，D组合。固定历史诊断标为 authored replay；自然会话从空会话各自写状态。[驱动](../benchmarks/system_quality.py)。追问：同题串行的原因？避免跨臂相同 wire 的未完成防重冲突。

19. **评分怎样控制主观偏差？**
    先冻结必要方面，再给真实答案随机掩码，保留答案 hash和评分映射。这里评分者仍是实施助手，认识案例，不能声称独立双盲或正式Human/Judge验证。完整分母和双方发布子集都要报告。[掩码与汇总](../benchmarks/system_quality_metrics.py)。追问：只比较两侧都成功的样本会遗漏什么？发布退步。

20. **如何区分外部 UNKNOWN 与产品未发布？**
    Provider 完成后仍可被来源、引用或 Acceptance 拦截。另一类是不知道外部是否已经发送/完成。前者不能算正确答案，后者也不能自动重发。本轮账本与业务 Run 分开核对。[账本](../src/citeweave/conversation_provider.py)。追问：如何证明一次重启没有重发旧请求？冻结 journal 与实际接受状态哈希。

21. **索引如何支持增量版本和 worker 故障？**
    Document 是逻辑身份、DocumentVersion 是不可变内容；PG 是业务权威，Qdrant可重建，Redis可恢复。外部写入按 attempt隔离，READY事务提交前不曝光，旧worker由fence挡下。[入库](../src/citeweave/ingestion_state.py)。追问：部分点写入成功、PG提交失败时用户看见什么？

22. **怎样测成本和延迟而不夸大？**
    保留真实每阶段 usage、调用数和客户端耗时；同时报告全体与两侧完整双阶段子集。BGE proxy不是账单 Token，wire-byte+2048 是保守预留，峰值未命中估计也不是发票。单次小样本中位数不是生产P99/SLO。[计量](../src/citeweave/provider_accounting.py)。追问：能把并发负载差异归因到算法吗？不能。

23. **检索候选如何安全回滚？**
    两个新开关默认关闭，旧查询、ranking、schema和前端布局保留；候选有独立分支、阶段提交和源代码身份。发布仍经Acceptance。实际快照恢复保持接受行的hash，不预置未来记忆。[检查点](../benchmarks/system_quality_checkpoint.py)。追问：恢复数据库副本与构造历史回放有什么不同？前者恢复真实已提交数据，后者是诊断控制。

24. **最后是否采用？用什么证据回答面试官？**
    给出完整分母、胜平退、普通保护、可靠性和成本。独立同源补全真实自主Strict0/3→2/3，但发布3/3→2/3，故只显式启用。最终组合五父案仍3/5→3/5；配对发布5/10→9/10不能替代内容胜出证明，长链仍失败。实际机制保留，组合不晋级。[最新决定](PRODUCT_FINAL_RESULT_20261212.md)。追问：为什么不是继续加Recall？L01/16合法状态已在输入，native Interpreter没用。

25. **多证据场景，MRR/nDCG为什么可能全零却仍召回了材料？**
    本项目旧诊断把一个多marker必要组的完整命中绑定到单child，而Recall@K合并前缀；条件跨child时前者为零、后者有值。保留原口径与零值，解释它不衡量联合组首次完整出现的位置；不要改指标定义制造提升。采用仍看冻结必要方面、材料性错误及真实发布。[统一读数](../benchmarks/product_readout.py) · [原指标](../benchmarks/system_quality_metrics.py)。

26. **怎样区分补全有效、Writer利用有效与模型偶然发布？**
    固定实际query/全排名/seed，核对旧Pack成员不丢，再读实际Writer输入和答案。本批PC01/2为8片段429→24片段1143 tokens、三组证据完整、候选答案正确；基线Writer却length无正文，只证明发布收益，未排除生成随机性。此前ASY03/ASY04的真实已发布回答对照才支持内容收益。普通F02/R05/F05 Pack与正确方面均相同，支持小范围保护。[独立原结果](EVIDENCE_SOURCE_CORRIDOR_RESULT.md) · [最终读数](PRODUCT_FINAL_RESULT_20261212.md)。

## Three project stories grounded in this batch

**故事一：正确证据已经召回，用户仍答错。** 从 restic 删除范围失败开始，逐段核对原文和实际 wire。固定查询里 BM25第1、BGE第5 的条件在 seed cap 被丢弃；复用五 seed、保持旧预算，局部 Pack 补全且 tokens降低。完整四臂却仍答错：实际 Interpreter没有补入旧参数，句子到了BGE32。这段经历应讲清两个不同路径和被否定的第一方案，不能只报局部提升。[选择器](../src/citeweave/evidence_selection.py) · [最终实测](SYSTEM_QUALITY_REPORT.md)。

**故事二：用原文关系修补预算，而非重做检索栈。** 最高排位 child 恰好在句中截断，其真正后继包含缺失限定。第二轮只调整四个 seed 的准入优先级，复用已有几何与成员校验，保留原文本、排名和全部容量界限，发布时再次验证。实际 I02 D 从错误 Yes 变为带 include/exclude 限定的 No，必要方面0/2→2/2，Pack2038 proxy tokens；E15/E16回到restic物理第3页。预冻结 R01 A/D均3/3必要方面、均Strict通过。代价是可能挤掉一个原seed，且当前只识别狭窄英文续行。当时停止调优、保持默认。[源码](../src/citeweave/ranked_boundary.py) · [当时冻结](../benchmarks/system_quality_iteration2.json)。

2026-12-12 追加独立验证：固定旧 Memory，I02 A/E 再次得到实际错误Yes→限定No；此前未调优的 TaskGroup 特殊异常题从缺少特殊规则变为正确取消并等待其他任务、重新抛原异常。查询和重排完全相同，Pack238→399 tokens，关键限定进入真实 Writer。这支持机制超出 I02，但四父案完整结果只有Strict1/4→2/4、必要3/11→6/11，发布4/4→3/4；后者的两臂 Writer 输入相同，仍须计入产品失败。[独立冻结](../benchmarks/evidence_microstudy_cases.json)。随后独立的原文区间候选保留全部旧Pack，真实修复 ASY03 方法/状态/版本题，并在冻结新题 ASY04 从正常浏览器空会话得到取消传播、吞掉取消的风险和 uncancel 例外完整答案。三个自主父案 Strict0/3→2/3、必要1/9→6/9，但发布3/3→2/3；ASY01 缺失不能丢掉。另一新题 ASY05 共享一个已完成、输入字节完全相同的实际 Interpreter，双方新 Writer，仅作单独固定意图控制，必要1/3→2/3，仍非Strict。讲清原有扩展预算为何不足、连续原文和来源再证明为何有效，以及未选父块和区间尾句为何仍失败。不能声称净可靠性提升、全域泛化或默认可晋级。[实现](../src/citeweave/source_corridors.py) · [实际对照与成本](EVIDENCE_SOURCE_CORRIDOR_RESULT.md)。

**故事三：引用真实，适用范围仍可错误。** R02询问restore的if-newer，基线正确比较文件mtime，却追加“Windows只识别force”的例外。回看原文上下文发现那是backup的变化检测规则，不能迁移到restore。两边必要方面均2/2；两个实际Pack也都含Windows段落，候选少了这个错误追加，Strict从失败变通过。但完整11父案A/D为6/11→4/11、发布10/11→7/11；双方发布子集的Pack必要组同为6/8，不能把一次Writer行为变化归成召回增益。新增评测显式保留材料性错误、完整分母和条件子集；重新从许可PDF解析后543/543引用的哈希/偏移/版本/字符框吻合，也仍不把它叫语义支持通过率。没有据此声称已经修复通用Writer范围判断，保持旧默认。[物理核查](../benchmarks/system_quality_audit.py) · [评分](../benchmarks/system_quality_metrics.py) · [完整包构建器](../benchmarks/system_quality_review.py)。

### 三个故事的最新取舍

故事一的五seed负结果仍保留。故事二后续转为独立同源连续补全：不改变query、
排名或四seed，保留全部旧Pack，使用immutable父段/成员关系，在已有最终预算内
补相邻限定；Acceptance重新证明。三个自主父案Strict0/3→2/3，必要1/9→6/9，
包括ASY04首次新题；发布3/3→2/3暴露Writer终态问题，故不是全产品稳定性通过。
最终PC01/2的三证据组被正确使用，但基线无正文，单列发布收益；F02/R05/F05
两臂均正确，7/7方面、Pack完全相同，支持普通保护而非三个新胜出。
[同源机制](../src/citeweave/source_corridors.py) ·
[实际整合读数](PRODUCT_FINAL_RESULT_20261212.md)。

故事三仍是适用范围的警示。最终285/285物理引用校验通过，F05的Markdown表格
局部语义引用仍只有部分支持，R08两边都未完整澄清所需实际数据。不能用引用数或
物理校验掩盖答案不足。应讲自己如何保留未发布/未执行的完整分母、为何组合五父案
Strict不增、为何不晋级，以及最早失败已转到Memory意图选择而不是继续重做RRF。
这些是公开源码和实际回执可核查的取舍；没有独立盲审、生产上线或广泛泛化的结论。

## 2026-12-13 R1 收尾：按 F1 / F2 / F4 学习实际链路

本节更新上述知识，不另建题库。[本轮结果](R1_RETRIEVAL_RESULT.md)与完整真实回执
是数字依据；M1 的 HOLD 和全部 Memory 配置保持不变。新机制仍默认关闭。

```mermaid
flowchart LR
    Q[原问题与适用条件] --> I[Interpreter / 固定 Memory]
    I --> H[Dense 与 BM25]
    H --> R[RRF / BGE 完整排名]
    R --> S[四个原始 seed]
    S --> P[原扩展 / 同源区间 / 句尾]
    R --> C[有界闭合段落补充]
    P --> E[EvidencePack]
    C --> E
    E --> W[实际 Writer]
    W --> A[持久 Acceptance]
    A --> U[答案 / 引用 / 原文]
```

### F1：定义 → 问题 → 原理 → 边界

| 主题 | 可讲清的定义、原理和项目取舍 | 用实际失败检验边界 |
|---|---|---|
| Chunking | 将原文形成可索引单元；小单元利于精确定位，大单元提供适用条件。本项目先计真实 token，必要时沿源 codepoint 细分，再构建 child/parent；fallback partition 有24个 child 的约束，不是“每块固定512 tokens”。[源码](../src/citeweave/structure.py) | 同一句或规则可能跨行、partition 或页。ASY05 原区间最后一行不是语义句尾；保留 offset 正确仍可能少一个重要版本限定。重切会改变构建身份与恢复成本，因此本轮先修组装。 |
| Embedding | 双编码器分别编码 query/passage，文档向量可预计算。运行身份为固定 multilingual-E5-small、384维、归一化及 query/passage 前缀。[身份](../src/citeweave/embeddings.py) | 相似度不是条件蕴含；否定、版本号与函数名可能被稀释。本轮没有换模型、重新训练或把 reranker 称为 embedding。 |
| BM25 / Dense / Hybrid | BM25 根据词项稀有度、词频饱和、长度归一化匹配；实际 k1=1.5、b=.75，每个不同查询词只投一票。Dense 提供语义候选，两者互补。[实现](../src/citeweave/retrieval.py) | RC02 的禁止规则已经是 BM25第3、BGE第9，新增 embedding 不解决其 Pack 准入失败。精确词项命中同样不能保证规则适用。 |
| RRF | 对每路去重名次累加 `1/(60+rank)`，按固定ID打破平局，不直接相加不同量纲的原始分数。[实现](../src/citeweave/retrieval.py) | 融合排名不是 Writer 上下文。论文采用过60，不等于已证明它在本语料最优；本轮没有靠改 k 制造收益。 |
| Reranker / Top-K | Cross-Encoder 联合编码问题和候选，只能重排进入池的内容；当前研究组合最多60个候选，query/body/pair各有真实 token 契约。[链路](../src/citeweave/structural_retrieval.py) · [契约](../src/citeweave/structural_contract.py) | 必须分别看初召、RRF、完整BGE、Top-K、seed 和最终Pack。不能看到BGE第9仍丢失就说“重排模型没召回”。 |
| Query Rewrite | 改写是意图投影，应保留原问题的版本、对象、否定和条件。实际 wire 和 selected_query 才是诊断依据。[解释器](../src/citeweave/conversation_interpretation.py) | 本轮确认对照保留原问题；没有实证支持再加自由改写。旧 I02 的历史条件丢失与本轮 RC02 的 Pack 丢失是不同起点。 |
| EvidencePack | 在固定预算内决定模型实际看到什么；source interval、相邻段落、闭合句子与原始 seed 各有职责。最终仍受2048 BGE、6400序列化字符、96 atoms等旧边界限制。[选择器](../src/citeweave/evidence_selection.py) | 第一版补充通道有两段上限，RC02仅1621 BGE就停止；第三段选项在原总预算内继续，但仍可能先花在非必要上下文，不能把长度增长称为必要召回增长。 |
| 评价 | 必要证据组覆盖定位输入缺口，Strict 检查全部必要方面、条件、发布和材料性错误；引用语义检查还要看断言是否由实际引用支持。[读数](../benchmarks/r1_retrieval_readout.py) | 原8父案Strict7/8→7/8，必要20/21→18/21；补充3父案Strict1/3→1/3，必要7/10→3/10。未发布不能从分母消失。冻结词组组命中不是全语料 relevance Gold，通用MRR/nDCG未计算。 |

### F2：定位 → 需求 → 取舍 → 边界

面试中被问“为什么不直接用更大的模型、更长的chunk或新的检索框架”，先给出
实际需求：技术问题需要保留完整的条件、例外和版本，最终用户需要可发布的正确
回答。再讲最早失效点：本轮若干必要规则已进入完整BGE池，却没有进入实际Pack。
因此比较了重切/重建、扩大seed、扩大同父区间、替换已有证据与小段追加。

选择复用不可变成员关系和物理几何，在旧Pack之后添加最多两个、后续最多三个
闭合短段落；每段最多8 atoms，只考虑原Top-12，原seed和原证据不删除。
[新模块](../src/citeweave/ranked_paragraph_context.py)把“原始seed”与“派生谱系锚点”
分开；[发布校验](../src/citeweave/conversation_evidence_pg.py)重新证明来源，不能
只信检索阶段的一个布尔值。无迁移、无新服务、无额外模型阶段。代价是更多本地
读取、更多上下文以及可能的噪声和生成不稳定性。

停止决定是 **HOLD**：句尾补全的开发收益成立，第一版组装也在已曝光ASY01恢复
禁止规则，但两个冻结批次均没有Strict净改善。第二版在已曝光RC02减少错误肯定，
仍未完整回答；不能把它算成冻结确认胜出。没有因预算还剩两个槽位而继续调参。
不要说“采用了行业最佳方案”或“上线提升了准确率”；可以说完成了有限研发、真实
反证和可回滚候选，并据门槛拒绝晋级。

### F4：现象 → 定位 → 验因 → 修复 → 验证

**案例一：一句话只差末行，版本结论仍不完整。** ASY05 旧回答说3.13改善同时取消，
但没有明确将计数保留纳入这个版本变化。原证据在句中截止。固定一个真实已完成
Interpreter、查询、60个排名、四seed、Memory和Writer，只开句尾选项，Pack
13→14片段、618→652 BGE，两个新Writer均发布，按旧判据2/3→3/3。新增回答明确
说3.13同时改善计数保留。它是已曝光开发、固定意图控制，不是独立泛化证据。

**案例二：真实引文被用到错误条件下。** RC02 基线把“正常等待时可加任务”用到
已经有ValueError的场景，错误回答可以继续加任务。禁止句在BM25第3/BGE第9，
却不在Pack。第一版加了上下文，仍没补到该句，Writer耗尽4096 tokens而没有Final；
第二版只多准入一个短段，实际新答案不再错误肯定，但明确无法回答禁止点，仍2/3、
Strict失败。这里同时有输入覆盖和生成终态问题，不能单因length就说证据已完整。

**案例三：组件通过不等于产品通过。** 第二版浏览器新ASY05得到正确native正文，
却被发布守门拒绝。四个原seed加三个派生锚点被旧检查误计为七个原seed。
修正的是发布适配，不是第三次检索改造。对同一实际draft和Pack做只读复验：旧校验
拒绝、修正校验通过、关闭选项和回退两段上限仍拒绝；原Run仍UNKNOWN、Acceptance
仍零，不追补成功分。随后在正常浏览器发送新hyperfine普通题，实际发布，点击E14
核对原PDF第3页、125%缩放、连续原文及同一Run的Context Inspector。

复述这些经历时，把原始失效、开发控制、冻结确认、只读重证和新浏览器发布分开。
RR02两臂Writer wire完全相同，基线给部分正确正文、候选length无正文，直接说明
非确定性仍存在；不能把这次未发布的差异直接归因于检索算法。后续R2可以研究
生成利用和终态，但本轮没有启动它，也没有改写Writer。
