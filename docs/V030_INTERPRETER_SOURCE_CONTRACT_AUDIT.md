# Interpreter 来源契约：精确拒绝位置与修复边界

2026-10-21。审计 reference21 与 mode22 baseline 的14份真实 Interpreter wire，
不修改原输出、历史、状态、Gold 或契约，不发送新的模型请求。

当前 TCP 最后轮失败不是缺少历史。实际已发送的历史来源 signals 中 topic/task
为空，entities/constraints 均为空；唯一活动 StateItem 是 unresolved_intent 的
ambiguity。模型仍把前轮 original_question 中“只问TCP规范要求，应用策略不是
规范依据”复制成了 history constraint。该文字确实在历史提问中，但不在任何
可继承 fact 中，也不是这个 ambiguity StateItem 的值或种类。

实际 wire 为 continue + required，corrections 与 ambiguities 均为空。
interpret.validate_fact 先因 constraint 不在来源的 signals.constraints 内拒绝，
错误为 interpretation_incomplete_provenance；尚未到 pending-ambiguity 分支。
这是 Interpreter 提案及已有 fact catalogue 遵从问题。域校验正确拒绝了伪造
事实；不得把审计提问升级为事实、改 origin、补 StateItem 或自动补 correction。

另审计了仅收窄 relevant_sources Schema 的假设。安全来源能力集合必须包含
全部实际 catalogue origins，以及活动 correction StateItem 的 introduced_by；
不能删除真实歧义候选、完整更正组或 return 的合法路径。该上界在14份旧 wire
中仅能排除两份已经非法的来源选择，当前 TCP 的来源 pair 本身仍有合法状态
更正用途，必须保留，所以不能修复上述事实错误。旧 Schema 已限制历史 fact
来自 catalogue，模型仍可能忽略消息内 Schema；输入 enum 不是强制解码保证。

决策为 CLOSED_NO_IMPLEMENTATION_OR_PAID_ENUM_CONTROL。没有新增 Schema 变体、
Prompt 措辞、自动修复、付费对照或晋级。下一项 Interpreter 修复必须直接解决
真实 catalogue 遵从问题，并保护来源更正、当前/历史混合歧义、实体或约束继承
及 return；重放合法只能作为确定性边界，仍须真实最终答案对照证明收益。

完整实际 wire 与原始请求/结果/记录 SHA 在本地忽略目录
`source-capability-audit25/`，Manifest
`854d7f31496dec451586f684bb3b2cfb172a435f9d86d8b6a8d1e2f61e069bc5`。
初次辅助脚本缺少 jsonschema 依赖的失败保留，未安装依赖；恢复检查仅验证
有界 catalogue/allOf 与假想 enum/maxItems 子句，不冒充完整 JSON Schema 验证。
Human 仍 HUMAN_PENDING、Independent Test NOT_RUN、发布 NO_GO。
