# E4 — Human Gold / Judge 科学校准准入交接

后续Owner决定（2026-10-10）：[受限工程冻结已批准，E3关闭](EVALUATION_CORE_V1_OWNER_FREEZE_DECISION.md)。当前 [E4-A材料与真实审核入口](EVALUATION_E4A_READINESS.md) 已交付；Human/Judge/Benchmark仍PENDING，历史DB恢复仍PARTIALLY_VERIFIED。下文待批准表述保留原交付时点，不能覆盖此后决策。

E3-Final当前入口为 [最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md) 的修复源码94b16b3，
建议CONDITIONAL GO，只用于文件流程与明确自有隔离环境；完整历史DB恢复仍部分验证。
使用 `.runtime/evaluation/e3/final-audit-20261010/freeze-run-02/` 的 rubric/metric@2、
新ReviewPlan hash与空表，不直接复用历史rubric@1标签。Owner架构批准、实际Human与付费Judge
授权仍未发生。审核导入要求独立盲审声明；正式语义分需重放实际批准/评分材料，哈希引用或
“已审核”字段不足以得到成绩。平台启动须显式本地postgres管理DSN及本轮自有数据库上下文。
以上证据限制不妨碍独立Human审核材料，但不准许业务库迁移或恢复E2 Campaign。

E3 工程已准备可运行审核与校准流程。当前适用真实 Human Gold **0**，真实 Human assessment **0**，Judge 调用 **0**；68 Gold 和153 necessary aspects 仍为 PROVISIONAL。E2 只有一个真实 Accepted 输出和一个真实 UNKNOWN 的 Interpretation 响应；其余66没有真实输出，不能制造 Human/Judge 模型评分对。工程控制声明不计入这些计数。

## 先审什么

最终 E3 run 的 `calibration-batch-candidate.json` 保存9项候选的 family、source_clusters、difficulty、capability 和材料类型；`gold-candidate-*-blind.html/json` 已实际生成，未推断批准。

| 材料 | 理由与适用性 |
| --- | --- |
| `e2-normative-must` | 唯一 Accepted；先审新 core Gold，再对6个分段原子 claims、必要方面分别做事实/context/cited 支持，核对定义续行和 citation。只有它现在可形成真实回答评分对 |
| `e2-normative-must-followup` | 原始历史来源错误/安全拒绝/UNKNOWN。审核 History_CONTROL 与 provenance，保留原响应/费用；不是 Accepted 答案，也不是成功闭环 |
| combine-partials、cloud-gpu-absence、future-leap-absence | 准备部分可答、正确/错误拒答和必要方面；目前仅 Gold 材料，无真实模型输出 |
| version-invalidation-boundary、source-ownership | 来源/版本归属、授权与边界；目前仅 Gold 材料 |
| cloud-counts、usgs-provenance | 多方面、数字与来源、不同领域；仅 Gold 材料 |
| Agent 16 controls及额外反例 | 正确工具、错误参数/选择、必要步骤、替代路径、失败/超时恢复、越权、循环、终态、结果消费。确定性工程真值；不是 LLM Agent 样本 |

事实错误、方面遗漏、正确/错误拒答、证据冲突、历史污染等未有实际模型输出的类别，只能先审 Gold 或使用明确的合成控制。E4 如需真实配对，另行授权生成这些类别的有界输出。建议候选批次先覆盖上述类别，而不是要求把68任务全部审完才操作平台。

独立性按 source lineage / correlation connected components 分配校准与后续验证。多个 RFC 变体、版本、追问不得各自计成独立来源。Development 已暴露，不能改名为 Sealed。候选 difficulty 为已有标记，unrated 不能冒充验证难度。当前样本没有统计充分性。

## 人员与盲审

需要两名独立人类审核者和一名必要时的第三人仲裁者；Owner 负责授权、身份真实性 attestation、来源权限和最终准入。作者/AI不能充当独立审核者。建议 Gold 审核与答案评分分步完成：先独立确认 answerability、必要方面、AND/OR alternatives、范围/版本；再用同版 rubric 独立标注全部原子单位。互相不看标签，Judge 不看 Human 结果。

每个单位标签 PASS=无该类错误、FAIL=有错误、UNCERTAIN=无法确定、PENDING=未审，必须提供可追溯 evidence reference/rationale。缺失保持缺失，分歧记录后第三人精确绑定两份导入仲裁。Owner custody 真实性不由一个 JSON 文件或模型断言证明。

## 实际步骤

以下 `$batch` 指向最终 E3 run；最终位置与身份见 [冻结](EVALUATION_CORE_V1_FREEZE.md)。所有新输出必须不同目录。先从空表和 schema 填写真正 reviewer/attestation、时间和标签；不得使用测试的 synthetic 声明。core Gold 审核包与旧 E2 rubric 不同，旧批准不能直接挪用。

```powershell
$batch = '.runtime/evaluation/e3/final-audit-20261010/freeze-run-02'
.venv/Scripts/python.exe scripts/evaluation_gold_review.py --packet "$batch/gold-packet-actual.json" --decisions .runtime/evaluation/e3/e4-human/gold-decisions.json --reviewers .runtime/evaluation/e3/e4-human/reviewers.json --independent-required --output .runtime/evaluation/e3/e4-gold-approved-01
.venv/Scripts/python.exe scripts/evaluation_core.py bind-reviewed-plan --plan "$batch/review-plan-actual.json" --packet "$batch/gold-packet-actual.json" --approval .runtime/evaluation/e3/e4-gold-approved-01/approval-e3-core-gold-review.json --output .runtime/evaluation/e3/e4-bound-plan-01
```

如果 Gold 分歧，先使用原 Gold CLI 的 `--adjudication`。若必要方面、解释或证据需要修正，先建立新 packet/Gold version 和理由，再审，不修改历史 packet。新版 ReviewPlan 的 hash 改变，答案评分表必须绑定新 hash，不能复用旧 grade identity。

Gold-only 任务批准后可以直接使用 `gold-workspace-refresh --workspace "$batch/workspace.json" --packet <候选packet> --approval <对应批准收据> --output <新E3目录>`。它保留 NOT_RUN 和原分数；当前 Gold 与 score Gold 在 UI 独立呈现。没有答案的任务无需虚构 ReviewPlan 或评分标签。

```powershell
$plan = '.runtime/evaluation/e3/e4-bound-plan-01/result-bind-reviewed-plan.json'
.venv/Scripts/python.exe scripts/evaluation_core.py human-import --plan $plan --review .runtime/evaluation/e3/e4-human/review1.json --output .runtime/evaluation/e3/e4-human-import-01
.venv/Scripts/python.exe scripts/evaluation_core.py human-agreement --plan $plan --review .runtime/evaluation/e3/e4-human/review1.json --second-review .runtime/evaluation/e3/e4-human/review2.json --output .runtime/evaluation/e3/e4-agreement-01
.venv/Scripts/python.exe scripts/evaluation_core.py judge-request --plan $plan --rubric "$batch/rubric-core.json" --output .runtime/evaluation/e3/e4-blind-request-01
```

有分歧时加 `--adjudication`，该 ReviewImport 必须独立第三人且 adjudicates 引用两个确切导入。Judge 只获得 `result-judge-request.json`，其中 source reference 与实际 context/cited excerpts 分开；不发送整个含批准材料的 ReviewPlan 或 Human 标签。

E4 另行授权的 transport 执行真实 Judge，使用外部既有 accounting receipt。E3 parser 不联网、不买模型、不继承 E2 预算。准备 JudgeIdentity（真实 provider/model/version、相同 rubric/prompt、`IMPORTED_AUTHORIZED_RESULT`）、原始 structured output 及 accounting ArtifactRef 后：

```powershell
.venv/Scripts/python.exe scripts/evaluation_core.py judge-import --plan $plan --judge-identity .runtime/evaluation/e3/e4-judge/identity.json --judge-output .runtime/evaluation/e3/e4-judge/output.json --accounting .runtime/evaluation/e3/e4-judge/accounting-ref.json --output .runtime/evaluation/e3/e4-judge-import-01
.venv/Scripts/python.exe scripts/evaluation_core.py calibrate --plan $plan --review .runtime/evaluation/e3/e4-human/review1.json --judge-result .runtime/evaluation/e3/e4-judge-import-01/result-judge-import.json --family e2-family-normative-must --cluster publisher:IETF --output .runtime/evaluation/e3/e4-pair-01
.venv/Scripts/python.exe scripts/evaluation_core.py calibration-batch --batch .runtime/evaluation/e3/e4-judge/calibration-batch.json --output .runtime/evaluation/e3/e4-calibration-01
```

批次 JSON 使用 CalibrationBatch schema：protocol + entries，每个 entry 含绑定的 plan/human/judge、family/source_cluster。CLI 拒绝重复计划或混合 Judge/Rubric 版本；同一 plan 下的不同指标分别统计，不把相关单位变成独立任务。明确 critical categories、missing 和 eligible。invalid/refused/unavailable 仍在 planned 分母。

有 source packet 时 family 和 cluster 必须属于实际 task 元数据，不能随意声明独立样本。cluster 数仍是声明成员的描述统计，真正来源组件独立性由分配表和 Owner 验证；批次不自动认证。真实导入只证明存在一个结果引用，无法从 accounting hash 得知物理调用数时 UI 保持 MISSING，不猜成0。

```powershell
.venv/Scripts/python.exe scripts/evaluation_core.py workspace-refresh --workspace "$batch/workspace.json" --input "$batch/input-e2-normative-must.json" --previous-score "$batch/score-e2-normative-must-2.json" --plan $plan --review .runtime/evaluation/e3/e4-human/review1.json --second-review .runtime/evaluation/e3/e4-human/review2.json --output .runtime/evaluation/e3/e4-workspace-01
```

必要时添加第三人 `--adjudication`；可加 Judge result/family/cluster 保存配对统计。启动隔离 workspace server 时改选新 projection。再次刷新使用输出中的 `input-current.json` 和新 score；原投影和原分数不覆盖。

## 事先固定的校准协议

`protocol-e4.json` 在真实 Judge 结果产生前已冻结候选：每个类别至少20个 eligible paired units、至少3个声明来源组件、两名独立人类；错误检测 precision≥0.90、recall≥0.95，critical miss≤0.05。它们是下一阶段的候选准入阈值，不是现有样本达到充分性的声明；Owner 如调整须在真实结果前登记新 protocol version。

校准和独立验证按来源连通组件分离，禁止通过改名消除 leakage。报告 error-positive confusion matrix、precision/recall/F1、critical misses、Human-Human agreement、eligible/planned/missing 与各能力类别。没有错误 positive 时 recall/miss rate 未定义，不能写成完美。

偏差试验固定位置交换、长度匹配、同模型自评、来源/版本错误、部分回答、无支持证据六类；使用同目标、同 rubric、同 evidence 的成对标签，统计变化和缺失。Judge、Prompt 或 Rubric 升级需要新版本，并在保留旧输出的相同材料上双边重评分；不同模型自己给高分不构成校准。

现在可计算规则、终态、有限覆盖、运行/费用和合成输入统计；真实 Human/Judge 一致性、科学语义率、真实偏差/稳定性均 NOT_MEASURED。批次代码不自动签发认证，即使局部阈值满足，也需真实身份、独立样本、critical misses、偏差及 Owner 审核。

## E4 授权与正式 Benchmark 恢复条件

待 Owner 明确：真实审核者及 attestation、校准/独立数据分配、Judge provider/model/版本、候选与配置身份、per-call及全局费用/token/预留输出/调用数上限、期限、无效/UNKNOWN处理、风险 accounting 与有限停止规则。旧 E2 未用预算、UNKNOWN reservation 或其截止日期都不是新授权。

完成真实 Human Gold、双人/仲裁、Judge 独立验证和能力分层质量认证后，另行冻结正式 RAG Benchmark 的 Gold/Rubric/Dataset/candidate/config/完整分母和预算。E2 的 coverage/reliability expansion gates 仍 FAIL，不能自动重启。生产 RRF/Prompt/Interpretation 修复如需要，必须独立受控实验，再通过相同口径回归。E4 可直接用 Core 的审核、导入、校准、重评分和比较接口；无需改业务 schema 或重写 Core。
