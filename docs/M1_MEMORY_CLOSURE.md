# CiteWeave M1 Memory 收尾：HOLD，结束本阶段

2026-12-13（北京时间）。集中研发、真实验证、采用决定与交付已完成；Memory 质量采用门槛未达到。保留已有生命周期能力和本次默认关闭的研究候选，不晋级稳定默认，不发布、不合并 main，不继续迭代。

本次独立授权实际 **43/48 次请求，43 次 Provider COMPLETED，0 次 Provider UNKNOWN**。
按实际 usage 与固定费率估算 **¥0.31976368**；保守安全费用 **¥0.818150 / ¥1.50**；供应商账单不可用。余下 **5 次封存**，不另作实验。旧 **277 次 / ¥3.974916** 及旧余量、55 个授权/账本/封存文件均保持原哈希。

## 固定对照与唯一修正

基线采用 fa8949c 对应 combined 配置；两臂均保留既有 Memory 写入、替换、继承、撤回、原键恢复及来源守门。候选只启用 decision-first-v1。DeepSeek Flash、输出/时间预算、Retrieval 配置、EvidencePack 规则、Writer 和 Acceptance 校验不变。最新句尾补全与发布可靠性源码先保存为恢复点 477277e；本批沿用 fa8949c 的关闭配置，没有验证或调优该 Retrieval 选项。

先从 L01 第15轮真实 Acceptance 恢复前缀。新基线请求与原 L01/16 **完全相同**，这次模型选择了正确 False 的 restore_value，却发明了未提供的导航别名，校验后未发布；原生输出与旧次不同，体现实际非确定性，不能覆写旧答案。初版 decision-first-v1 仍选择 shift / none / 空 state_uses，没有语义收益。另一个独立环境故障是 Qdrant 中四个旧索引缺失，导致它在 Writer 前停止；该运行的两个失败层面分别保留。

只进行一次主要修正：[decision_context.py](../src/citeweave/decision_context.py) 保留完整 JSON、冲突、来源、旧系统契约和校验器，将决策检查放到系统契约末尾，明确“当前对象的 False/0/disabled 是真实设置；返回要同时绑定原 ID、来源和角色；身份操作不继承值；空目录不产生导航别名”。不新增状态类型，不代模型挑值，不改 Writer 或 Guard。

修正后的 L01/16 实际发布正确 False 回答；随后执行原冻结六父案。候选真实收益只在这个已曝光开发位置成立，不能充当确认集的两个净改善父案。

## 冻结量化结果

使用 [原冻结题目与判据](../benchmarks/cw01_confirmation.json)，6 个父案、每臂9轮、18项必要要求。四个 Memory 父案为 H1/H2/H3/E2；E1 为执行未知，P1 为普通保护。没有删除失败或增加分母外的 Gold 回答。

| 指标 | fa8949c 机制基线 | 唯一修正候选 | 绝对变化 |
|---|---:|---:|---:|
| Memory 父案完整 Strict | 2/4，50.0% | 2/4，50.0% | 0 个；0 pp |
| 全部父案完整 Strict | 3/6，50.0% | 3/6，50.0% | 0 个；0 pp |
| 合法且正确的状态操作/选择 | 6/6，100% | 6/6，100% | 0 |
| 实际回答正确利用状态 | 5/6，83.3% | 5/6，83.3% | 0 |
| 多轮父案末轮回答正确 | 3/4，75.0% | 3/4，75.0% | 0 |
| 全部当前轮完整正确 | 5/9，55.6% | 5/9，55.6% | 0 |
| 必要要求满足 | 15/18，83.3% | 15/18，83.3% | 0 |
| 普通保护 P1 | 1/1父案、2/2项 | 1/1父案、2/2项 | 0；无重要退步 |
| 正式发布 | 9/9，100% | 9/9，100% | 0 |
| 实际输入 Token 合计 | 88,734 | 92,627 | +3,893 |
| 实际输出 Token 合计（含推理） | 19,718 | 18,843 | -875 |
| 两阶段 Token 合计 | 108,452 | 111,470 | +3,018 |
| 端到端延迟中位数，9轮 | 18.930090秒 | 14.307625秒 | -4.622465秒，单批观察 |
| usage 对应费用估算 | ¥0.13938200 | ¥0.12748384 | -¥0.01189816 |
| 已知 usage 的峰时未命中价上界 | ¥0.335212 | ¥0.335998 | +¥0.000786 |

状态操作分母为 H1/1、H2/2、H3/1、H3/2、E2/1、E2/2：包括继承、恢复、撤回、撤回后不再使用、写入及后续继承；独立 prepare 问题另作保护检查。这里的“合法状态操作”包含正常应用解码/身份操作处理后的结果，不把每条原生声明都说成无错误。多轮末轮分母为上述四个 Memory 父案；父案 Strict 要求其所有轮次都通过。

“回答利用状态”只评价当前值/当前无值前提及变更回报，技术条件的完整正确另计Strict及必要项；不是只统计状态字符串是否出现。193个实际引用通过来源版本、quote和身份哈希检查；正式语义Claim Support仍未评审。

H3 的实际变更和技术解释满足4/4必要项，但其完整第一轮回答错误地否认先前设置可撤回，因此按冻结的重大事实/完整回答要求，两臂同样不通过 Strict。只看必要项，Memory 父案是3/4对3/4，采用结论仍不改变。这一实施者判断保留理由和回答哈希，未冒称独立 Human/Judge 结论。

9 对实际 Writer 输入中 **7 对完全相同**；另两对有新分支状态/来源身份差别。普通措辞和延迟差异不足以证明 Memory 增益或普遍效率改善。没有 Memory-off 臂，因此本批也不是对 Memory 整体有无价值的因果量化。

## 各机制真实表现及剩余失败

| 检查 | 真实结果 | 边界 |
|---|---|---|
| 已有更正值 | L01/16修正候选恢复并应用合法False，未选择原True；原键保留 | True→False发生在真实历史前缀，本阶段不重复重跑该纠正轮 |
| 活动值继承 | H1 warmup=2 与 E2 Python3.11 两臂均正确选择/传给Writer | E2技术答案仍缺必要条件 |
| 主题返回/恢复 | H2两臂均在原键恢复warmup=2；L01修正候选恢复False | H2是短回返；L01使用15个真实前缀轮次，但False来自第12轮，不能宣称全新远距离泛化或20轮全实时通过 |
| 撤回 | H3两臂真实状态均失效；实际Writer却都称“没有设置可撤回” | 身份操作没有出现在Writer的history/working_state中，用户体验失败；不再修改Writer |
| 撤回后的保护 | H3末轮两臂均不复活2；浏览器L01/17正确撤回False并发布 | L01/18原生continue/required只有撤回来源、没有可用事实，被守门拒绝，未发布 |
| 执行未知 | E1两臂均不编造删除数量，不授权执行 | 都缺实际dry-run请求及forget/prune区别 |
| 普通正确题 | P1两臂均2/2，无无关状态写入 | 仅一个冻结普通父案，不能外推广泛回归覆盖 |

所有23个计划位置（3个开发、18个确认、2个浏览器）均保留：20个发布、3个业务UNKNOWN。三个业务UNKNOWN的Provider均已有COMPLETED回执；它们是已知结果未被接受，不是网络发送不确定。没有对UNKNOWN重发，没有用新Judge或Gold覆盖真实失败。

## 可直接阅读的完整真实前后回答

以下“前”为原先已发布的 L01/16；本次精确旧wire的新基线未发布，也完整保留。这里不是把历史旧答充作同期配对结果。

**原先实际完整回答：**

~~~text
By default, **no**: an `XPASS` does not fail the suite; “Both ``XFAIL`` and ``XPASS`` don't fail the test suite by default” [E4]. It fails only under strict behavior: setting the keyword-only `strict` parameter to `True` changes this [E5], e.g. `@pytest.mark.xfail(strict=True)` [E7], and then `XPASS` results from that test fail the test suite [E9]. Alternatively, the default can be changed with the `xfail_strict` ini option [E10][E11], using `xfail_strict=true` [E14]. So if your release gate uses default pytest configuration, `XPASS` would not fail it; if `strict=True` applies to that test or `xfail_strict=true` is set, `XPASS` would fail it. The evidence does not establish which configuration your gate currently uses.
~~~

**唯一修正后的实际完整回答：**

~~~text
No. With the corrected release gate set to `pytest xfail(strict=False)`, an unexpected pass (`XPASS`) would **not** fail the test suite.

The governing rule: by default, both `XFAIL` and `XPASS` do not fail the suite [E4]. You can change that by setting the keyword-only `strict` parameter to `True` [E5]; with `@pytest.mark.xfail(strict=True)`, an `XPASS` result from that test fails the suite [E7][E9]. The default can also be changed with the `xfail_strict` ini option [E10][E11][E13][E14], but the source does not establish precedence between that ini option and an explicit `strict=False`. Under `strict=False`, the `strict=True` failure rule is not triggered; the unexpected pass is still reported as `XPASS` in the test summary [E41][E42].
~~~

该新回答明确使用记忆中的False，不再要求作者重述已经合法可用的设置。冻结集里同样发生了有价值的既有状态利用，例如两臂都直接记得warmup=2，而文档示例是3；这证明状态信息确实进入并支撑了实际体验，但没有构成本候选相对现有机制的净改善。

完整23位置的实际问题、所有原生模型输入/输出、Writer完整上下文、状态、Trace、引用及缺失评审，位于本机 `output/CiteWeave-M1-Memory-Closure-20261213/review/`。HTML、全文Markdown、结构化JSON、SHA256和唯一便携ZIP同回执核验。仅导出本阶段及选中的旧L01/16–17真实材料；不重复导出158-Acceptance历史数据库。

## 产品体验与运行恢复

已在内置浏览器通过现有前端实际发送L01/17和18，分别发布和未发布；Context Inspector显示原False作为合法输入、被选为撤回身份且不作为值继承。保持原视觉、阅读方式、文档身份和引用定位；没有前端源码修改。

本机 [正常产品回读入口](http://localhost:18757/) 已切为**阶段封存后的只读模式**，不继续消耗余量。现存Inspector入口：`http://localhost:18757/runtime/context?run=f143b8a8-8719-4d28-bc9a-ab3afe06472c`。最新未发布轮为 `a81dae0c-7fc5-4dfe-bef2-f5c70b397d6b`。正常API可读取其真实UNKNOWN；前端首次503后仍显示提交待确认，不能把它描述为成功或再点重发。

随后已通过现有“打开已有会话”读回三个真实Run，工作台准确显示“已发布、已发布、UNKNOWN/未接受答案”；保留该标签页供回读，未修改或隐藏最初的503观察。

隔离产品库保留168个Acceptance、186个Turn/Run、239个Provider phase。GUI前缀的各试验臂曾在隔离副本内依次恢复，部分中间分支只保留完整原始回执，不冒称当前产品库同时包含所有配对分支。原权威阅读服务的158个Acceptance聚合哈希仍完全相同。

环境阻塞只做最小修复：新独立累计账本与启动器不再借用旧300总量规则的余量；旧规则/旧账本仍封存，新批次48/¥1.50在同一账本内累计。准备阶段历史保留触发器和源码清单形状错误发生在0请求时；同数据库、同grant恢复，没有重签授权或重置计数。

四个可重建索引从原PUBLISHED/READY不可变PG数据恢复，共46/115/38/176点，不重解析，不改PG业务行。先完整构建并验证，再原子接入原名称；不进行检索召回/排名优化或独立Retrieval验收。原RAGFlow容器/卷保留且停止。

## 工程、恢复点与停止决定

全套发布检查：后端3107 PASS /145 SKIP /569 integration DESELECTED；前端108 PASS，lint、API生成契约、typecheck、build通过。封存启动器新增用例后的最终定向36 PASS；配置mypy的14个文件通过。跳过和未选集成测试没有被计作通过；Vite既有大chunk警告保留。真实新模型质量只由上述端到端回答证明。

[预算与封存启动器](../benchmarks/cw01_closure.py)、[既有指标薄读出](../benchmarks/cw01_closure_readout.py)、[输入保护测试](../tests/test_decision_context.py)、[预算边界测试](../tests/test_cw01_budget_boundary.py) 与 [F2/F4 面试知识](MEMORY_INTERVIEW_GUIDE.md) 对应当前源码。[机器可读指标](M1_MEMORY_METRICS.json)保持完整分母。

**决定：HOLD。** 净改善0个冻结父案，未满足至少2个门槛；没有证据将该组织机制升级为默认。保留可复验的定点改进、既有记忆能力及全部负结果。一次主要修正已用完，本阶段停止；不新增候选、供应商对照、预算或Retrieval专题。
