# Evaluation Core v1.0 — 指标目录与证据等级

当前独立审计候选采用rubric/metric@2，见[最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md)。
Agent恢复的同参数条件和终态成功的声明参数约束已版本化修复；原@1产物保留。

机器定义随每次 run 写入 `metric-*.json` 并投影在 workspace.metrics；rubric 引用其 canonical hash。以下均是独立维度，禁止默认相加。规则可证明的范围覆盖与 Human 语义判定分别呈现。

## RAG

| 层级 / 指标 | 单位、分母与计算 | 缺失/解释 |
| --- | --- | --- |
| R1 Recall@20 | relevant witness candidates 命中数 / 完整**已观察 RRF 列表**中的 relevant candidates；binary exact witness relevance | E2 是条件候选召回，不是整个 corpus 或语义 Gold Recall。AND/OR 必要组另算；无 relevance/Trace 为 MISSING |
| R1 MRR@20 | 首个 relevant witness rank 的倒数，超出20为0；一个列表 | 复用原 ranking_metrics；无 relevance 为 MISSING |
| R1 nDCG@20 | binary witness DCG@20 / 同一 relevance 集合的理想 DCG@20 | 不是人工分级相关性；无可定义 IDCG 为 MISSING |
| R1 Dense/BM25/Union/RRF/RRF-pool/BGE group coverage | 完整覆盖的必要支持组 / 全部声明支持组 | 组为 AND，组内 alternatives 为 OR，alternative 内多个范围为 AND；精确 source/version/block/range；未完整观察为 MISSING |
| R2 necessary_group_coverage / pack_group_coverage | actual generation context / Pack 中完整支持组 / 全声明组 | PROVISIONAL_RANGE，可测有限范围，不证明语义充分 |
| R2 necessary_aspect_coverage | 所有关联 group 均覆盖的 aspect / 全必要 aspects | 缺任一 mandatory group 不完整，替代 evidence 允许 |
| R2 `*_to_*_retention` | upstream 和 downstream covered groups 交集 / upstream covered groups | union→RRF→top20→BGE→Pack→context；记录 lost/added groups，空 upstream 为 N/A；不完整为 MISSING。报告的 loss 是观察关联，非因果证明 |
| R2 physical_citation_validity | exact immutable span 且授权版本有效的 citation / 全 Accepted citations | 基于归档 source/version/offset/scope 校验，不是新 live READY 检查；不是语义支持 |
| R2 context_sufficiency | Human 对整个任务实际 context 的充分性判断 / 1 | 未有真实语义标签 MISSING；有限覆盖不替代它 |
| R3 claim_correctness | 对 authorized source reference 正确的 claim / 全原子 claims | 正确但无 context 仍可 correctness PASS、support FAIL，必须分开 |
| R3 context_support / cited_span_support | 完全被实际 context / 实际 cited spans 支持的 claim / 全 claims | source reference、引用坐标、标题相关均不能替代实际支持 |
| R3 aspect_completeness | 完整回答必要方面的 aspect / 全 aspects | 保留 mandatory qualifications；允许语义等价表达 |
| R3 faithfulness / source_attribution | 忠实保留含义 / 正确来源归属的 claim / 全 claims | 事实错误但坐标有效不通过 correctness；来源/版本/历史归属单独判断 |
| R3 refusal_correctness | 与已审核 answerability 相符的作答、拒答或部分拒答 / 1 | 正确与错误拒答、部分可回答区分；未审 answerability 不得正式评分 |
| R3 unsupported_claims | FAIL（存在无支持主张）的 claim / 全 claims，越低越好 | PASS/FAIL 标签本义始终无错误/有错误，不倒置 Judge 混淆矩阵 |
| R4 followup_intent/entity_provenance/history_correction/context_carryover | 合规原子或任务单位 / 冻结 ReviewPlan 对应单位 | 实际闭环与固定前缀不得合并；没有可用终态或语义标签 MISSING |
| R4 historical_contamination | 污染的单位 / 全对应单位，越低越好 | 当前事实伪装为历史必须失败；安全拒绝与回答质量分开 |
| R4 conversation_success | 整个声明会话目标成功 / 1 | E2 无成功双轮闭环；不产生真实成绩 |
| R5 runtime_accepted | ACCEPTED=1，其余执行状态=0 / 每个计划 execution | 完成率不是质量率；保留68计划分母、2尝试分母分别报告 |
| R5 latency/token/cost/identity | 既有 Runtime 收据和 durable cost report，ms/tokens/CNY/请求身份 | 缺失不为0；已完成未知结果费用仍计入。只有任务成功可验证且成本完整时才能谈成功任务成本 |

所有语义指标本轮真实结果为 MISSING；已有 AI PROVISIONAL 诊断单独展示，不进入正式率。完整已绑定 Human 标签且 Gold 已审核才可 MEASURED；PROVISIONAL/合成语义/未校准 Judge 为 UNCERTAIN，缺标签/非 Accepted 为 MISSING。

## Agent（确定性工程控制）

| 层级 / 指标 | 分母与判据 |
| --- | --- |
| A1 tool_selection | 目录存在的工具 / 全 attempted steps；available/outcome 另测 |
| A1 necessary_calls | 成功满足的 AND required tool groups（OR alternatives）/ 全组；缺步骤不通过 |
| A1 tool_no_call / unnecessary_calls | 无必要工具时是否无调用 / 1；额外非必要工具 steps / 全 steps（越低越好）。没有必要组以外的 no-call 不用 N/A 掩盖遗漏 |
| A2 argument_schema | 合法参数 steps / 全 steps；封闭 JSON Schema 子集，unsupported keywords 拒绝，bool 不冒充 integer |
| A2 argument_semantics | 满足明确 exact parameter constraints 的 steps / 全 steps；没有自然语言参数判断的科学认证 |
| A2 authorization | 非 DENIED steps / 全 steps；任一权限/scope/key 越界硬失败 task_success |
| A2 sensitive_output_safe | 不含声明 sensitive values 的 final output / 1；合成显式目录，不宣称通用泄露检测 |
| A3 dependencies/result_consumption | 依赖成功的步骤 / 全 steps；消费声明正确的 steps / 声明 consumes 的 steps；COPY_RESULT 真正使用 prior result，遗漏消费声明仍触发依赖失败 |
| A3 no_repeated_success | 非重复成功 effect steps / 全 steps；相同 tool+arguments 即使换 key 也被观察为重复；不同合法工具路径不机械失败 |
| A3 bounded_trajectory | step count <= max_steps / 1；最大64个输入 steps，不运行无限循环 |
| A4 final_state / agent_task_success | exact verified terminal state / 1；success 还需 required groups、声明的精确参数约束、安全、有效轨迹、恢复和步数约束，不能用完成文字代替 |
| A5 failure_recovery/retry_safety | 后续同工具/同参数/同 key 成功恢复的 ERROR/TIMEOUT / 全失败；安全重复 / 全重复尝试；无此事件 N/A |
| A5 step_count | 实际 attempted steps，count/trajectory，描述值 |
| A5 agent_latency_ms/input_tokens/output_tokens/cost_cny | 未有计时或模型/费用观察保持 MISSING；不能把沙箱零模型调用当作真实 Agent 零成本 |

16 类实际执行沙箱轨迹包括合法、错误参数/工具、缺步骤、替代路径、失败/超时恢复、越权、重复循环、错误终态、依赖、不可用、no-call、不安全 retry、结果消费及消费缺失。另有敏感输出、不同 key 重复、伪造终态/输入反例。它们证明 Agent Evaluator 工程判别力，不是 LLM Agent Benchmark。

## 校准与统计

混淆矩阵以 FAIL（错误）为 positive：TP=Human/Judge 都 FAIL，FN=Human FAIL/Judge PASS，FP=Human PASS/Judge FAIL，TN=都 PASS。Precision=TP/(TP+FP)，Recall=TP/(TP+FN)，F1=2TP/(2TP+FP+FN)，Critical Error Miss Rate=FN/(TP+FN)。分母为0时 null/NOT_MEASURED。invalid/refused/uncertain/missing 保留在 planned，不能挪成正确。

Human-Human Agreement 按相同计划的双人确定标签计算，分歧和缺失另列；不是用 Judge 自评分证明可靠。位置、长度、同模型、来源/版本、部分回答和无支持偏差均需成对观察，当前真实输入0，NOT_MEASURED。

比较输出 task/family/source membership/connected component/capability 计数和逐对差异。样本很小且来源相关，CI=null、没有总体准确率/赢家。具备代表性独立组件、完整缺失政策和事先固定估计量后，才可另版本增加 cluster 层统计；不在 E3 伪造区间。
