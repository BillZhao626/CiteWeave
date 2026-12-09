# 历史组件轮 source28：有界证据修复收口（2026-10-21）

> 本文只记录 source28 第一轮本地组件结果；后续 Owner 授权的 anchor8 最终轮已完成并关闭，以 CURRENT HANDOFF 为准。下文“本轮没有生成新最终答案”和原限额仅适用于 source28。

**本轮尚无真实质量净收益。Champion 保留，source-layout-v1 候选拒绝并关闭，默认关闭；Goal ACTIVE，发布 NO_GO。**

本轮没有生成新最终答案，不能报告完整任务 PASS、必要方面或 Claim Support 提升。既有33题开发预审、历史 Run、Gold、Owner 决议均未更新；正式 Human 仍为 HUMAN_PENDING，Independent Test 为 NOT_RUN。

本文和新增附录中的评审建议均为 AI_PROVISIONAL，不产生正式人工 PASS。本地 Pack 的 prompt_json 未发送给生成模型，不能冒充实际已发送的生成上下文。

## 实际查清和验证的内容

MQTT 配额规则的版式根因已确定：同一物理 PDF 第104页中，列表标记与续行正文的左边距比较导致断行；冒号谓语又没有跟随完整列表。不是跨页问题。用不可变25原子、真实字符映射、原始 quote/offset/几何建立了最小反例。组合修复只读取实际正文列并闭合相邻冒号列表，保留引用身份、来源顺序与所有旧限额，不读题目、Gold 或协议关键词。这证明了必要上下文损失，尚未证明它单独造成或能够修复原答案的条件反转。

完整 Pack 对照使用3个既有实际问题、各自真实 Scope 和 Interpreter 路线，每题两臂；重新执行本地检索、BGE、tokenizer、Pack 和完整来源定位校验。它是 **LOCAL_FIXED_ROUTE_PACK_CONTROL_NOT_E2E**，没有重用或拼接答案。

|位置|现基线|source-layout-v1|判断|
|---|---|---|---|
|MQTT 配额|完整规则的4个保护原子仅见2个|4个全部进入Pack|必要证据改善；未生成新答案|
|MQTT 消息/会话过期|4组保护规则全部在Pack，9/9原子|仅2组完整，6/9原子|丢失完整 MUST discard 及连接开放期间规则，拒绝候选|
|H3 Content-Length 正例|绑定超时，无完整Pack|完成，13条原有引用原子均在Pack|缺少配对基线，不能宣称恢复或性能收益|

三题两臂当前实际 recall 完全相同（H3使用失败前保留的三路线）。配额和过期基线的最终 prompt_json 均与相应历史位置一致。与历史比较则确有 BM25 细微分数、部分命中及排序差异，原 `false` 保留，不能抹去或冒充逐字历史重放。上述分母是**组件保护原子/规则组**，不是正式必要方面或答案支持率。

过期规则在两臂均为同一完整 unit、同一真实 Anchor，均通过 child pool、unit pool 和65-token校验。Q3内BGE名次由2变3，全局interleave位置由6变8；候选前6项已占满6个不同 Anchor，最终以 `unique_anchor_count_limit` 未选入 Pack。责任归 EvidencePack 选择与来源完整单元的协同，不能归为来源未下载、原文不存在或模型误解。已关闭的池排序、配额和公平性候选不复活；不扩大六个 Anchor 或任何 Token 上限。

共6臂：5次完整检索、1次失败；104次本地 HTTP（含18次BGE）均返回200。失败发生在原绑定预算剩余46ms后的选择阶段，原子读取实测1578ms。这只确定本次失败边界；更深原因未证实，尤其不是历史 TCP 超时根因。无重试、扩限或性能修复声明。

## 仍未解决的质量问题

- **Interpreter：** 真实 TCP 反例中事实目录为空，模型仍把历史审计提问生成历史 constraint；原校验正确拒绝。history26 后续两侧均成功的样本不能证明这一错误恢复。已准备小型事实身份与状态动作分离设计，沿用完整可信 catalogue 及原来源、Scope、Head、return、partial correction 校验；状态为 NOT_IMPLEMENTED / NOT_E2E。
- **Cache：** 已精确重放5条实际路线。基线Q1/Q3目标 child 进入池后在20-unit池丢失，基线Q2及候选Q1/Q2分别在 child RRF/interleave 截断处丢失。不同位置分别保留归因，没有新修复或答案收益。
- **生成：** GOAWAY OR例外、TCP机制遗漏、QUIC主体/方向及过度拒答仍有实际失败。既有 Flash/Pro、Claim Planning、Lossless、Prompt和历史输入候选结论保留，不以本轮版式诊断推翻；不派新类似变体。
- **3GPP：** RAN1附件40个定位成果保留；TS38.212 Type3/Unicode 映射仍未解决。没有扩大资料、外发正文或新增跨领域付费运行。

## 审核、验证与下一步

已整理 **8组争议主题、10份真实快照（7产品执行、3冻结上下文生成对照）**，含实际问题、答案、必要方面、73条去重绑定摘录及明确裁决点。99次绑定摘录在实际发送上下文中的存在性核验通过，这不等于 Claim Support；人工决定表8行全部空白，不能作为正式成绩导入。

本轮新增付费、Provider、产品 Run、生成、Interpreter、Agent、Judge 均为0。仍沿用 audit29：233逻辑任务、580生成额度、90 Judge、48/48 pilot、50.248653元保守预留（不是账单）；200元总预算与原期限不变，额外Pro8次授权已用完。

候选源码6991c85默认关闭。完整工程检查全部通过（1981后端、74前端，495项既有排除、2个既有警告），这是工程证据，不是答案质量证据。全部六臂及失败原状保存；受控 UUID 数据库和3索引已精确清理，原卷、历史资产无删除。阶段结束仅关闭自身模型和root2服务：41容器均停止、27卷保留，Desktop保留运行；下次使用前重新证明资源身份。

确定性回归同时含原创合成布局和真实原文反例；合成用例不代表产品任务成功。本轮工程门禁未运行被排除的集成组及两个既有历史 Holdout 标签读取测试，没有持久模式变更；本地完整 Pack 验证不替代真实业务 Run、生成和端到端验收。

下一项最高价值工作是对现有可信状态的最小身份选择接口做安全影子核验，并利用这8组实际材料校准质量边界；只有出现新的可证伪最终答案收益假设，才预注册下一次有限真实对照。当前没有可晋级的单一候选，不执行两遍全33题。正式 GO 仍缺运行门槛、真实语义质量通过、正式 Human 和独立 Test 证据，不能代签或绕过。

本地权威记录位于 `.runtime/evaluation/release-quality-20261017/`：`source-list28-outcome.json`、`source-list28-control-preparation/execution/`、`pool-cut27-local-r2/`、`native-list28-diagnostic-r2/`、`list-boundary28-production-r3/`、`owner-focus28-preparation/`、`interpreter-authority28-preparation/`。原始几何、数据库与完整 HTTP 证据只保留在本地权威记录；轻量交付不冒称包含这些数据。
