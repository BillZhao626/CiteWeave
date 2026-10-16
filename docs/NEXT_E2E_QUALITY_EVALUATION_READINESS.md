# Next E2E quality evaluation readiness — 2026-10-16

本轮只准备下一阶段输入；Provider0、Judge0、正式 Human Gold0，独立 Test 未开封。
真实检索结果不是答案正确率或 Agent 任务成功率。所有33题仍为
PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED。

新增门禁：真实索引映射发现10个MQTT Gold范围包含已被产品明确排除的页边行号，
对应 receive-quota、expiry-separation 和 qos2-transaction-boundary 三题。
原文/Canonical字面投影成功不等于完整Child membership。这三题的严格检索评分当前
阻断；下一轮应由实际Human核查源范围边界，产生明确新版本后再测，或另行设计带身份的
版面标签投影契约。本轮不修改旧Gold、不把去掉行号后的派生指标冒充原分数。

执行输入继续绑定 Dataset v6 combined SHA
`305045508759a8fbf81da63179cad668331cca1f1d22883b06cd7f4f18505b8c`、primary SHA
`cca87ec7f44a1eeb4db8bbabce61214a4a0867dc92ef528e14cb38e7d095d71c`、原检索输入 SHA
`4aef7319a971d002c5afbf2615d1bf4ca72ac5850a34a943598c13cd02d96056`。
每个已执行案例有原问题、固定 scope、实际 EvidencePack、真实阶段排名、模型请求及
Trace。完整版本/索引身份见本轮 manifest，不能把清理后的历史 READY 收据直接当作
下一次仍在线的索引；下次恢复必须重新读回验证 owned PG、Qdrant membership 和模型。

生成候选复用仓库 `Settings.deepseek_model=deepseek-flash`、`generation_messages` 和
现有 answer Prompt/formatter。该名称是当前本地配置的模型别名，不是已验证的不可变
提供商快照。新执行前必须记录提供商返回身份、Prompt/formatter 文件 SHA、实际序列化
messages、tokenizer 与输入/输出预留。不能从本轮 Gold 生成理想 rewrite，也不能将
未执行的多轮解释或模型工具选择补成真实历史。

`run-01/next-e2e-inputs.json` 已保存24个单轮的精确原问题、实际Pack和现有
`generation_messages` 序列化草案，连同Prompt/Formatter SHA。其 USE_ORIGINAL
intent只是准备DTO，明确标记 NOT_SENT，不冒充真实Context Interpretation结果。
原始输入没有参考答案/Gold；Gold仍只在独立评分侧。现有引用接受逻辑仍要求已授权
不可变版本和精确span解析，生成协议及接受验证失败不能显示为最终有效答案。

建议先做8个明确任务，而非沿用历史未用名额：

| 类型 | 固定建议案例 | 每任务请求上限 |
| --- | --- | ---: |
| 单轮6 | h3-goaway-retry、quic-reset-directions、quic-final-size、quic-pto-calculation、cache-qualified-no-cache、mqtt-receive-quota（完整ID均带cw-primary-前缀） | 2 |
| 多轮1 | cw-primary-h3-settings-unknown-reserved，保留全部原前缀 | 2 |
| Agent1 | cw-primary-mqtt-qos2-transaction-boundary | 6 |

这些是待 Owner 选择和授权的候选，不构成自动执行。生成阶段合计最多20请求；单次输入
最多32,000 token，输出预留2,048 token；合计输入最多640,000、输出预留40,960。
另可提出4次 Judge 校准请求，但只有真实 Human 标注导入并固定 rubric 后才具备条件。
含 Judge 总计最多24请求、768,000输入、49,152输出预留。请求上限不增加8个任务名额。

金额草案：总硬上限2 CNY。按仓库冻结的 `deepseek-flash-CNY-2026-09-13`
费率、全部峰时 cache miss 和全输出预留计算，24请求最坏预留1.929216 CNY；这只是
本地旧费率下的算术，非当前报价或实际账单。实际授权前重新核验价格与模型适配；若最坏
预留超过硬上限则不得发送。预算、截止时间和请求数必须成为新授权的明确字段。

建议新授权单次会话有效期2小时，Owner给出准确 Asia/Shanghai 起止时间；单请求60秒，
单任务总时长不超过8分钟；UNKNOWN立即冻结该任务，不重发；已发送失败不得自动重试。
仅 KNOWN_NOT_SENT 可在独立记录中最多一次重试且仍占请求上限。来源/版本/hash 漂移、
scope拒绝、预算不足、超时、非预期外部写入、索引失效或无法保留原始回执时立即停止相关
执行。未使用余额不延长时间或增加任务，不恢复任何历史 UNKNOWN。

Agent 必须由真实模型选择 `search_evidence`、`get_document_metadata`、
`read_evidence_span`，参数来自既有 Pydantic schemas。保留原 wire tool_calls、
调用ID、原 arguments、schema/scope校验、完整 Observation、送往下一次模型的实际
消息以及最终可见答案。固定问题的工具检索探针只能证明组件，不证明自主任务完成。
任务完成同时要求必要方面、精确引用、主体/条件/否定和业务事务边界正确；拒答、预算
终止、工具错误、最终协议拒绝和未送出的观察必须分别记录。

Human 优先审核原33题精确 Gold 中的 PTO 空间/密钥状态、规范强度和例外、来源版本、
性能保证的证据不足、NAT重绑定/主动迁移、MQTT QoS2/业务事务边界。不得填造审核者、
时间、独立性或审批版本。Judge 复用现有必要方面/归属/矛盾 rubric 的明确版本；历史
IETF 假PASS、NIST归属误判和 schema失败均未被本轮校准消除。需真实独立标签后报告
逐单元一致率、precision/recall/F1、混淆矩阵、不确定比例及分母；当前均 NOT_MEASURED。

当前Primary Core rubric为 `cross-domain-gold-policy@1`，契约
`evaluation-rubric-v1`，文件SHA256
`7167de9b78f3c874dcd9ee3cf6b7c8fcbb6dcf982e03fb494519d07a5f0e8b07`。
后续Judge提示候选为 `evaluation-judge-predicate-v4.txt`，SHA256
`c565d2f5a8468236f960e00a5eb56a114fd2a6a45eb08c1d8d6f40eb55b1d52c`；本轮未调用、
未校准其适用性。正式请求还需绑定具体Gold/实际输出/分段/evidence/rubric身份，
不能只凭提示名称复用历史评分。

完整端到端分母仍为24单轮、4多轮、4Agent和单列1治理。8题建议只是有限 Development
诊断，不是33题端到端完成，更不是独立质量认证。独立 Test 的保管人、未暴露内容、
访问日志、冻结版本与独立评审仍需另行建立，不能用这些已暴露开发题替代。

24份消息草案绑定冻结pool20基线的实际Pack；后续若选择pool60，需要明确新配置和独立消息身份。候选4题排序退化、1次绑定超时及MQTT映射边界均应进入下一轮选择依据。
