# Real E2E recovery comparison — 2026-10-17

**GENERALIZED_REPAIR_PARTIAL / HUMAN_CERTIFICATION_PENDING / NO-GO_FOR_FORMAL_QUALITY_RELEASE.**

Accepted合并RAG ACCEPTED与Agent COMPLETED，仅代表合法执行终态。所有语义评价均为暴露Development上的AI非盲PROVISIONAL；Human正式评分0，独立Test0。

| 执行 | 完整33题合法终态 | 单轮 | 多轮 | Agent | 治理 | 固定整题拒答 |
| --- | --- | --- | --- | --- | --- | --- |
| 冻结原始 | 20/33 | 18/24 | 2/4 | 0/4 | 0/1 | 10 |
| 第一轮，新模型链路 | 31/33 | 23/24 | 4/4 | 3/4 | 1/1 | 2 |
| 第二轮，新模型链路 | 28/33 | 21/24 | 3/4 | 3/4 | 1/1 | 6 |
| 第三轮，20个单轮意图复用 | 31/33 | 22/24 | 4/4 | 4/4 | 1/1 | 6 |

第三轮所有33题都有新的真实检索/生成或自主工具尝试；20个独立单轮只复用第二轮已实际验证的USE_ORIGINAL意图，问题、不可变版本Scope、无历史/状态/改写均核对，保留typed turn_task并再次Core校验。其余5个单轮、4个多轮全部前缀及4个Agent用新模型路径。**不能称第三轮33题全部重新调用Interpreter，也不能直接比较完整E2E时延。** 最后一次完全新Interpreter的33题是第二轮。

另外两轮各10个定向任务分别9/10、7/10合法。最后1项citation-probe-v1独立新Interpreter+生成Accepted；这只是新RAG引用规范化配置的一题探针。**不把它替换第三轮UNKNOWN拼成32/33；该新配置完整33题NOT_RUN。** 全部43+43+33+1=120位置均保留。

第三轮未完成两项：key-discard的已完成生成因全角括号引用被拒绝，Run UNKNOWN；MQTT expiry在检索阶段deadline_elapsed，生成请求0。前者有exact-Pack白名单离线6处转换回放及独立新探针，旧UNKNOWN不变；后者一次无Provider复核1.46秒成功，原失败不变，具体超时原因未证实。

研发目标28/33、单轮22/24、Agent至少3/4、多轮至少3/4在第三轮达到。P1完整性、条件/主体和内部一致性仍有实质缺陷，所以不宣布GENERALIZED_QUALITY_REPAIR_VERIFIED。

## 全部冻结任务逐项状态

| Case | 冻结原始 | 第一轮 | 第二轮 | 第三轮 | 第三轮解释模式 |
| --- | --- | --- | --- | --- | --- |
| cw-primary-h3-goaway-retry | UNKNOWN | ACCEPTED | UNKNOWN | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-quic-pto-calculation | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-cache-qualified-no-cache | UNKNOWN | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-latency-guarantee | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-h3-settings-unknown-reserved | ACCEPTED | ACCEPTED | UNKNOWN | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-mqtt-qos2-transaction-boundary | FAILED | COMPLETED | COMPLETED | COMPLETED | 新Interpreter/Agent链路 |
| cw-primary-mqtt-receive-quota | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-reset-directions | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-tcp-version-source-identity | UNKNOWN | ACCEPTED | ACCEPTED | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-h3-early-response | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-h3-content-length-exception | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-h3-control-stream | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-h3-connect-half-close | FAILED | FAILED | FAILED | COMPLETED | 新Interpreter/Agent链路 |
| cw-primary-h3-push-credit-safety | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-h3-0rtt-settings | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-amplification-pto | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-final-size | ACCEPTED | ACCEPTED | UNKNOWN | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-quic-stream-limit | BLOCKED | ACCEPTED | ACCEPTED | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-quic-migration-confirmation | UNKNOWN | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-path-validation | FAILED | COMPLETED | COMPLETED | COMPLETED | 新Interpreter/Agent链路 |
| cw-primary-quic-stream-order | UNKNOWN | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-rtt-sample | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-persistent-congestion | FAILED | COMPLETED | COMPLETED | COMPLETED | 新Interpreter/Agent链路 |
| cw-primary-quic-probe-window | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-0rtt-replay-business | ACCEPTED | UNKNOWN | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-quic-key-discard-recovery | ACCEPTED | ACCEPTED | ACCEPTED | UNKNOWN | 实际已验证意图复用/Core重验 |
| cw-primary-quic-post-handshake-auth | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-tcp-zero-window | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-tcp-simultaneous-open | ACCEPTED | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-tcp-effective-mss | UNKNOWN | ACCEPTED | ACCEPTED | ACCEPTED | 实际已验证意图复用/Core重验 |
| cw-primary-cache-auth-stale | ACCEPTED | ACCEPTED | UNKNOWN | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-cache-must-understand | UNKNOWN | ACCEPTED | ACCEPTED | ACCEPTED | 新Interpreter/Agent链路 |
| cw-primary-mqtt-expiry-separation | UNKNOWN | ACCEPTED | ACCEPTED | FAILED | 实际已验证意图复用/Core重验 |

## 授权和证据身份

代码基线a530c23；本地分支codex/v03-human-grounded-quality-repair。实际模型源HEAD依次dcc52af、c0f39ff、203f62a、657f7a2；以各轮manifest、实际请求/响应和当前源哈希审计为准。首次调用缓存的harness早于UI hook，第一轮UI由自有快照恢复后单独只读验证，不冒称原运行已执行该hook。

新授权累计120/120逻辑任务、296/300生成相关请求、60/60 Judge；全部356 Provider COMPLETED，新传输UNKNOWN0。已达到逻辑/Judge硬上限，不再付费继续，即使剩余调用或金额。估算1.65509292 CNY，保守预留12.847150 CNY，实际账单UNAVAILABLE；报告Token输入1897739、输出113949。原issued_at/24h截止未重置，旧Judge UNKNOWN和旧账本不动。

私有全量收据：.runtime/evaluation/quality-repair-20261016/，最终HUMAN_REVIEW_DELTA_PACK为review-07的HTML/完整Markdown/JSON/hash/portable.zip。HTML直接保留全部实际输入、答案、上下文与轨迹；每位置完整JSON还保留全部API回读和审计几何。原包及解压包均验证120位置/1632相对链接，完整Markdown/JSON身份、3993成员哈希与确定性ZIP重建通过；见review-07-validation.json。审核与最终门禁身份见HANDOFF和QUALITY_RECOVERY_STATE.json。原始历史、失败尝试、未评分分母均保留。
