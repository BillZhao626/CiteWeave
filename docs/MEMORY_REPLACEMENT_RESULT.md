# Memory 原项替换：实际成功、确认失败与保留决定

2026-12-12，独立分支 `codex/memory-replacement-20261212`，机制提交 `2d25f9a`。
原默认、Evidence 候选、产品视觉与数据库语义不变；Goal 继续未完成。

原 S05 已有一条从空会话开始的真实成功链路：写入活动 True 配置，模型发出
原生 `replace`，同 key 的旧 True 被 superseded、新 False 发布；浏览器第三轮
实际使用新 False 项及其介绍来源，正确回答 XPASS 不使套件失败。
没有预置未来状态或用回放替代这些模型调用。

| 父案 | 执行分母 | 必要方面 | Strict 父案 | 发布 |
|---|---:|---:|---:|---:|
| MR01：原 S05，曝光开发 | 3轮 | 6/6 | 1/1 | 3/3 |
| MR02：冻结中英双语新题 | 2轮 | 2/4 | 0/1 | 1/2 |
| 全体，父案为统计单位 | 2父案、5轮 | 8/10 | 1/2 | 4/5 |

沿用旧 S05 原冻结三条标准，历史1/3→本次3/3，父案0/1→1/1。旧评分不改写；
这是曝光开发恢复证据，不是新同期 A/B。模型采样、精确本地 tokenizer 与拒答协议
的共同控制差异限制因果外推。新题 MR02 没有完整正向确认。评分者是实施助手，
身份开放，并非独立盲审。原20轮长会话仍未通过，不能由这条三轮成功替代。

## 机制与最早失败点

[实现](../src/citeweave/state_replacements.py) 仅增加默认关闭的版本化操作：已有活动
ID、当前纠正原话、新设置原话。它提出原有撤回、同 key 写入和当前来源事实，
全部再走原校验与 Acceptance。无 replace 的旧 wire 原样通过旧解码器；捕获的
完整 S05 旧模型请求字节不变，原坏输出在新旧配置下仍同样拒绝。
[ADR 与实际参考](ADR_GROUNDED_STATE_REPLACEMENT.md)。

MR01 第二轮实际原生输出只有 replace、空 facts/put/corrections，不是应用删掉了
重复项。新项 `8b25db37-24dc-5369-b9d3-1a3fc73ad26f` 保留首次实际 key；介绍来源
是第二轮 Acceptance `c1247cf1-1a27-4928-bf23-286dfc7333e2`。第三轮明确使用它；
答案、状态、head 一致为 `a88380b0-675d-433b-8d72-e50a8b00b0fd`。

MR02 中文首写成功。英语纠正也发出 replace，却同时声明继承被替换的旧 True
事实。最早失败为 `interpretation_state_actions_withdrawn_binding`，发生在检索之前，
Writer 没有执行。来源可达且已选中，问题不是缺文档或错 scope。没有发布 False
状态或答案；旧 head 不变，不算成功纠正。两个原生 replace 中只有一个获实际接受。

不删旧事实、不放宽 guard、不重发原请求，也不在新题上继续调提示。MR02 业务
Run 为 UNKNOWN，但唯一外部阶段明确 COMPLETED、有 usage：这是已知模型回复
未获产品接受，不能称为未知外部扣费。此次失败与 S05 的真实成功分别保留。

## 正常产品、来源与费用

MR01 前两轮经正常认证 API；第三轮由 Playwright 读取两轮真实 Run，连接同一
会话及它自己的实际 head 后发送一次。正常 UI 的答案、Context Inspector、
Working State、当前证据和一致发布身份均核对。三轮 Context 均为
`VERIFIED_LOCAL_RECEIPT`；第三轮只使用新 False，旧 True 仅为未选近期历史。
已发布答案的32个引用重新从许可 PDF 解析，版本、哈希、偏移和字符框吻合；
物理有效性不等于通用语义支持率，答案方面按冻结标准另评。

126份真实 Acceptance 已封存并按 hash 恢复。18751现为实际结果只读浏览器；
真实浏览器发送发生在封存前。无产品发布、main合并、schema或前端变化。

本批9/10请求、安全费用 **CNY0.137642/0.80**，9个外部阶段全 COMPLETED。
因确认失败停止，留下1次未用额度。共享49/50请求、0.727576/1.50；累计199次、
2.747546/10。旧 hold 和历史预留不变，均非账单发票。授权只创建一次命名批次，
不能换目录重复获得10次额度。

机制代码非集成检查3040通过、145跳过、559未选；真实PG/runtime定向12通过。
后加只读采集和预算防重入口另作实际读取、lint与定向验证。前端源码、迁移无变化，
沿用相同源码的前端 lint/typecheck/build 证据。这些检查不替代回答质量。

**决定：独立保留 Memory 原项替换研发候选，不设默认，不宣布 Memory closure。**
活动项纠正已补上一个真实缺口；双语确认、实际撤回和20轮完整通过仍缺证据。
Evidence 的独立收益与可靠性损失按原报告保留，不组合晋级。

复算不派发模型请求：

```powershell
python -m benchmarks.memory_replacement_readout --root .runtime/memory-replacement-live-20261212 --corpus .runtime/evidence-corpus-20261212 --assessment .runtime/memory-replacement-readout-20261212/assessments.json --out .runtime/memory-replacement-readout-20261212
```

同目录 `readout.md` 为逐字真实问答；`readout.json` 保留原生操作、上下文、状态/
答案绑定哈希、旧评分、来源检查和完整分母。没有评分文件时只生成模板。

后续状态用途契约修复及新确认结果见 [同一ADR](ADR_GROUNDED_STATE_REPLACEMENT.md)：
原MR02仍失败，不重新评分；新的独立表达三轮与普通题实际通过。原项身份引用
不再与事实继承共用声明通道。新模式显式启用，旧S05接口与默认继续保留。
