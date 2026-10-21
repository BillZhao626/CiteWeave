# TCP 绑定预算：本地因果基线与观测边界

2026-10-21。当前证据尚不足以修改检索算法或宣称 TCP 的真实 E2E 失败已修复。
同一问题、Scope、真实路由及原 V7 实现的四次本地控制均完成；原超时没有复现。
原冻结 Run、Gold、预算、人工决定和发布门槛未改。

## 原始失败与这次控制的区别

Pair22 候选 TCP 最终轮的 Interpreter 校验完成，BGE 完成后、Pack 阶段进入前
以 `stage_deadline_exhausted` 失败，外部安全错误码为 `deadline_elapsed`。当时
总 Run 还剩约105秒。源码对应 `bounded_stage(2 - binding_spent)` 的入口。
这是强控制流推断；原始累计绑定时间未被记录，具体子步骤耗时不可追溯补造。

预注册 `binding-causal-control23-plan.json` 固定该实际 TCP 最后轮及 cache 保护
位置，各重复两次，顺序为 TCP、cache、cache、TCP。保留真实问题、Scope、三条
路由及语料身份，原2/10/25秒与所有证据上限不变。仅增加内存计时和本地 HTTP
发送前计数器，不改产品源码、排名、分组、EvidencePack 或来源校验。

两份源索引从原权威快照恢复到自有环境，数据库仅使用 UUID/OID/marker 栅栏。
第一准备尝试误将排他新建记录函数用于更新索引状态，触发 FileExistsError；
0模型请求、0测量位置，已建索引和自有数据库清理验证通过。原失败完整保留。
一次有限恢复改为逐索引、逐阶段追加记录，完成原四个位置，没有增加测量额度。

## 实际本地结果

|位置|状态|进入 unit 前累计 A+B（ms）|material/derive C（ms）|累计（ms）|Pack 剩余（ms）|
|---|---|---:|---:|---:|---:|
|TCP 第一次|RETRIEVAL_COMPLETE|78|828|906|1094|
|cache 第一次|RETRIEVAL_COMPLETE|78|250|328|1672|
|cache 第二次|RETRIEVAL_COMPLETE|46|266|312|1688|
|TCP 第二次|RETRIEVAL_COMPLETE|140|688|828|1172|

四个位置的实际 BGE query/text 输入均与各自保留的真实 Run 完全相等。TCP 的
两份完整 Pack 相等；cache 两份 Pack 相等，且逐字段等于原真实产品 Pack。
原失败 TCP 没有 Pack，不能制造原 Pack 比较或把本地结果作为其恢复答案。

70次真实本地 HTTP 请求（其中12次 BGE）均有发送前计数和逐 attempt 记录，
本次每个 gateway 调用均只有一次 HTTP attempt。没有 Interpreter、生成、
Provider、Judge、Agent 或新产品 Run；语义质量没有新成绩。相同预算账本字节
保持，仍为 audit26 的207logical/534generation/90Judge/594COMPLETE/30KNS，
48pilot已耗尽，保留额47.134674CNY不是实际账单。

## 责任边界与下一步

源码累计预算有三段：A 为 builds 与 locator/成员验证；B 为全部原始命中的
children 读取及逐 occurrence payload 身份验证；C 为完整 parent atoms 校验、
文本闭包及逐路由 physical/conjunct 单元派生。检索、BGE 与 tokenization 不计入
该累计值，不能把 BGE 的5.38秒归为2秒绑定预算超限。

这次可准确获得本次源码 A+B 累计，以及由守卫参数反算的 C 和累计值。builds、
node_members、children 子调用另有计时；它们之间及包装返回间隙仍在累计内，
相减残差不能冒充原始精确 B。计时使用原有 monotonic 分辨率，不增加小数精度
或把量化为0的子段说成没有耗时。

本地控制没有原产品 Run 的执行和接受过程，也未附原 performance observer；
热缓存、内存状态、导入及包装开销均可能不同。因此不能据此确认某个原始子段
是根因，也不能宣称延迟改善或执行可靠性恢复。没有依据扩大预算、缩小校验、
扩展检索候选或修改排序。

最小产品观测改动已完成：复用原有三个计时点，将 A/B/C、进入 unit 前累计值、
累计2000ms预算及可为负的剩余值写入已经存在的 BGE stage 元数据。没有新增
计时采样、stage、SQL、模型调用或限额；旧直接调用缺失的 A/B 明确为
NOT_AVAILABLE。确定性正反例验证负预算仍在 Pack 入口失败、但 BGE 已保留归因
数值，正预算继续进入原 selector。九项工程门禁34通过，738个输入文件字节在
检查期间一致；没有新的真实 E2E 或语义成绩。新增观测不是答案质量修复，
不构成晋级依据，下一次有依据的真实执行才可能提供原来缺少的阶段数值。
真实答案仍以完整性、条件/角色/数值正确性、逐 Claim 的实际绑定支持和正例
保护决定；未经实际提交，Human 仍为 HUMAN_PENDING，Independent Test NOT_RUN，
发布 NO_GO。

全部本地控制、失败与恢复记录位于忽略目录
`.runtime/evaluation/release-quality-20261017/binding-causal-control23*`。
它们在 lean08 封包后生成，明确不在已交付30.73MB ZIP中。本诊断不触发全量
重新封包、解压或完整33题重跑。
