# 独立 Evidence 候选：真实回答收益与保留决定

2026-12-12，本轮 Goal 继续 ACTIVE。保留 `current-v1` Memory、原默认检索、
原产品视觉与上一轮全部资产；退步的组合候选继续暂停。

本次确实获得两条内容收益：已曝光开发题 ASY03 从拒答变为正确解释
`TaskGroup.create_task()` 的关闭条件与 3.13 变化；未用于调优的新题 ASY04
从拒答变为完整解释取消异常的传播、吞掉异常的风险和 `uncancel()` 的例外。
后者从正常浏览器空会话实际发送，走真实 Interpreter、检索、Writer 和 Acceptance。
这些收益支持独立保留机制，仍不支持全局默认晋级。

| 父案 | 比较方式 | 基线 T | 候选 U | 实际 Pack tokens |
|---|---|---|---|---|
| ASY03 开发 | 双方自主、空会话 | 0/3，拒答，Strict 失败 | 3/3，Strict 通过 | 349→984 |
| ASY01 开发 | 双方自主、空会话 | 1/3，Strict 失败 | 未发布，0/3，Strict 失败 | 236→1704 |
| ASY04 新题 | 双方自主；U 从浏览器发送 | 0/3，拒答，Strict 失败 | 3/3，Strict 通过 | 290→1718 |
| ASY05 新题 | 固定实际 Interpreter，双方新 Writer | 1/3，Strict 失败 | 2/3，Strict 仍失败 | 334→618 |

三个自主父案完整分母：Strict **0/3→2/3**，必要方面 **1/9→6/9**，
发布 **3/3→2/3**。其中真正首次使用的自主确认只有 ASY04 这一个父案。
ASY05 单独看：补回父任务 `cancel()`、下一次 `await` 与正确版本，但没有完整
说明“3.13 同时改进计数保留”，按冻结第三方面保守不给完整分。不得混入自主成绩。
两个新题来自同一份已读官方文档，不能声称独立来源域泛化。

四个配对的描述性 Strict 胜/平/退为 2/2/0，必要方面胜/平/退为 3/0/1，
发布退步一个。双方发布的三个父案混合子集为 Strict 0/3→2/3、必要1/9→8/9，
只是条件子集；不可替代包含 ASY01 缺失的完整分母。评分者是实施助手，身份开放，
没有独立盲审。原始回答和评分 hash 均保留。

## 最早失效点与实际机制

四个配对的查询、完整 rank 顺序、四个原 seed 均相同，原 expanded Pack 全部保留。
ASY03/04 的关键规则在同页原文中，却被只含几行的 Pack 割断；Writer 正确拒答。
U 沿已选父块中既有 top12 命中补连续原文：至多3个父块、每块24 atoms、
额外3200字符，最终2048 BGE tokens / 6400序列化字符 / 96 atoms 上限不变。
不是改写答案、复制整页、增加 seed、重做检索栈或针对函数名加规则。
[实现](../src/citeweave/source_corridors.py) · [组装](../src/citeweave/evidence_selection.py) ·
[持久来源复验](../src/citeweave/conversation_evidence_pg.py) · [ADR](ADR_BOUNDED_RANKED_SOURCE_CONTEXT.md)。

ASY01 的禁止新增任务规则在未选中的另一个 partition，U 没有恢复它；实际 Writer
耗尽4096思考 tokens 而无最终文本。仍保留业务 UNKNOWN、零内容分和全额费用预留。
ASY05 的版本续句仍被区间端点截断；已定位但本批不再调参，也没有重发请求。
两个原正确普通题的只读重放 Pack hash 完全不变；这只是局部保护证据，
尚不是新增普通问题的真实端到端不退步确认。

44/44 实际引用重新从许可 PDF 解析，来源 SHA、版本、偏移、quote、字符框一致。
ASY04 新增 E4–E6、E8–E12、E13–E15 分别支持三个必要方面；物理校验通过率
不能代替通用语义支持率。浏览器验证了 E14 原文高亮、39片段的 Context Inspector，
以及答案、状态、head 同属 Acceptance `fda7ede6-82d3-435d-b90e-883d5bf52c0b`。

## 成本、可靠性与工程保护

三个自主位置的总输入/输出 tokens：T 16363/4669，U 18635/7124，包含未发布消耗；
持久 Run 时长中位数14.420s→21.461s。没有延迟收益主张。
固定 Interpreter 对照少执行一次解释请求，不能把其成本差异归因于 Evidence。

共享40次授权已经全部计数，包括一次已证明未连接的尝试；39次有真实 usage，
其中一次只有 length 终态、没有业务 Final。安全费用 **CNY0.589934 / 1.50**；
累计190次、安全费用2.609904，未越原300次/CNY10边界。旧预留历史不改写。
完成请求按真实 usage 的峰值未命中费结算，未连接和已证明 length 失败仍留全额。
按缓存及周末时段重算约0.17747748，与只读账户减少约0.18吻合；均非发票。
[本日核对的官方费率](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。

12.232050 是跨阶段历史原始预留累计，不是当前账单或可重复扣除的占款。
真正 UNKNOWN 仍阻止派发；有限的原始流终态证明与 PG 未连接证明只追加账本，
不改旧业务结果，不允许重发不确定请求。[终态证明](../src/citeweave/evaluation/foundation/terminal_rejection.py)。

本批最后122份实际 Acceptance 已封存并按 hash 恢复；本地18750现为结果浏览器，
不派发新模型请求。原稳定入口、源码默认值和原工作树均受保护。

工程检查：3025非集成通过、145跳过、558集成未选；独立PG24通过，Ruff与配置
mypy通过，前端lint/typecheck/build通过。源码/测试/benchmark格式检查通过；
全仓格式检查另报原有 `M1_API_USAGE.md` 代码块格式差异，未做无关改动。
前端构建仍提示原有大chunk。上述检查不作为回答质量改善的替代证据。

## 采用、复现与下一优先级

**决定：独立保留 U 为显式 opt-in 研发候选；不设为默认。**
真实收益已经超出 I02，但可靠性、普通题确认和来源域外推仍不足。两轮机制迭代到此
停止，不为第三个缺口继续堆规则。Memory 首写和 S05 纠正、20轮父案仍为 PARTIAL；
本批没有 Memory 改进可晋级。

复算不调用模型：在本 worktree 设置 `PYTHONPATH=src` 后执行：

```powershell
python -m benchmarks.evidence_neighborhood_readout --root .runtime/evidence-neighborhood-final-20261212 --corpus .runtime/evidence-corpus-20261212 --assessment .runtime/evidence-neighborhood-readout-20261212/assessments.json --out .runtime/evidence-neighborhood-readout-20261212
```

同目录 `readout.md` 含逐字实际问答；`readout.json` 含完整分母、条件子集、
阶段使用量、实际 Context/Trace、冻结词组 Recall/MRR/nDCG 诊断口径和来源检查。
这些排名指标是限定的词组/单元诊断，不是全语料语义 relevance 标注。
无评分文件时只导出模板；评分必须匹配原答案 SHA。

下一优先级是普通正确题与来源域外的少量确认、ASY01 未选父块的准入缺口，
以及 Memory 的双重原生输出违约。需要新产品请求时须另获小批授权；剩余费用
空间不是请求授权。Goal 保持未完成，不进入正式收尾。
