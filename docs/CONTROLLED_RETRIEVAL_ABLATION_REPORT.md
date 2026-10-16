# Controlled Retrieval Ablation — 2026-10-16

**PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED；Human Gold 0，Provider/Judge 0。**

本轮原始收据：`.runtime/evaluation/retrieval-20261016/run-01/`；同回执五格式审核包：`../.runtime/evaluation/retrieval-20261016/review-03/review.html`。原始材料和全文回执保持 Git-ignored。

基线全部完成后，按实际RRF截断丢失预登记唯一实验：rerank_pool_size 20→60。固定24题原问题、scope、8份原PDF、parser/profile、版本/index、E5/BGE文件、RRF k=60、分支40和Pack预算。只执行这一项；候选仍default-off。配置引用是冻结基线身份，variant=pool60与preregistration明确声明该覆盖项，不能将原trace中的基线配置引用误认作候选仍为20。

结论：**KEEP_FOR_FURTHER_VALIDATION**。这是已暴露Development候选，未独立验证。

计划两组各24题；候选实际状态 `{'COMPLETED': 23, 'FAILED': 1}`，严格可评分 21。以下质量表仅使用共同可评分 21 题，排除项完整保留：`[{'case_id': 'cw-primary-h3-push-credit-safety', 'scoring_status': 'NOT_SCORED', 'status': 'FAILED'}, {'case_id': 'cw-primary-mqtt-receive-quota', 'scoring_status': 'NOT_SCORED', 'status': 'COMPLETED'}, {'case_id': 'cw-primary-mqtt-expiry-separation', 'scoring_status': 'NOT_SCORED', 'status': 'COMPLETED'}]`。

| 指标（共同题集） | 基线 | pool60 |
| --- | --- | --- |
| 全部范围完整Pack | 1 | 6 |
| 全部方面完整Pack | 1 | 6 |
| Pack完整范围 | 22 | 37 |
| Pack完整方面 | 17 | 31 |
| BGE recall@5 | 0.2715 | 0.4562 |
| BGE recall@10 | 0.3152 | 0.4642 |
| BGE recall@20 | 0.3247 | 0.5412 |
| BGE mrr@10 | 0.6270 | 0.7000 |
| BGE mrr@20 | 0.6298 | 0.7030 |
| BGE ndcg@10 | 0.3547 | 0.4810 |
| BGE ndcg@20 | 0.3586 | 0.5103 |

配对产品耗时（毫秒）：`{"baseline": {"max": 1312.2645999974338, "min": 723.5627000045497, "n": 21, "p50": 921.565600001486, "p95": 1287.9608000002918}, "candidate": {"max": 2052.7309000026435, "min": 1334.4365000011749, "n": 21, "p50": 1490.758599997207, "p95": 1791.834800002107}}`。

失败发生在进入BGE前的绑定阶段，现有2秒预算耗尽；不能认定是pool增大导致，亦不掩盖该配置运行的实际失败率。没有重试替换失败结果。失败回执保留完整异常、已发生的query-tokenize请求、进程资源及总耗时；该路径未返回阶段Trace/Pack，评测driver未保存异常前的详细SQL阶段计时，明确记为缺失，不补造。

同口径延迟见主报告：每个配置24题、相同已预加载模型、非随机顺序。不能把时间漂移全部归因于pool大小；BGE实际pair数和推理时间可用于解释。两个固定基线重复轮用于检验稳定性，未重复搜索参数。

Pack范围/方面覆盖退化0题；BGE排名指标退化4题。排序退化与覆盖退化分开报告，平均改善不代表每题每项指标改善。

| Case | Pack范围差 | 方面差 | 完整范围前→后 | 评测总耗时差ms |
| --- | --- | --- | --- | --- |
| cw-primary-h3-goaway-retry | 1 | 1 | False→False | 67.6806 |
| cw-primary-h3-early-response | 0 | 0 | False→False | 550.6452 |
| cw-primary-h3-content-length-exception | 1 | 1 | False→True | -3559.1790 |
| cw-primary-h3-control-stream | 4 | 4 | False→True | 697.9171 |
| cw-primary-h3-0rtt-settings | 0 | 0 | False→False | 383.6423 |
| cw-primary-quic-amplification-pto | 1 | 1 | False→False | 551.7940 |
| cw-primary-quic-reset-directions | 1 | 1 | False→True | -2995.6528 |
| cw-primary-quic-final-size | 1 | 2 | False→True | -55.2925 |
| cw-primary-quic-migration-confirmation | 0 | 0 | False→False | 4179.2322 |
| cw-primary-quic-stream-order | 0 | 0 | False→False | -3228.5894 |
| cw-primary-quic-latency-guarantee | 0 | 0 | False→False | 30.9836 |
| cw-primary-quic-rtt-sample | 1 | 0 | False→False | 681.8047 |
| cw-primary-quic-pto-calculation | 1 | 1 | False→False | 4063.8679 |
| cw-primary-quic-probe-window | 1 | 1 | False→False | 614.7649 |
| cw-primary-quic-0rtt-replay-business | 1 | 0 | False→False | 920.4610 |
| cw-primary-quic-key-discard-recovery | 1 | 1 | False→True | -1520.3907 |
| cw-primary-quic-post-handshake-auth | 0 | 0 | True→True | 4272.7220 |
| cw-primary-tcp-simultaneous-open | 0 | 0 | False→False | 537.3095 |
| cw-primary-tcp-effective-mss | 0 | 0 | False→False | -2737.4687 |
| cw-primary-cache-auth-stale | 0 | 0 | False→False | 4310.5020 |
| cw-primary-cache-qualified-no-cache | 1 | 1 | False→False | 413.1932 |

## 保留的排序退化

以下为同21题配对中，BGE某项排名指标变差的4题；完整差值保存在最终审核包的bge_metric_deltas/ranking_regressions。

|Case|变差的指标差值|
|---|---|
|cw-primary-quic-final-size|ndcg@10 -0.148041, ndcg@20 -0.021224, recall@10 -0.333333|
|cw-primary-quic-migration-confirmation|mrr@10 -0.166667, mrr@20 -0.104167, ndcg@10 -0.139056, ndcg@20 -0.043549, recall@10 -0.250000|
|cw-primary-quic-latency-guarantee|mrr@10 -0.500000, mrr@20 -0.500000, ndcg@10 -0.226294, ndcg@20 -0.226294|
|cw-primary-cache-qualified-no-cache|ndcg@10 -0.141267, ndcg@20 -0.032686, recall@10 -0.333333|

final-size及qualified-no-cache虽有排序指标下降，Pack仍因不同种子的邻近扩展改善；不能只用一个平均指标判断策略。候选仍需独立验证、处理运行时限风险和人工Gold边界，不启用生产默认。
