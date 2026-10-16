# Retrieval to actual answer attribution

逐题实际Pack的精确AND/OR覆盖和实际答案诊断已保存于忽略目录 `retrieval-answer-attribution.json`，包括严格Gold与页边标签派生两种口径。

解释契约失败、模型最终输出错误、Pack缺必要方面和引用语义问题分别记录。未进入检索的任务不能归因于检索召回。Pack精确范围覆盖不足只能支持缺失位置诊断，不能独自证明最终语义错误。

PTO实际基线回答算出应用数据85ms，并明确无法给出Initial/Handshake及首次PTO后果；这是真实部分回答。结合当前实际Pack与逐项Gold审核后才能判断缺失条件来自上游还是模型忽略。

实际范围归因：PTO calculation、Initial key timing、MQTT replenish在初始BM25/Dense union已覆盖，在pool20 RRF pool被截掉；pool60分别恢复进入Pack，并出现对应实际答案增加。PTO loss/live-spaces初始union仍未完整覆盖，候选也没有答出。MQTT reconnect由Pack物理扩展新增。

HTTP/3控制流first/second及RTT sample/minimum在初始union已覆盖但未进入pool20 RRF pool；随后实际答案出现错误码替代或自相矛盾/遗漏。另一方面cache-auth-stale的permission/stale两方面两组Pack均完整覆盖，模型仍固定拒答，说明上游缺证不能解释全部答案问题。上述为精确跨度与实际输出的开发级对应，不能代替逐项语义人审或统计因果。

所有语义结果均为暴露 Development 上的 AI_PROPOSED/PROVISIONAL；Human0、独立Test0。不得将 Accepted、精确引用或 Judge 评分当作正式质量批准。原始材料与五格式审核包仅在忽略目录保留，无发布授权。

| Arm / case | Execution | Exact Pack aspects | Missing aspect IDs | AI provisional |
|---|---|---:|---|---|
| pool20 / cw-primary-tcp-version-source-identity | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-h3-goaway-retry | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-h3-early-response | ACCEPTED | 1/2 | partial | FAIL |
| pool20 / cw-primary-h3-content-length-exception | ACCEPTED | 1/2 | head | PASS |
| pool20 / cw-primary-h3-control-stream | ACCEPTED | 0/4 | first,second,close,credit | FAIL |
| pool20 / cw-primary-h3-connect-half-close | FAILED | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | FAIL |
| pool20 / cw-primary-h3-push-credit-safety | ACCEPTED | 1/2 | eligible | FAIL |
| pool20 / cw-primary-h3-0rtt-settings | ACCEPTED | 1/3 | stored,layers | FAIL |
| pool20 / cw-primary-h3-settings-unknown-reserved | ACCEPTED | 1/3 | unknown,duplicate | FAIL |
| pool20 / cw-primary-quic-amplification-pto | ACCEPTED | 0/3 | budget,timer,client | FAIL |
| pool20 / cw-primary-quic-reset-directions | ACCEPTED | 2/3 | oneway | UNSURE |
| pool20 / cw-primary-quic-final-size | ACCEPTED | 1/3 | immutable,strength | PARTIAL |
| pool20 / cw-primary-quic-stream-limit | BLOCKED | 0/NA | NOT_MEASURED_TARGET_NOT_DISPATCHED_PREFIX_IS_NOT_TARGET_CONTEXT | UNSURE |
| pool20 / cw-primary-quic-migration-confirmation | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-quic-path-validation | FAILED | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | FAIL |
| pool20 / cw-primary-quic-stream-order | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-quic-latency-guarantee | ACCEPTED | 1/3 | abstain,flow | PARTIAL |
| pool20 / cw-primary-quic-rtt-sample | ACCEPTED | 0/3 | sample,cap,minimum | FAIL |
| pool20 / cw-primary-quic-pto-calculation | ACCEPTED | 0/3 | calculation,loss,live-spaces | PARTIAL |
| pool20 / cw-primary-quic-persistent-congestion | FAILED | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | FAIL |
| pool20 / cw-primary-quic-probe-window | ACCEPTED | 0/3 | cwnd,bytes,amplification | PARTIAL |
| pool20 / cw-primary-quic-0rtt-replay-business | ACCEPTED | 0/3 | replay,profile,post | FAIL |
| pool20 / cw-primary-quic-key-discard-recovery | ACCEPTED | 1/2 | timing | FAIL |
| pool20 / cw-primary-quic-post-handshake-auth | ACCEPTED | 3/3 | EXACT_RANGE_COVERAGE_PROVISIONAL_NOT_SEMANTIC_SUPPORT | PASS |
| pool20 / cw-primary-tcp-zero-window | ACCEPTED | 0/3 | open,probe,timing | FAIL |
| pool20 / cw-primary-tcp-simultaneous-open | ACCEPTED | 0/3 | support,states,data | FAIL |
| pool20 / cw-primary-tcp-effective-mss | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-cache-auth-stale | ACCEPTED | 2/3 | public | FAIL |
| pool20 / cw-primary-cache-must-understand | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-cache-qualified-no-cache | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-mqtt-receive-quota | ACCEPTED | 0/3 | zero,replenish,reconnect | FAIL |
| pool20 / cw-primary-mqtt-expiry-separation | UNKNOWN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool20 / cw-primary-mqtt-qos2-transaction-boundary | FAILED | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | FAIL |
| pool60 / cw-primary-h3-goaway-retry | NOT_RUN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool60 / cw-primary-h3-0rtt-settings | ACCEPTED | 1/3 | stored,layers | FAIL |
| pool60 / cw-primary-quic-pto-calculation | ACCEPTED | 1/3 | loss,live-spaces | PARTIAL |
| pool60 / cw-primary-quic-key-discard-recovery | ACCEPTED | 2/2 | EXACT_RANGE_COVERAGE_PROVISIONAL_NOT_SEMANTIC_SUPPORT | PASS |
| pool60 / cw-primary-cache-auth-stale | ACCEPTED | 2/3 | public | FAIL |
| pool60 / cw-primary-cache-qualified-no-cache | NOT_RUN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |
| pool60 / cw-primary-mqtt-receive-quota | ACCEPTED | 2/3 | zero | PARTIAL |
| pool60 / cw-primary-mqtt-expiry-separation | NOT_RUN | 0/NA | NOT_MEASURED_NO_ACTUAL_RETRIEVAL_TRACE | UNSURE |

以上为精确AND/OR完整范围覆盖，不能把0解释为无相关正文，也不能把全覆盖解释为结论语义正确。初始BM25/Dense union、RRF pool、BGE、Pack及generation-context各阶段的实际范围与缺失方面均保留在同批JSON。Blocked前缀上下文不冒充未执行目标的上下文；Agent单独依实际Observation分析。
