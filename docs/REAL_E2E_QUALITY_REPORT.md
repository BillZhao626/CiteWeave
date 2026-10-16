# Real E2E quality pilot — 2026-10-16

正式人工确认正确题数、完整题数及关键结论支持率：NOT_MEASURED（Human0/33）。实际基线状态：`{"UNKNOWN": 8, "ACCEPTED": 20, "FAILED": 4, "BLOCKED": 1}`，计划33题；候选计划8题。开发级 AI 预审：`{"UNSURE": 10, "FAIL": 17, "PASS": 2, "PARTIAL": 4}`，不能升级为正式成绩。

所有语义结果均为暴露 Development 上的 AI_PROPOSED/PROVISIONAL；Human0、独立Test0。不得将 Accepted、精确引用或 Judge 评分当作正式质量批准。原始材料与五格式审核包仅在忽略目录保留，无发布授权。

20/33 Accepted是协议结果而非质量分数。基线精确固定证据不足回答10题；实际非接受错误计数：`{"interpretation_format_quote_occurrence": 2, "tool_scope_denied": 2, "topic_shift_inheritance": 1, "interpretation_signal_conflict": 5, "CITATION_ID_INVALID": 2, "interpretation_correction_unavailable": 1}`。Agent的两项generic tool_scope_denied经只读无Provider诊断重现为agent_context_serialization_bound；原状态不改。

主质量32题/93必要方面与来源治理1题/3方面独立保留。按执行类别状态：`{"AGENT_TOOL_TASK": {"FAILED": 4}, "MULTI_TURN_RETRIEVAL": {"ACCEPTED": 2, "BLOCKED": 1, "UNKNOWN": 1}, "SINGLE_TURN_RETRIEVAL": {"UNKNOWN": 6, "ACCEPTED": 18}, "SOURCE_VERSION_GOVERNANCE": {"UNKNOWN": 1}}`。正式Correctness、Completeness、Necessary Aspect Coverage、Evidence/Citation Semantic Support、Abstention Correctness均NOT_MEASURED；下面Judge计数仅为实际已评分输出的开发诊断，不能填补缺失任务/方面。

Judge完整分母：`{"NOT_RUN": 16, "SCORED": 10, "BLOCKED": 11, "INVALID": 4}`。基线实际分维度标签计数：

```json
{
  "aspect_completeness": {
    "FAIL": 22
  },
  "cited_span_support": {
    "PENDING": 2,
    "FAIL": 6
  },
  "claim_correctness": {
    "FAIL": 6,
    "PASS": 1,
    "PENDING": 1
  },
  "context_sufficiency": {
    "FAIL": 4,
    "PASS": 3,
    "PENDING": 1
  },
  "context_support": {
    "FAIL": 6,
    "PASS": 1,
    "PENDING": 1
  },
  "faithfulness": {
    "FAIL": 6,
    "PASS": 1,
    "PENDING": 1
  },
  "refusal_correctness": {
    "FAIL": 8
  },
  "source_attribution": {
    "FAIL": 6,
    "PASS": 1,
    "PENDING": 1
  },
  "unsupported_claims": {
    "FAIL": 6,
    "PASS": 1,
    "PENDING": 1
  },
  "conversation_success": {
    "FAIL": 1
  },
  "followup_intent": {
    "UNCERTAIN": 1
  },
  "historical_contamination": {
    "FAIL": 1
  },
  "history_correction": {
    "FAIL": 1
  }
}
```

真实链路复用现有上传/原生Parser、隔离PG READY/PUBLISHED、Qdrant、本地E5/BGE、Conversation/AgentService、DeepSeek、引用接受和FastAPI读回。每项实际请求、响应、Pack、工具与失败都保留。未接受结果没有填入理想答案。

摄取调用现有run_ingestion执行函数；本轮没有启动Redis/Celery broker-worker投递旅程。真实Provider/PG/API/React读回与已有单元、真实PG集成检查分别记录，不能据此认证未运行的队列恢复链路。

MQTT独立评分侧版本只排除10范围内45个精确绑定的页边行号。原Gold与PDF未改；严格与派生支持覆盖均保留。其物理映射成功不是语义支持或Human审批。

入口：`.runtime/evaluation/real-e2e-20261016/review-02/review.html`，同目录完整Markdown、JSON、hash manifest、portable ZIP及空白Human表。逐题原始运行见 `execution-01/<arm>/<case>/`。

工程门禁与失败、资源清理分别见HANDOFF和本轮原始收据。历史数据库恢复仍PARTIALLY_VERIFIED。

收据核验：81条SSE流均观察到DONE，原始已收字节hash与规范化文本一致；12条Agent原始JSON/决策/Observation链身份核验PASS。Provider在SSE DONE结束消费，HTTP迭代器EOF未观察到，不能称完整HTTP传输字节证明；未保留认证头或Provider错误body。
