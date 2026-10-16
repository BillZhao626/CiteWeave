# Real Retrieval Baseline Report — 2026-10-16

**PARTIAL_REAL_RETRIEVAL_BASELINE**

真实执行已完成；“PARTIAL”指严格Gold/index映射仍有10/110范围阻断，
不是语料摄取失败：8/8 READY/PUBLISHED、24/24单轮检索成功，22/24可严格评分。

**PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED；Human Gold 0，Provider/Judge 0。**

本轮原始收据：`.runtime/evaluation/retrieval-20261016/run-01/`；同回执五格式审核包：`../.runtime/evaluation/retrieval-20261016/review-02/review.html`。原始材料和全文回执保持 Git-ignored。

执行源 HEAD `6dd06def736c8aa0a8efb3ce423e62b60395cafa` 加当时未提交修复；pre-ingestion-manifest.json 冻结全部产品 Python 文件字节哈希。最终交付提交晚于实际运行，不倒填为执行提交。

## 完整分母

| 分类 | 计划 | COMPLETED | NOT_RUN | FAILED | BLOCKED | UNKNOWN | 可评分 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AGENT_TOOL_TASK | 4 | 0 | 4 | 0 | 0 | 0 | 0 |
| MULTI_TURN_RETRIEVAL | 4 | 0 | 4 | 0 | 0 | 0 | 0 |
| SINGLE_TURN_RETRIEVAL | 24 | 24 | 0 | 0 | 0 | 0 | 22 |
| SOURCE_VERSION_GOVERNANCE | 1 | 1 | 0 | 0 | 0 | 0 | 1 |

4个多轮任务保留原问题、全部前缀和scope；没有本版本合法已记录解释，也没有新付费解释授权，NOT_RUN。4个Agent完整任务同为NOT_RUN；另有4项固定原问题工具探针，不计自主成功率。治理题独立评分，未混入24题单轮指标。

## 单轮排名指标（计划24题，实际可评分22题）

真实排序单元为 structural Child。相关性为与精确 Gold span 的字面范围相交；每个Child只计一次，Recall分母为实际索引中全部相关Child。部分相交不等于完整支持，另报精确范围/AND-OR方面。Dense/BM25按每个集合的真实排名计算，各集合等权汇总成题，再按可评分案例等权平均；RRF/BGE为scope内全局排名。完整分母及每集合结果在原scores中。

| 阶段 | recall@5 | recall@10 | recall@20 | mrr@10 | mrr@20 | ndcg@10 | ndcg@20 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bge | 0.2819 | 0.3236 | 0.3327 | 0.6439 | 0.6466 | 0.3652 | 0.3689 |
| bm25 | 0.2348 | 0.3765 | 0.4723 | 0.2840 | 0.2929 | 0.2525 | 0.2837 |
| dense | 0.0455 | 0.0568 | 0.0758 | 0.0424 | 0.0463 | 0.0369 | 0.0435 |
| rrf | 0.1456 | 0.1910 | 0.3327 | 0.2618 | 0.2821 | 0.1642 | 0.2165 |
| rrf_pool | 0.1456 | 0.1910 | 0.3327 | 0.2618 | 0.2821 | 0.1642 | 0.2165 |

## 完整证据支持

以下75为22题内去重后的精确范围出现次数，跨题共有71个独立范围；63为必要方面。
它们与全33题的110独立源范围、96方面是不同分母。10个MQTT映射阻断范围保留在原矩阵。

| 阶段 | 完整范围 | 完整必要方面 | 完整支持组 |
| --- | --- | --- | --- |
| bge | 21/75 | 15/63 | 15/63 |
| bm25 | 45/75 | 36/63 | 36/63 |
| dense | 12/75 | 9/63 | 9/63 |
| pack | 24/75 | 18/63 | 18/63 |
| rrf | 45/75 | 36/63 | 36/63 |
| rrf_pool | 21/75 | 15/63 | 15/63 |

最终Pack全部必要方面完整：1/22可评分题；更严格的全部精确范围完整：1/22。计划分母仍24，映射不可用项不冒充通过或算作0分。没有生成答案，这些均为候选Gold下的证据充分性，不能解释为答案正确率。

## 逐题执行矩阵

| Case | 类型 | 状态 | 可评分 | Pack范围 | Pack方面 |
| --- | --- | --- | --- | --- | --- |
| cw-primary-tcp-version-source-identity | SOURCE_VERSION_GOVERNANCE | COMPLETED | SCORED_PROVISIONAL | 1/3 | 0/3 |
| cw-primary-h3-goaway-retry | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/3 | 1/3 |
| cw-primary-h3-early-response | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/2 | 1/2 |
| cw-primary-h3-content-length-exception | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 2/3 | 1/2 |
| cw-primary-h3-control-stream | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/4 | 0/4 |
| cw-primary-h3-connect-half-close | AGENT_TOOL_TASK | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-h3-push-credit-safety | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 2/4 | 1/2 |
| cw-primary-h3-0rtt-settings | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/4 | 1/3 |
| cw-primary-h3-settings-unknown-reserved | MULTI_TURN_RETRIEVAL | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-quic-amplification-pto | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/4 | 0/3 |
| cw-primary-quic-reset-directions | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 2/3 | 2/3 |
| cw-primary-quic-final-size | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 2/3 | 1/3 |
| cw-primary-quic-stream-limit | MULTI_TURN_RETRIEVAL | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-quic-migration-confirmation | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/4 | 0/3 |
| cw-primary-quic-path-validation | AGENT_TOOL_TASK | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-quic-stream-order | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/3 | 0/3 |
| cw-primary-quic-latency-guarantee | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/3 | 1/3 |
| cw-primary-quic-rtt-sample | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/4 | 0/3 |
| cw-primary-quic-pto-calculation | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/6 | 0/3 |
| cw-primary-quic-persistent-congestion | AGENT_TOOL_TASK | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-quic-probe-window | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/2 | 0/3 |
| cw-primary-quic-0rtt-replay-business | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/4 | 0/3 |
| cw-primary-quic-key-discard-recovery | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/2 | 1/2 |
| cw-primary-quic-post-handshake-auth | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 2/2 | 3/3 |
| cw-primary-tcp-zero-window | MULTI_TURN_RETRIEVAL | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-tcp-simultaneous-open | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 0/3 | 0/3 |
| cw-primary-tcp-effective-mss | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 3/5 | 2/3 |
| cw-primary-cache-auth-stale | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 3/4 | 2/3 |
| cw-primary-cache-must-understand | MULTI_TURN_RETRIEVAL | NOT_RUN | NOT_SCORED | —/— | —/— |
| cw-primary-cache-qualified-no-cache | SINGLE_TURN_RETRIEVAL | COMPLETED | SCORED_PROVISIONAL | 1/3 | 1/3 |
| cw-primary-mqtt-receive-quota | SINGLE_TURN_RETRIEVAL | COMPLETED | NOT_SCORED | —/— | —/— |
| cw-primary-mqtt-expiry-separation | SINGLE_TURN_RETRIEVAL | COMPLETED | NOT_SCORED | —/— | —/— |
| cw-primary-mqtt-qos2-transaction-boundary | AGENT_TOOL_TASK | NOT_RUN | NOT_SCORED | —/— | —/— |

## 性能

模型预加载在CUDA、串行查询，基线与两个固定重复轮各24题；第一个正式Smoke也不是冷模型加载。未测冷启动/高并发吞吐/生产SLO。早期Smoke和工具探针与摄取并发，单独保留，不进入串行性能结论。产品内部时间包括实际检索与Pack；评测总时间另含scope捕获和全量EvidenceResolver验证、Trace投影，不能当作API服务耗时。

| 集合 | n | 产品p50 ms | 产品p95 ms | 评测总p50 ms | 评测总p95 ms |
| --- | --- | --- | --- | --- | --- |
| baseline-single | 24 | 918.9586 | 1280.2616 | 5975.1436 | 13762.1152 |
| early-smoke-01 | 2 | 1321.6774 | 1606.8350 | 8187.8043 | 8265.9545 |
| pool60 | 23 | 1490.7586 | 1924.6144 | 6076.7907 | 10939.7028 |
| repeat-1 | 24 | 926.3504 | 1304.2442 | 6609.5796 | 11959.0783 |
| repeat-2 | 24 | 911.6105 | 1315.5594 | 5706.9000 | 11499.5153 |
| smoke | 3 | 1209.2981 | 1994.1422 | 9352.2691 | 11985.0350 |

阶段计时完整分布见审核包summary.stage_timings；嵌套阶段不能相加。E5、BGE请求/pair文本、分数、队列/推理耗时、BM25实际分词、Qdrant分支列表均在原回执。现有观测适配器未改产品算法；总时间减产品时间是评测外围工作，不是纯观测开销因果估计。

硬件：Intel i5-13500H 12核16线程；内存16890322944字节；RTX4060 Laptop 8GB，CUDA模型串行。CPU/GPU/RAM时序、驱动与依赖版本在本轮resource-samples/model-health/model-dependencies/cpu文件。资源统计及最终清理见HANDOFF。

## 关联交付

[原生Parser](NATIVE_PARSER_RECOVERY_REPORT.md) · [语料索引](REAL_CORPUS_INDEX_MANIFEST.md) · [严格映射](GOLD_TO_PRODUCT_MAPPING_REPORT.md) · [流失归因](EVIDENCE_LOSS_ATTRIBUTION.md) · [单因素实验](CONTROLLED_RETRIEVAL_ABLATION_REPORT.md) · [下一轮E2E](NEXT_E2E_QUALITY_EVALUATION_READINESS.md) · [复现](REAL_RETRIEVAL_BASELINE_OPERATIONS.md)

## 阶段耗时与资源实测

以下为每个成功单轮查询的阶段耗时（毫秒），基线n=24，pool60成功n=23；阶段嵌套，不可相加。

|阶段|基线p50/p95|pool60 p50/p95|
|---|---:|---:|
|query_embedding|52.19/65.60|50.00/69.23|
|structural_branches|81.74/110.88|67.31/102.43|
|rrf|0.08/0.21|0.08/0.19|
|structural_bge|203.22/239.65|638.06/774.06|
|structural_evidence_pack|457.91/705.36|470.48/617.05|

Qdrant分支按集合单次调用计时：基线Dense n=36，p50/p95=65.17/91.97ms；BM25 n=36，61.25/89.79ms。两路并发，不能把分支耗时相加当总时间。基线每题BGE20对；pool60成功题47–60对，按20对批处理。

评测外围时间（总时间减产品检索时间）p50/p95=5132.79/12576.81ms，包含全量EvidenceResolver/几何身份验证、scope捕获与投影；不是纯观测开销，也不是API延迟。未运行HTTP/API服务，使用现有产品函数路径；纯Trace开销的独立开关对照未测。

379个有限资源样本：系统RAM最高97.9%，CPU最高66.3%；GPU整卡占用最高4563MiB（含桌面）。模型自身CUDA峰值allocated1342.07MiB/reserved1376MiB。基线15个时序样本RAM中位89.5%/最高92.8%；pool60 16个样本中位92.55%/最高95.0%。两个10秒采样器末段有重叠，按收据时间窗口归属，不能把顺序运行期间的RAM增长完全归因于pool因素。

固定重复两轮均24/24成功，48/48完整候选排名、BGE分数、最终Pack同基线逐字一致；这只证明本次固定输入/版本/模型的观察。基线0/24失败，pool60 1/24失败，无替换重试；模型网关最终排队统计rejected0/timed_out0。包括早期2、正式Smoke3、基线25、候选24、重复48，共102次真实检索尝试：101成功/1失败；另4次固定工具检索、8次元数据/精确跨度读取，不混为完整Agent成功。

## 工程验证和交付边界

最终9项门禁全部PASS：1482个后端离线测试通过、494项排除（含2个会读取受保护历史内容的用例），74个前端测试通过；后端lint/format/mypy、OpenAPI一致性、前端lint/typecheck/build均通过。19个初始重点及8个最新重点测试通过。保留2项依赖弃用警告；合成夹具只验证工程不变量。真实8份摄取、PG/Qdrant读回与102次检索另有原始回执，不能混为测试质量分数。

6文件/4哈希成员的五格式审核包已验证HTML/Markdown/JSON完整身份、解压字节哈希、33题原问题和实际Pack、5个相对链接；原包与解压包浏览器均PASS。所有原始和审核材料保持Git-ignored；仅代码和明确的结果文档本地提交，未推送或发布。历史数据库恢复状态仍为PARTIALLY_VERIFIED。
