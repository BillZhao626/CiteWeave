# E2E latency, cost and resources

串行本机描述性结果，非并发容量认证或生产SLO。旧919ms为检索，不是完整答案。产品Runtime计时排除后续评测追踪导出；逻辑外层包含binding核验、收据写入及API读回。

```json
{
  "timings": {
    "product_runtime": {
      "n": 32,
      "p50": 7515.443899996171,
      "p95": 10658.88945499828,
      "min": 3624.583299999358,
      "max": 10769.724600002519
    },
    "single_pool20_product_runtime": {
      "n": 18,
      "p50": 7980.045300006168,
      "p95": 10766.0769099959,
      "min": 6093.607999995584,
      "max": 10769.724600002519
    },
    "logical_outer": {
      "n": 38,
      "p50": 82982.42939999909,
      "p95": 212809.56909499652,
      "min": 9337.954299990088,
      "max": 257006.76050000766
    },
    "provider": {
      "n": 67,
      "p50": 1780.9071999945445,
      "p95": 3691.9198099989444,
      "min": 1096.0002999927383,
      "max": 4970.792499996605
    },
    "retrieval": {
      "n": 31,
      "p50": 1317.8448999969987,
      "p95": 2294.8551000008592,
      "min": 753.9545000036014,
      "max": 2725.2189999999246
    }
  },
  "provider_purposes_ms": {
    "generation": {
      "n": 31,
      "p50": 1889.030799997272,
      "p95": 4085.8032000032836,
      "min": 1096.0002999927383,
      "max": 4970.792499996605
    },
    "interpretation": {
      "n": 36,
      "p50": 1739.071599993622,
      "p95": 2395.7076750011765,
      "min": 1260.5382000037935,
      "max": 3160.2095999987796
    }
  },
  "dispatched_to_completed_journal_ms": {
    "rag": {
      "n": 67,
      "p50": 1278.5629999999999,
      "p95": 3271.2000000000003,
      "min": 687.9459999999999,
      "max": 4554.162
    },
    "agent": {
      "n": 12,
      "p50": 2475.7785000000003,
      "p95": 5768.680199999999,
      "min": 1416.9160000000002,
      "max": 6699.179
    },
    "judge": {
      "n": 13,
      "p50": 8095.586000000001,
      "p95": 12402.542399999998,
      "min": 5671.254,
      "max": 12871.646999999999
    }
  },
  "journal_timing_boundary": "Includes Provider body consumption, parsing and durable phase finalization; not a pure HTTP stopwatch",
  "agent": {
    "planned": 4,
    "states": {
      "FAILED": 4
    },
    "actual_tools": 15,
    "tool_states": {
      "OK": 13,
      "DENIED": 2
    },
    "tool_names": {
      "search_evidence": 8,
      "read_evidence_span": 7
    },
    "tool_elapsed_ms": {
      "n": 15,
      "p50": 885.0521999993362,
      "p95": 1365.3387399986964,
      "min": 104.50400000263471,
      "max": 1666.0781999962637
    },
    "task_success_human": "NOT_MEASURED"
  },
  "reservations": {
    "actual_charge": "UNAVAILABLE; reservations are conservative risk, not bills",
    "grant_sha256": "7a39fdb758bbaae7ba2a34227c7b82def3d23fc2cbdd81e8df714465422db800",
    "judge_calls": 14,
    "rag_calls": 79,
    "reserved_calls": 93,
    "reserved_input_tokens": 459959,
    "reserved_output_tokens": 219136,
    "reserved_yuan": "2.673006",
    "terminal_states": {
      "COMPLETED": 92,
      "UNKNOWN": 1
    }
  },
  "provider_observations": 67,
  "agent_provider_phases": 12,
  "usage_records": 93,
  "input_tokens": 306228,
  "output_tokens": 38055,
  "estimated_known_cny": "0.78819768",
  "estimated_reported_usage_all_states_cny": "0.85016192",
  "cost_boundary": "Completed-state estimate excludes unresolved Judge; all-reported-usage estimate includes its reported tokens without resolving UNKNOWN or releasing its reservation",
  "unresolved_or_missing_cost_records": 1,
  "actual_bill": "UNAVAILABLE",
  "ram_max_percent": 98.9,
  "cpu_max_percent": 99.8,
  "sampling_n": 575,
  "production_slo": false
}
```

当前官方价目在运行前重新核验；全部保守预留按高峰cache miss输入2/输出8 CNY每百万Token。实际账单UNAVAILABLE，estimate不等于账单。失败/UNKNOWN已占预留不退还为新额度，未使用额度不增加任务。

固定运行前价目依据：[DeepSeek官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)，运行时HTML与hash保留；模型返回别名deepseek-flash，不是不可变后端模型快照。数据库/Worker队列等待未独立测量，不能以直接执行函数冒充队列SLO。

GPU原始序列、RAM/CPU采样见 `resource-samples.jsonl`。未测冷启动/高并发，采样最大值不是全时段连续监控证明。
