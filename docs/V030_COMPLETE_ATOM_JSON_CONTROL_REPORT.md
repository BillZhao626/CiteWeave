# v0.3.0 完整原文 JSON 绑定对照

状态：实验性选项，默认关闭；发布仍为 **NO_GO**。本轮仅执行本地
Development 检索与绑定验证，未调用 Interpreter、Generator 或 Judge。
新候选的完整 33 题生成尚未执行，原冻结两遍 33 题的 Gate A 失败保持不变。

## 问题与实现边界

上轮 v6 在 36 个真实历史检索位置完成 35 个；另一个位置在种子计数前，
完整父节点绑定超过原有 2 秒预算。不能靠批量计数修复发生在它之前的超时。

本轮采用 [ADR0076](adr/0076-direct-complete-atom-json-validation.md)：
`navigation-v7` 在 v6 上仅启用完整原文 JSON 读取优化。PostgreSQL 返回相同
五个字段，将 Block/EvidenceSpan 的完整 JSONB 转为文本，交给 Pydantic
直接解析。**完整父节点的每个片段仍执行全部 scope、source、quote、offset、
原始字符几何和不可变身份校验，然后才允许进入分组、BGE 与 EvidencePack。**

延后的是已经完整校验过的 JSON 再次转换成 Python 字典的重复工作。
没有使用未校验的元数据代替 Evidence，没有跨请求缓存，没有修改连接级
JSON 解码器。2,000 原子读取上限、2 秒绑定与选包预算、25/8/10 秒其他阶段
预算以及原有原子、字符、Token、候选数量限制全部保持不变。
不涉及业务 schema、API、索引、Prompt、原始偏移、来源范围或默认激活。

## 实际剖析与先导对照

忽略目录 `.runtime/evaluation/release-quality-20261017/` 保留完整收据：

- `geometry-binding-profile-13/`：第一次剖析在第一位置导出时，误将包含
  Event/Lock 的观察器对象直接交给 JSON 序列化，失败；原始失败与不完整文件
  保留，后续位置没有执行，不从新尝试补填。实际已执行的原脚本字节身份
  不可重新证明，因为随后修订过私有脚本；不伪造其 source hash。
- `geometry-binding-profile-14/`：相同六个真实历史召回池，每个重复两次，
  12 次完整原路径剖析成功。完整父节点包含 1,005–1,223 个原子，实际派生
  候选使用其中 131–245 个；这些数字不代表可以跳过其余原子的校验。
- `geometry-binding-json-prototype-15/`：六组基线先执行、候选后执行的
  真实 PostgreSQL 先导对照，六组全部原始行内容哈希相同。此顺序混入缓存
  和首次初始化影响；旧路径还有逐原子性能 Stage，而私有 JSON 原型没有
  等价 Stage，因此也存在观察器开销不对称。不能把耗时差全部归因于
  JSON 路径，不能把它作为干净的性能消融。

|历史位置|完整父原子|基线绑定与分组 ms|直接 JSON ms|完整原始行一致|
|---|---:|---:|---:|---|
|1|1125|2335|984|是|
|2|1218|1375|1071|是|
|5|1017|1088|868|是|
|16|1223|1257|1107|是|
|33|1005|1123|886|是|
|36|1187|1103|875|是|

以上是组件诊断，不是 E2E 延迟、自然语言质量或冷启动可靠性成绩。
随后冻结源码，执行完整 36 位置、交替先后次序的 v6/v7 对照。

## 审核与发布边界

历史实际答案审核包 `review-dev-07`、`review-dev-08-delta`、
`review-dev-09-delta` 保留；最新实际生成仍是 develop12 的四个任务。
本轮没有产生新的模型答案，不以检索包替换历史答案。
完整性对照成功也不意味着遗漏的必要方面得到修复。

正式 Human 决定仍为 0，相关正式指标为 HUMAN_PENDING。独立 Test 保持
NOT_RUN；Owner 已确认没有授权隔离入口，不再以此阻断 Development。
持久授权账本继续复用同一 grant，未新增付费调用或重置旧额度。

完整矩阵结果与资源清理验证如下。


## 完整 36 位置实际对照

`direct-json-retrieval-control-13/` 保留 36 个计划位置、72 次实际执行，
含完整原始成功包、失败时已有的真实局部轨迹以及缺失原因。奇数位置先 v6，
偶数位置先 v7；相同真实历史问题、实际 English routes、来源范围、索引、
E5/BGE、预算与限制。八个来源 READY、7,546 个实际 Child 索引点回读通过。
这次执行固定历史真实 routes，没有重新调用 Interpreter 或 Generator。

- **v6：35/36 完成；v7：35/36 完成。未观察到运行成功率提升。**
- 失败位置不同：v6 位置 1 治理任务；v7 位置 28 Cache 任务。不得把两臂
  合并成 36/36，不得用另一臂的包补填缺失位置。
- 36 对完整父节点的全部原始行内容、成员身份一致，包含两次失败已经
  完成校验的原文；34 对双方完成的位置，其本地 BGE 实际输入、选择器输入、
  完整 EvidencePack 和候选状态映射全部一致。
- 36 次/臂实际完整原子读取与校验耗时的中位数为 **710.5 → 453.0 ms**。
  这是本次交替次序的组件观测，排除了随后单独计算完整内容哈希的工作；
  不代表 E2E 延迟、答案质量或一般可靠性提升。
- v6 位置 1 的累计绑定为 1.999 秒，选择器仅剩 1 ms，首次真实计数前超时。
  v7 位置 28 的完整原子读取/校验为 2.109 秒，累计绑定 2.391 秒，进入选包前
  超时。更深的缓存、内存、GC、SQL 与解析耗时因果分解 **NOT_DETERMINED**。
- 426 个冻结运行源码文件执行前后字节一致。原进程实际退出码 0 已直接
  捕获；不依赖退出码推断各位置成功。所有两次失败仍为 FAILED。

表中 C=RETRIEVAL_COMPLETED，F=FAILED；两个状态都是实际本地检索状态，
不是产品 ACCEPTED、模型答案或正式 Human 评分。

|位置|原执行|案例/真实轮次|v6|v7|完整原文行一致|
|---:|---|---|---|---|---|
|1|final02|`cw-primary-tcp-version-source-identity`|F|C|是|
|2|final02|`cw-primary-h3-goaway-retry`|C|C|是|
|3|final02|`cw-primary-h3-early-response`|C|C|是|
|4|final02|`cw-primary-h3-content-length-exception`|C|C|是|
|5|final02|`cw-primary-h3-control-stream`|C|C|是|
|6|final02|`cw-primary-h3-push-credit-safety`|C|C|是|
|7|final02|`cw-primary-h3-0rtt-settings`|C|C|是|
|8|final02|`cw-primary-h3-settings-unknown-reserved__T2`|C|C|是|
|9|final02|`cw-primary-h3-settings-unknown-reserved`|C|C|是|
|10|final02|`cw-primary-quic-amplification-pto`|C|C|是|
|11|final02|`cw-primary-quic-reset-directions`|C|C|是|
|12|final02|`cw-primary-quic-final-size`|C|C|是|
|13|final02|`cw-primary-quic-stream-limit__T1`|C|C|是|
|14|final02|`cw-primary-quic-stream-limit__T2`|C|C|是|
|15|final02|`cw-primary-quic-stream-limit`|C|C|是|
|16|final02|`cw-primary-quic-migration-confirmation`|C|C|是|
|17|final02|`cw-primary-quic-stream-order`|C|C|是|
|18|final02|`cw-primary-quic-latency-guarantee`|C|C|是|
|19|final02|`cw-primary-quic-rtt-sample`|C|C|是|
|20|final02|`cw-primary-quic-pto-calculation`|C|C|是|
|21|final02|`cw-primary-quic-probe-window`|C|C|是|
|22|final02|`cw-primary-quic-0rtt-replay-business`|C|C|是|
|23|final02|`cw-primary-quic-post-handshake-auth`|C|C|是|
|24|final02|`cw-primary-tcp-zero-window__T2`|C|C|是|
|25|final02|`cw-primary-tcp-zero-window`|C|C|是|
|26|final02|`cw-primary-tcp-simultaneous-open`|C|C|是|
|27|final02|`cw-primary-tcp-effective-mss`|C|C|是|
|28|final02|`cw-primary-cache-auth-stale`|C|F|是|
|29|final02|`cw-primary-cache-must-understand`|C|C|是|
|30|final02|`cw-primary-cache-qualified-no-cache`|C|C|是|
|31|final02|`cw-primary-mqtt-receive-quota`|C|C|是|
|32|final02|`cw-primary-mqtt-expiry-separation`|C|C|是|
|33|develop12|`cw-primary-h3-control-stream`|C|C|是|
|34|develop12|`cw-primary-quic-rtt-sample`|C|C|是|
|35|develop12|`cw-primary-quic-key-discard-recovery`|C|C|是|
|36|develop12|`cw-primary-tcp-zero-window`|C|C|是|

## 引用兼容、工程门禁与资源

`geometry-json-citation-control-16/` 在新建且经过 OID/Owner 标记验证的独立
PostgreSQL 数据库中恢复同一实际快照，按位置 1、2、5、16、33、36 的实际
v7 包组装引用。原路径与新路径 **228 条实际引用对象完全相同**，包含完整
原文、DocumentVersion、字符偏移、页码/字符几何和原文 URL。没有创建伪造
QueryRun，也没有将函数兼容验证称作真实新答案或本轮 HTTP/UI E2E。

九项配置工程门禁全部通过：后端 1,833 项，495 项排除（含两个明确的
受保护标签读取测试）；前端 74 项；两个既有依赖弃用警告保留。另有 107 项
针对完整原文/篡改、范围、几何、缺失成员、导航、批量计数及观察器的检查。
这些 authored controls 不代表自然语言语义认证。

资源最终收据 `resource-review-final-07.json`：自有 UUID 数据库 0、Qdrant
集合 0、model-owner10 已停止、18081 无监听；41 个容器全部停止，27 个卷
原样保留，历史 39 个容器身份与状态不变，Docker Desktop 保持运行。
历史数据库恢复状态仍为 PARTIALLY_VERIFIED。

三份既有真实答案便携 ZIP 的字节哈希再次核对不变，原包/解压包的既有
程序与浏览器验证收据保留；本轮没有新增 Owner HTML，也没有替换其中
实际模型输出或重新声明正式 Human PASS。

同一持久 grant：110 logical、294 generation reservations、90 Judge reservations，
354 COMPLETED / 30 KNOWN_NOT_SENT，39 pilot，保守预留 31.611830 CNY，账单
UNAVAILABLE。账本字节与校验后的链头均不变；本轮新增付费请求 0。

## 结论与后续

保留 v7 为默认关闭的实验选项。完整引用与选择结果的等价性已在上述范围
得到验证，组件中位耗时降低，但运行成功率未提高，绑定尾部风险未闭合。
源中已有而后被选择上限排除的必要方面、已经进入模型却被遗漏或矛盾表述
的方面，以及 Agent 未观测锚点问题仍需各自修复；不得用本轮读取优化
宣称这些语义问题得到改善。

新候选完整两遍 33 题仍未执行。原冻结 28/33、32/33 与 Gate A FAIL 保留；
Human=0 / HUMAN_PENDING、Independent Test=NOT_RUN；目标继续，发布 NO_GO。
本轮没有 schema 迁移、默认激活、推送、PR、Tag 或发布。
