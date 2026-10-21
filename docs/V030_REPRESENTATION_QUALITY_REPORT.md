# 实际上下文表示对照：拒绝晋级

2026-10-21。同一 Goal、预算、Gold、历史 Run 和发布门槛。Champion 保持
nav-v7 / relevance-v10 / strict-v1 / answer-semantic-v1；没有安装本次候选。

本次检验一个有界假设：模型输入中的逐 PDF 行 JSON 可能破坏条件与角色理解。
候选仅将实际已选完整单元表示为可逆的 labels/lengths/text 分组。完整原文、
顺序、来源版本和 Evidence 身份不变，没有加入 Gold、未见证据、Claim 计划、
新 Prompt 或文本修订。六份实际上下文完整往返及36项拒绝/回退控制通过。

冻结 d30a4fd 后进行六组、十二次新生成，全部 Provider COMPLETED，原输出保留。
每位置一次生成，没有重试、Judge、Agent 或新的产品 Run；这是固定实际上下文
的生成对照，不是重新执行 Interpreter、检索或完整多轮任务。产品用户可见答案
为 NOT_AVAILABLE，不能把这些输出拼入历史产品答案或完整33题成绩。

|审核范围|原表示|分组候选|
|---|---|---|
|四个最终请求轮：TCP、GOAWAY、认证、cache|1 PASS / 3 PARTIAL|1 PASS / 3 PARTIAL|
|上述11个必要方面|8 PASS / 3 PARTIAL|8 PASS / 3 PARTIAL|
|两个 QUIC 前缀保护位置|2 PASS|1 FAIL / 1 PARTIAL|

以上均为非盲 AI_PROVISIONAL。前缀有独立的审核方面，不冒充完整任务 Gold。
所有73条实际非空输出行逐一核对真正绑定的原文；来源中别处存在的规则、同一
答案其他行的引用和未绑定的可见内容，都不能给当前 Claim 补证。无引用的关键
主张仍保留在分母中。逐行支持评价是复合行代理，不是正式关键结论支持率。

TCP 两臂仍遗漏已见的至少一字节新数据（如有）或重传的探测机制；GOAWAY 两臂仍未明确完成
stream12 的应用判断，不能复制早先运行的错误文字归给这次新答案。认证主体
结论保留。cache 两臂都能直接给出 no-store 的条件结论，但当前上下文缺少
未知扩展规则，两臂都没有补全；不能用更早的拒答作为这次新基线制造收益。

候选 QUIC 明确把服务端发起的双向流写成“类型3”，构成新的核心事实错误。
另一个 QUIC 前缀的方向结论虽然正确，其引用没有包含完整 initiator→peer
原文。GOAWAY 候选多次只绑定了规范句的片段：有的缺少“will not”后的尾句，
有的把丢连接/在途丢失段绑定到低编号流处理状态，还有的 OR 条件漏引下一行。
认证候选新增关键结论缺引。Schema/引用身份通过不代表语义支持通过。

两臂实际总 Token 为16481与15514；产品缓存费率估算为0.00985818与0.01593276
CNY，保守峰值费率乘实际 Token 的上界为0.045802与0.043406 CNY，均非账单。
六次生成延迟合计为21.274与21.589秒，不能推为产品端到端延迟或稳定性提升。
十二份保留 SSE 的 text/stop/usage/DONE 均核验；完整原始 HTTP 尾部不可用，
四份 gzip EOF 未观察到，不能把截获前缀冒充完整响应体。

决策：REJECT / CLOSE。没有最终请求质量收益，并有关键正例退化；不进入产品、
不新增表示/Prompt 变体、不重新跑未稳定候选的两遍33题。责任仍包括必要证据
在选择中丢失、生成对已见规范的应用和 Claim 引用绑定、Interpreter 来源契约。
本次实验没有修复这些错误。TCP 原真实超时与本地未复现差异保持，原因未证实。

审计27累计219 logical / 546 generation / 90 Judge / 606 COMPLETED /
30 KNOWN_NOT_SENT，48/48 Agent pilot 已耗尽；保留额47.650744 CNY，不是发票。
原实验及本次十二份实际请求、输出、SSE、成本和逐行审核均保存在忽略目录
`lossless-unit-generation24/`。Human 仍为 HUMAN_PENDING，Independent Test
NOT_RUN，当前完整产品验收和正式发布均 NO_GO。
