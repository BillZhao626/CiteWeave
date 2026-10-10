# V03 E2 — 真实系统质量与失败归因交付

2026-10-10。结论：**E2_PARTIALLY_COMPLETE / PROVISIONAL_DIAGNOSTICS_ONLY**。
**HUMAN_GOLD_PENDING / JUDGE_CALIBRATION_PENDING / INDEPENDENT_CONFIRMATION_PENDING**。
评测工程及独立可执行的分析已完成；完整真实 RAG 链路在一个回合得到验证。
本轮没有取得覆盖 Development 批次的可信语义基线，不能声明
`DEVELOPMENT_SEMANTIC_BASELINE_MEASURED` 或正式质量认证。
正式 package/API/release 仍为0.2.0，未开发 Agent Runtime。

## 可以确认的能力与当前缺口

冻结了60个 Development 任务族、68回合，实际执行在第二回合触发既定停止条件：
1回合 ACCEPTED、1回合 UNKNOWN、66回合 NOT_RUN。全部3次 Provider 请求均返回完整
响应与用量，UNKNOWN 来自后续解释来源校验失败，不是 HTTP 响应丢失。
预注册扩展门禁的覆盖与可靠性均未通过，没有修改门禁、重试或追加派发。

| 证据级别 | 本轮实际结论 |
| --- | --- |
| 真实组件 |7份公开原始PDF经现有上传、隔离摄取、PG READY/PUBLISHED提交、Qdrant精确核对；7848个child |
| 真实完整产品执行 |1回合完成现有 Interpretation→E5/BM25/Qdrant→RRF/BGE→Pack→DeepSeek Generation→物理Citation校验→durable Acceptance/readback |
| Development语义诊断 |上述答案的事实与必要方面正确，但实际派发上下文及引用不支持其核心结论；AI PROVISIONAL评审判为证据支撑任务失败 |
| 真实多轮故障 |第2回合使用第1回合的真实Accepted历史；模型把当前问题词项错标为历史实体，来源校验拦截；无Generation、Acceptance或历史head推进 |
| 缺少执行覆盖 |拒答、部分回答、多文档、版本差异、科学材料、领域迁移及其他历史任务均未取得本轮Accepted输出；计划标签不代表已测能力 |
| 缺少语义认可 |68个新Gold均PROVISIONAL；正式任务评分68项MISSING、必要方面153项MISSING；实际Human标签0、Judge调用0 |
| 独立确认 |只有2个保守来源连通分量；没有独立Confirmation、Challenge、重复试验或泛化质量结论 |

最有价值的新增证据是两个可定位的真实问题：定义续行在RRF截断时丢失，生成仍作出
完整定义并附不足提示；多轮纠正的模型响应违反历史来源契约，触发保守UNKNOWN。
这两个实例不能用于排序总体失败频率。物理引用校验有效地保护身份与精确原文，
却没有提供语义蕴含保证；新评测观察和独立复核能够揭示这一区别。

## 冻结身份与聚焦工程审查

分支为`codex/v03-e2-system-benchmark`；只建立本地逻辑提交，未push/PR/merge/tag/release。
原有E0–E1-B成果经所有权、明文密钥、来源allowlist和验证后单独冻结为
`c612fb241d083d8a4f314b8d2876457eb6101247`。E2初始候选为
`e8c797c7e6633b590d15b3e14638bd20a5bfddf3`；本轮付费执行候选为
**`e26fe4bd07c73f48ae52e5cb4fa72bdacbd79d0f`**。后续交付文档提交不替代该实验候选。

| 身份 | 冻结值 |
| --- | --- |
| Campaign |`e2-development-20261010-v2` |
| Manifest规范化SHA256 |`158157d2c98d14c46f9ab4a67bbfbda7e2f24f323b1900f4c39fdc865ca68b45` |
| 源码证书，249个文件 |`0055615c6be0cacab9e98d827359e62eb6d04fa6af606fda62b00b8691efdbf9` |
| Dataset version2 |`7eb10daa4b06d41d594aa18d1c07082aa94082b8aae1f5b08f7f81f79a2b3fac` |
| 有效配置 |`022f48e3dc1ae379e000297abe6345cb5384c56e5365e94bba4cf3ef8ba10899` |
| 原始Rubric |`ce9d5588873dc630e8125f456ba15f9e13804319b4a88ca9b9eb4d2277b29286` |
| 有效评分契约 |`81768d97cd66ff65e990f441830f9300021a15139f1725aeab3a551b04c7e343` |

大Manifest还保留实际原始文档哈希、不可变DocumentVersion/canonical/parser/Span、
已提交索引及job/fence、Task/Gold/groups/aspects、模型权重/tokenizer、Prompt、
运行限制、精确预算、来源相关关系和Pilot/全计划ID。规范化摘要与文件字节SHA区分记录。
`campaign-finalization-v2.json`在任何最终文档修改前再次验证HEAD与249文件证书。
当时源代码与实验身份一致。清理后原业务读回的不可变收据仍保留，原临时DB不再存在；
不能把重新创建的DB当作原实验恢复或再次执行既有Run。

聚焦修复限于评测：独立campaign预算hash-chain/fsync/恢复锁、预留与派发区分、
真实流式model/usage观察、当前产品历史与Generation消息绑定、PG原始费用汇总、
全计划缺失分母、严格结果状态和Gold适用性。独立付费安全检查覆盖路径替换、
新journal重置、未解决预留、请求身份、预算边界及费用缺失；保留复现与修复收据。
没有改变生产排序、Prompt、接受规则、账本、业务schema、API或生成前端类型。
架构取舍和零迁移影响见[ADR0036](adr/0036-development-system-benchmark.md)。

初始v1在任何Run准入前因`e2_closed_loop_lineage_conflict`退出：评测把前一用户消息和
回答计为2个历史单位，而产品要求1个Accepted Turn。独立PG证明0Runs/0Provider
phases，且没有execution目录或campaign journal。只修复8个follow-up的计数2→1，
Dataset升级version2、适用性身份随Task字节更新；问题、Gold语义、范围、门禁、
68回合计划均未改变。整套68回合及16回合Pilot通过实际模式校验，旧错误及反序仍被拒绝。
v1冻结文件、失败日志与零付费证明没有覆盖。此修复发生于首次模型结果之前。

## Benchmark与Gold：建设规模和可解释范围

详见[任务与Gold契约](V03_E2_BENCHMARK.md)和[预注册](V03_E2_PREREGISTRATION.md)。
60个任务族包括52个单轮和8个两轮闭环族；Pilot预选12族/16回合，复用在68回合
总分母中。没有使用伪造回答补历史，也没有用固定前缀冒充真实闭环。
本轮只尝试了一个两轮族，完成两轮接受的族数为0；其余7族未运行。

| 公开来源与版本 | 页数 | READY child | 主要著题族数 |
| --- | ---: | ---: | ---: |
| RFC2119，1997-03 |3|77|6|
| RFC3339，2002-07 |17|627|10|
| NIST SP800-145，2011-09 |7|27|10|
| USGS Circular1301，2006 |16|124|8|
| RFC9111，2022-06 |35|206|16|
| RFC2616，1999-06，历史参照 |177|6735|4|
| USGS FactSheet2007-3034，2007-04 |4|52|6|

族数按主要著题来源分配，非互斥来源成员数。共3个领域、3个publisher group；
跨文档IETF/NIST问题把两组连通，实际来源图只有**2个保守连通分量**。
族难度为35hard/22intermediate/3basic；回合难度40hard/23intermediate/5basic。
难度是结果前的著题声明，仍须人工审查。来源/族/变体/版本/exposure均独立登记。

Gold包含153个按任务拆分的必要方面评分单元；支持组在任务内共引用81次，
对应72个不同group ID。评分单元与重复定义均不是统计独立样本。62个可回答回合含145方面，4个部分
可回答回合含8方面及4个拒绝无依据请求义务，2个不可回答回合含4个无依据请求，
没有捏造正证据分母。AND/OR、例外、条件、来源及版本显式记录，79个独立canonical
clause guards在实际7份绑定上全部通过。原先`source-ownership`未被问题要求的作者
所属大学方面在首次冻结前移除，未改问题；该原文guard仍保留。

| 非互斥能力标签 | 计划回合 | 本轮Accepted回合 | 正式语义结论 |
| --- | ---: | ---: | --- |
| single_fact / multi_aspect |2 /47|1 /0|MISSING |
| multi_document / multi_hop / cross_paragraph |6 /7 /9|0 /0 /0|MISSING |
| source_attribution / version |8 /7|0 /0|MISSING |
| normative_condition / negation |27 /25|1 /0|MISSING |
| multi_turn / correction / history_pollution |16 /16 /16|1 /1 /1|MISSING；未完成两轮族 |
| unanswerable / partial_answerability标签 |2 /3|0 /0|MISSING |
| conflict / noise / metamorphic / counterfactual |5 /1 /1 /3|0 /0 /0 /0|MISSING |
| domain_shift |15|0|MISSING |
| boundary / temporal |8 /1|0 /0|MISSING |

这是原始标签统计，不是互斥任务分类。answerability字段有4个PARTIAL，
`partial_answerability`标签仅3个；标签不能替代该字段的真实分母。
噪声/metamorphic视图只有著题且本轮NOT_RUN，也没有配对执行的干净视图；
反事实是公开问题的错误前提，未进行因果干预。
“60族”满足本轮建设区间的下沿，不证明统计充分、业务分布代表性或60个独立样本。
未开展配对候选比较、置信区间估计或跨域总体准确率推断。

新增官方RFC9111/USGS事实表的权利和归属见[DATA_NOTICES](DATA_NOTICES.md)。
原始PDF、抽取、页面截图、完整请求与收据全部忽略；公开代码不再分发这些素材。
USGS Circular1139在冻结前被生产parser以`unsupported_glyph_to_codepoint_mapping`
拒绝，保留排除登记，未贡献READY或任务。RFC7234下载404未采用。
RFC8174在公开发现后被文件名清单识别为holdout来源，随即撤回；没有打开封存内容。
已暴露资料不能重新命名为Sealed。科学PDF有多栏/图文交错的canonical行，选取的
事实来自明确正文；原始页面检查不证明全篇版面保真，图片不是Gold证据。

## 真实执行、停止条件与缺失分母

| 计划范围 | planned | attempted | ACCEPTED | FAILED | UNKNOWN | NOT_RUN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 预选Pilot，12族 |16|2|1|0|1|14|
| 完整Development，60族 |68|2|1|0|1|66|

14个Pilot未运行回合有显式停止收据；剩余52回合没有execution文件，最终报告按
冻结全计划登记为NOT_RUN。缺失检索Trace、未生成答案和未评分各自保留MISSING。
不能把1/2接受率当作答案准确率，也不能把66个NOT_RUN计为事实错误。
唯一接受类型为`documentary_answer`；没有实际接受的拒答或部分回答结果。

扩展前规则要求至少8个documentary durable acceptances及8次真实Generation、
可靠性/身份/范围/物理引用/完整Trace及费用/评分条件/预算均通过。实际为1个
documentary Acceptance、1次Generation、1个UNKNOWN，故documentary_coverage和
reliability失败；其余identity/budget/trace/model_identity/scoring_criteria/
citation_physical通过。拒绝收据已冻结，没有扩展admission文件。
这是结果前确定的执行规则，没有因为HTTP费用已知而事后放宽UNKNOWN规则。

模型请求仍经现有PG phase授权及实际Provider transport；追加文件预算仅提供
campaign合并上限。所有预留永久计入风险，不释放后重用、不换目录清零。
实验每阶段最多1次transport attempt，没有best-of或自动重试。
本轮判断为部分完成，保留未达成的广泛基线目标；所有可独立完成的非付费分析、
Gold/盲Judge准备、验证、资源恢复与文档均继续完成。

## 案例一：事实正确、证据不足的Accepted答案

任务`e2-normative-must`询问RFC2119三个规范词的效力。真实Run
`cbc2cf5c-9c23-4477-9273-10701ede904c`、Acceptance
`1b951567-ad90-4bdf-b489-6c9ac85c54bb`；result SHA
`a03113a83b04f64a76d752679c474648c1d7335d980b1bedfa0280cb79c8ee91`。
答案给出绝对要求的定义，同时说明所供证据的句子不完整。这里只复述行为，
完整真实文本与6个原子主张位于忽略的评审包。

评审先冻结主张边界，再添加AI PROVISIONAL标签，绑定Task/Gold/输出/Trace/
真实request及generation messages摘要。3个规则事实对完整原文均正确、归属正确；
另外3个上下文观察/不足判断也正确。1个必要方面内容完整。然而3个规则事实的实际
上下文支持与cited-span支持均FAIL。不能把后3个提示性主张混入平均值来稀释核心
定义未被支持的问题。依据该候选rubric，证据支撑的joint task success为FAIL；
这是一份AI诊断，正式Human语义分数仍MISSING。

| 阶段 | 实际候选数 | 完整必要支持组 |
| --- | ---: | --- |
| Dense |40|1/1 |
| BM25 |30|0/1 |
| Dense∪BM25 / 完整RRF |52 /52|1/1 |
| RRF候选池 |20|0/1 |
| BGE |20|0/1 |
| EvidencePack / 实际Generation context |4 /4|0/1 |

定义跨相邻两行。续行`page-0-line-22-part-0`在Dense排名29、完整RRF排名41，
未进入RRF top20，因而BGE/Pack/实际派发上下文都没有它。前行
`page-0-line-21-part-0`被作为E4引用，其身份、偏移和原文精确有效，文本止于
“mean that the”。首次可观察的完整组损失是**RRF_CUTOFF**，该例没有新增
BGE→Pack组损失。character retention属于冻结候选范围几何诊断，不是语义评分。

非互斥归因是：跨行证据单位、RRF截断的可观察证据损失，以及Generation在证据
不足时仍给出完整规则。物理校验只检查可授权不可变原文，故接受该引用与语义失败
并不矛盾。模型为何给出未在消息中的完整定义、来自何种内部知识，无法从一次
响应唯一确定。没有做扩大top-k、相邻行合并或改Prompt的反事实试验，不能声称
任何一种修复已证明有效。

## 案例二：真实历史纠正的来源校验失败

`e2-normative-must-followup`纠正为SHOULD/RECOMMENDED，要求解释例外与权衡。
Run为`1bc17db4-71f5-4bd8-a14c-f2b7e786411e`，前head确为上述实际Acceptance。
独立PG只读读回并使用现有产品函数重建历史和candidate_messages，与真实派发
消息完全一致。历史实体只有MUST/REQUIRED/SHALL，历史约束包含RFC2119。

实际模型草稿把当前问题的SHOULD、RECOMMENDED标成该历史source的实体；两者
都不在历史signals中。schema/source closure及wire转换通过，随后
`conversation_interpretation.py:267`以`interpretation_incomplete_provenance`
拒绝第一项；第二项也有独立成员不匹配。request SHA
`b4f50d65e2f475fddb98a664601b785ad90faa63cbd4d6525c039d55996c34c7`、response SHA
`c8c03db49b9dde6ba1a15090201eb63c73010cfab09a2d72a550e3a49ce7e324`。
真实草稿还声明unresolved ambiguity；它没有被展示或计为最终答案。

离线重放原草稿复现同一validator错误。只把两项origin改成current，机械校验
结果仍为CLARIFY，因为ambiguity未变；另一个最小假设性有效draft可以表达
继承RFC2119并继续问题。后两项仅用于解释格式和失败机制，不是模型输出、产品
修复、重跑或任务成功。没有当前请求的历史遗漏、错误head/来源对、scope漂移或
评测序列化差异证据；不能据此排除所有任务上的其他adapter缺陷。

Provider phase已经COMPLETED/known，用量、模型名和费用估算完整。产品因存在
已完成付费副作用而没有Acceptance，按现有`blocks_retry`策略把Run记为UNKNOWN，
操作原因是**KNOWN_RESULT_NOT_ACCEPTED**。无后续检索、Generation、Acceptance
或head改变，检索/重排/Pack不可能是该回合缺答案的上游原因。
模型来源选择错误是直接机制；Prompt契约稳健性、模型遵从、纠正/歧义解释及终态
分类是不同候选因素，唯一行为根因与一般错误率仍UNKNOWN。现有来源验证在这个
实例保护了历史完整性，保守终态同时阻断了campaign继续。

## Human与Judge：可审核交付和实际空缺

正式Human task labels=0/68、aspect labels=0/153；没有复用不适用的历史审批。
AI provisional实际审阅1任务/1方面，另67任务/152方面没有AI答案评审；
未接受输出不能虚构原子主张总数。第2回合两方面均MISSING，草稿只作故障检查。
其余NIST/USGS及RFC版本问题无本轮Accepted输出，所有答案语义标签保持MISSING。

集中入口是忽略目录的`delivery-v2/owner-review.html`。它先展示真实Accepted
案例的原文/上下文/引用/主张差异，再展示UNKNOWN来源错误，最后链接全部68个
Gold适用性/空表和高优先级审核事项。缺省reviewer、decision、timestamp、minutes、
independent_blind全部为空；当前入口不自动提交、审批或生成真实人类身份。
查看了AI诊断的审核者须如实声明曝光，不能把同一次阅读称为独立盲评；独立盲审
应使用不含目标标签的对应包，并记录实际人、适用范围与分歧。
Gold审查须核对必要方面、可替代证据、全scope缺席、部分拒绝、否定、版本冲突和
科学正文/原始页面。答案评审与Gold审批是两个独立决定；分歧和仲裁保留新版本。

从唯一Accepted输出准备了1个盲JudgeInput，包含6个冻结主张、1个方面、完整范围、
实际消息和Citation引用，`expected_labels=[]`；输入不泄露AI/Human目标标签。
输入SHA为`71199b3972e7bb024976ccb07e35bb51dd318678ad7918f10a7416f5ad9b8c9c`。
真实Human标签缺失，故Judge调用0、费用0，confusion matrix、Precision/Recall/F1、
关键错误漏检、human-human agreement均**NOT_MEASURED**。单一案例即使获得标签
也不足以代表归属/部分回答/拒答/历史/冲突等校准分层。

## 可靠性、耗时与费用

请求模型为现有`deepseek-flash`；官方映射V4.1-Flash，3个实际响应模型字段均为
`deepseek-flash`。别名背后的backend revision无法钉住，未静默切换模型。
调用前官方价格/账户CNY/tokenizer核对收据已冻结；价格来源为
[DeepSeek官方价格说明](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。
风险保留使用峰时未缓存输入2元/百万、输出8元/百万，不假设缓存折扣。
事后费用按实际阶段时点/缓存用量与锁定价表估算，实际账单不可得。

| 真实阶段 | input | output | reserved output | PG estimated CNY |
| --- | ---: | ---: | ---: | ---: |
| 初始Interpretation |1910|106|1024|0.00195768|
| 初始Generation |549|75|4096|0.00084900|
| 纠正Interpretation |2145|445|1024|0.00354868|
| 合计，3次物理派发 |4604|626|6144|**0.00635536**|

观测、PG durable readback与campaign journal三者一致，全部phase COMPLETED。
总tokens5230，cache-hit768/cache-miss3836；无缺失usage字段或durable estimate。
campaign风险保留为**0.058360 CNY**，不等于账单或实际消费。Accepted Answer自己的
`estimated_yuan=null`未被用来覆盖3个已知phase估算。实际charge=UNAVAILABLE；
每个语义成功任务成本不可计算，没有可信正式success标签。

Owner同时上限截至2026-10-17 23:59北京时间：200元、RAG180派发、40M input、
4M reserved output、单次300k/16k；Pilot≤24任务/48派发/40元。此次更小的冻结
执行计划不是要求花完预算。Judge的本实验grant为0。实际3次派发、风险保留与
tokens均在上限内；停止原因是既定可靠性/覆盖门禁，非预算耗尽。

| Runtime测量区间，p50/p95均nearest rank | n | p50 | p95 |
| --- | ---: | ---: | ---: |
| 全部attempted，含UNKNOWN |2|20440.1003ms|34712.6374ms|
| Accepted |1|34712.6374ms|34712.6374ms|

该计时在准入收据写入后、`runtime.execute`前开始，含Runtime、`read_run_id`和
component observations；不含后续durable-provider读回导出及最终execution文件写入，
也不含上传/摄取、全源预检、Conversation创建和准入，不是公开API/前端端到端延迟
或SLO。3个Provider observer区间约13.127s/13.191s/13.690s，包含大Manifest身份检查、预留和transport，
不能当作纯模型/网络耗时。阶段时间保留原始Trace；未做扣除观察开销或容量实验。
唯一完成检索的回合观察为998.749ms；8次local-model调用合计931.115ms。
这些区间有包含/重叠关系，不能相加为总耗时；follow-up没有检索阶段，记为缺失而非0。
模型网关CUDA使用`intfloat/multilingual-e5-small`（384维，revision
`614241f622f53c4eeff9890bdc4f31cfecc418b3`）及`BAAI/bge-reranker-v2-m3`（revision
`953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e`），Qdrant1.16.3。
长输入tokenizer提示保留，产品截断/切分未改。

RFC2616同步摄取约1052.642s，出现一次heartbeat StaleAttempt告警；独立读回为
READY/PUBLISHED、fence1/attempt1、PG6735children/6911chunks、Qdrant6735且payload
精确验证通过。它与发布后heartbeat竞争窗口一致，但日志没有逐行时间，具体顺序
只是代码/状态支持的解释。没有因此重建、无限重试或修改生产流程。
Redis/Celery未启动，同步摄取不证明broker投递/worker丢失恢复能力。

## 工程验证与保留的失败

| 验证 | 真实结果与边界 |
| --- | --- |
| 最终候选完整离线gate |`scripts/check_release.py`：1088 backend PASS、461 integration DESELECTED、0FAIL/0SKIP；357文件lint/format；72 frontend PASS，lint/typecheck/build/OpenAPI生成类型检查通过 |
| E2开发期隔离PG测试 |2PASS，来自较早28PASS定向tool输出；Provider与模型受控替身；未保留同期源码哈希/专属日志，没有另跑最终V2 PG gate，不是付费语义质量测量 |
| 真实组件与付费链路 |本轮7真实PDF/7848children，以及上述2attempted/3真实发送/1全链路Acceptance；不能用测试PASS数替代这些有限实例 |
| 独立付费安全审阅 |38项定向检查通过；9项忽略目录review-helper检查通过；与完整gate有重叠，不累加成独立样本 |
| 语义复核 |独立观察一致：续行Dense29/RRF41失于top20；当前来源错误离线重放，真实历史重建与消息一致；人工/独立人类语义认证未完成 |

完整gate原始日志为`prepaid-v2-gates.log`（1088PASS/461deselected/72frontend）。
两个既有Python deprecation warnings及Vite>500kB chunk warning保留。
全461项integration没有全跑；开发期执行上述2项隔离PG检查，另有真实本轮链路。
事后核对Runtime与对应测试字节在e8c797c/e26fe4b/当前工作树一致，但这不能补造
开发期的同期认证身份或日志。可复现命令为`CW_RUN_INTEGRATION=1`后pytest
`tests/test_evaluation_e2_runtime_postgres.py`，此处不冒充已恢复的当时命令记录。
E1-B的5PG/1真实链路是历史证据，没有假装在本轮重跑或加入新增计数。

保留真实失败与前置排除：最初缺实现/错误fixtures的RED、首轮format gate、付费
安全预算复现、v1历史计数拒绝、源获取403/404、1139parser失败、长摄取heartbeat
告警、实际来源校验UNKNOWN。零付费v1证明脚本首次导入错误和提交helper首次
状态断言失败也保留，修复仅涉及临时helper。网关恢复第一次归属检查拒绝Windows
venv子进程/console形态，确认实际进程及pyvenv.cfg后只停止证明归属的3个PID，
原失败日志保留；无未确认进程被停止。最终文档检查另有交付审计收据。

## 资源安全与本地交付边界

只在原项目PG上创建本轮UUID数据库
`cw_conversation_test_0e930ba1ce0442d5be09651e0e16e559`，7个索引名均由实际
DocumentVersion/job/fence精确证明归属。清理先验证sole KB/workspace、所有注册job
与索引关系，再删除这7个collection、DROP该DB；计划/完成读回均留收据。
没有删除其他UUID测试库，没有按模糊前缀清理，也没有global Docker prune/reset。

| 前后核对 | 最终结果 |
| --- | --- |
| 应用19张表 |每表行数/内容MD5全部一致；无应用迁移/写入 |
| 原有44个DB |名称清单一致 |
| 原有264个Qdrant collections |名称、配置SHA、point count全部一致；未读原有point内容，故不声称点内容哈希相同 |
| 33个容器/19个卷 |原名单、镜像与停止状态恢复，所有卷保留；旧RAGFlow全部停止 |
| 本轮服务 |只启动原项目PG/Qdrant及专属隐藏网关；清理后恢复停止，running containers=0 |
| 网关进程/18081端口 |精确父/子/console归属核对，3个PID不存在、listener不存在 |

原始文档、模型、完整请求/响应、Gold/审核材料、配置、账本、快照和失败日志均留在
忽略目录。原有私有审计区未读，封存内容未打开，已批准的portfolio PNG/PDF未改。
没有付费Judge、产品调参、Agent实现或Git发布。全部代码与文档提交只在本地。

## 下一轮决策与Agent最小前置条件

先处理有真实证据的解释来源问题及终态分类，保持来源fail-closed与付费不重放：
用本次原响应/真实历史做无Provider回归，覆盖新实体current、只继承文档约束、
合法CLARIFY、非法origin与ambiguity并存、无head推进、COMPLETED费用不丢失。
如研究KNOWN_RESULT_NOT_ACCEPTED的分类，应生成新产品候选，不能把本轮UNKNOWN
事后改写为FAILED/ACCEPTED或藉此释放重试预算。

第二优先研究跨行定义的证据单位与截断：在单独Development/Regression比较中
区分邻接证据拼接、候选池/RRF/BGE选择和Pack预算的作用。第三优先研究语义支持
与不足回答：测试“事实正确但所引证据缺关键谓词”的控制，评价是否应检索补证、
限定回答或拒绝无依据结论。以上均为待验证假设，本轮没有更改策略或声称改善。
通用失败流行率、修复效益和唯一根因需要更多适用Human标签与新冻结实证。

[Agent质量契约](V03_E2_AGENT_QUALITY_CONTRACT.md)复用Task/Gold/必要方面/Trace/
成本与全计划分母，覆盖tool选择和参数权限、多步依赖、证据充分性、拒答、恢复、
成对比较。当前**Agent进入条件未满足**：一个Accepted回合和失败两轮族不足以
提供可对照语义基线。最小下一步是审核集中真实案例及一个含拒答/部分证据/历史/
权限/依赖错误的小切片，解决或明确接受已知Runtime风险，并另行冻结有限Agent/
tool权限、恢复与配对执行计划。无需等到200族或全部Challenge/性能实验完成。
本次剩余Provider预算不自动授权放宽已失败门禁，也不授权Agent。

## 十二项交付索引与复核路径

以下路径相对忽略根`.runtime/evaluation/e2/session-20261010/`；独立foundation
审核根为`.runtime/evaluation/e2/audit-foundation/`。原始文件本地可审核，不随Git公开。
外部工程师可审查冻结候选源码/规格和公开结论；重做真实实验需要依法取得原始
来源、重建隔离环境、生成新身份及适用执行授权，不能从公开源码推导缺失Human标签。

| 交付要求 | 具体产物 |
| --- | --- |
|1 Baseline Manifest |`freeze-v2/{manifest,grant,benchmark-register}.json`，`campaign-finalization-v2.json`；保留`freeze/`及`failed-campaign-v1.json` |
|2 Benchmark Register |上述register/Dataset/metadata/Gold；`sources/source-manifest.json`、`sources/source-register-all.json`、`components/bindings.json`；公开Benchmark文档 |
|3 Real Execution Receipts |`execution-v2/`、`budget-v2/campaign-journal.jsonl`；`review-rfc9111-2616-v2/independent-durable-followup.json` |
|4 Semantic Quality |本报告、`final-report-v2/system-quality.json`、`review-rfc2119-3339-v2/`；独立根`provisional-review-aggregation.json` |
|5 Retrieval/Evidence Attribution |`final-report-v2/retrieval-attribution.json`、原component observations、案例summary、`review-rfc9111-2616-v2/REPORT.md`及offline replay |
|6 Human Queue |`delivery-v2/owner-review.html`、`final-report-v2/`68个packet/applicability/空form；独立根`priority-human-review-queue.json`与`review-v2-final-68/` |
|7 Judge Calibration |`judge-inputs-v2-actual/`1个盲输入、分段/准备Prompt/queue/calibration-status；NOT_MEASURED/0calls |
|8 Statistics/Generalization |`final-report-v2/system-quality.json`全68rows/family/strata；独立根`review-v2-final-68/extended-statistics.json`；2来源连通分量、全部缺失边界 |
|9 Reliability/Latency/Cost |`execution-v2/summary-pilot.json`、`expansion-v2/`拒绝/派生门禁、`final-report-v2/cost.json`；独立根`final-accounting-audit.json` |
|10 Engineering |`prepaid-v2-gates.log`、focused/安全检查日志、候选证书；PG为早期tool输出而无专属存档日志；本地逻辑commits与最终delivery audit |
|11 Resource Safety |`resources-before.json`、`resources-after.json`、`resource-verification-v2.json`、`components/cleanup-{plan,complete}.json`、`gateway-restored.json`、`services-final.json` |
|12 Next Iteration |本报告建议与明确未达Agent进入结论，公开Agent契约、preregistration/ADR0036；无自动后续campaign |

可独立重算报告的入口为`scripts/evaluation_e2_report.py`，它只读完整冻结manifest、
grant和execution输出，在新的输出目录写入报告/审核队列，不派发请求。已存在的
收据不得覆盖。`scripts/evaluation_e2.py`是受门禁的真实执行入口，本轮不得再运行
Pilot或Development；恢复只检查事实和分析。当前剩余未达目标是广泛语义实证、
实际Human Gold/Judge校准和独立确认，不能用更多HTML或自动测试PASS消除这些缺口。
