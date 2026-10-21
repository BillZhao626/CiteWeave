# 历史审计字段隔离：真实多轮对照与关闭决定

2026-10-21；AI_PROVISIONAL_NONBLIND。候选 **REJECTED / CLOSED / default off**，保留 Champion。没有证明来源契约错误已被真实修复；本轮不启动完整33题、额外模型或 Agent 实验。

冻结 `e8faee3f463f037821ce9b6bdd224c42dea8b3d0`，441个产品/脚本/Prompt文件两侧执行后哈希不变。三道原有多轮任务，各侧全新执行全部历史；唯一配置差异是是否把审计用的 `sources[].original_question` 发送给 Interpreter。系统 Prompt、输出 Schema、来源/事实校验、Scope、生成 Prompt、检索及全部限额相同。完整历史仍保存在权威记录中。

两侧进程均真实 exit0；6个逻辑位置、17个实际Run、1个未派发后续轮、26个 Provider COMPLETE 全部保留。Provider完成不等于产品合法交付；2个实际Run为UNKNOWN，不是HTTP未知状态。无重试、Agent或Judge。

|答案质量维度|基线|候选|
|---|---|---|
|完整任务 PASS / PARTIAL / FAIL / UNSURE|0 / 2 / 1 / 0|0 / 2 / 1 / 0|
|必要方面 PASS / PARTIAL / FAIL / UNSURE，分母8|3 / 2 / 0 / 3|4 / 1 / 0 / 3|
|逻辑Runtime ACCEPTED / FAILED / UNKNOWN / BLOCKED，分母3|2 / 0 / 0 / 1|2 / 0 / 1 / 0|
|TCP最终内容|2方面完整、1方面部分|3方面完整；引用问题仍在|
|Cache最终内容|例外正确；未知扩展规则不完整|相同缺口；条件引用较完整|
|QUIC用户最终答案|NOT_RUN|NOT_AVAILABLE；原稿被拒绝|
|KEY实际复合行 完整支持/部分/不支持/缺引|11 / 3 / 0 / 3，共17|12 / 2 / 1 / 1，共16|
|已逐行评价的实际非空用户答案行|24/24|23/23|
|实际调用 / 产品成本估算CNY|12 / 0.08160392|14 / 0.10668768|
|实际Token按公开峰值价上界CNY|0.148338|0.179192|

完整任务同时检查前缀、最终方面及关键Claim支持；TCP候选的最终内容完整，不等于完整证据化任务PASS。KEY行是未校准的复合行代理，分母不等，不能比较百分比或代替正式关键结论支持率。缺引行未剔除。实际接受的引用逐个通过原始模型输入的label/version/quote及原稿到展示文本规范化核验，仍有语义支持缺口。所有正式人工成绩保持HUMAN_PENDING。

## 实际改善及不可归因边界

TCP候选明确补出了“定期发送至少一字节新数据（若有）或重传”，基线遗漏；两侧实际模型都看到了该规则。主结论、持续探测ACK、MUST保持、资源边界、首探测RTO及后续SHOULD指数增长均保留。资源边界只引“The behavior…”及尾句，缺前文主体；候选另有关键无引限制段。

本轮TCP基线本身已ACCEPTED，不能拿历史UNKNOWN构造恢复。三题首轮的整个模型请求逐字节相同，但三对模型回复都不同。TCP生成上下文分别37/36行，Cache38/35行，实际内容不同；后续路由、历史和Pack未固定。因此这项TCP内容改善是本轮实际观测，**不能归因于字段隔离单独有效，也未证明旧来源契约问题已恢复**。本轮没有事实/来源校验放宽。

Cache两侧正确保留“实现must-understand且理解并实现状态码要求时SHOULD忽略no-store”，并否定未知实现自行豁免。未知指令本身MUST忽略仍遗漏。基线该必要原文已召回到pool，明确被 `route_unit_pool_limit` 排除；候选只在scope_interleave可见，未进pool且无目标专属拒绝记录，精确子因NOT_AVAILABLE。二者均未发送该规则给最终生成模型，不把Gold补成所见。

QUIC候选T1本地发起的客户端type0/服务端type1角色正确，没有旧的角色倒置；但T2已完整看见最低位客户端0、次低位单向1，仍拒绝推导类型2。最终原稿先说6不能开，随后计算6可开，自相矛盾；全部使用裸E编号，被既有校验真实拒绝。原稿保留，用户最终答案为NOT_AVAILABLE，不能自动加括号制造成功。T3 Interpreter检索query还把当前单向误写为bidirectional，另记路由语义错误。

## 异常与Ownership

基线QUIC第二轮的新增阶段观测把本次边界定位为：atoms_route_units1954ms、累计binding2032ms，超过原2000ms；BGE阶段完成，Pack未创建。原文原子读取1822.641ms。**这只证明本次QUIC的超时边界，尚未证明深层原因；不等同旧TCP异常，也不证明BGE耗时或Pack性能致因。** 不提高限额、不派发救援重试。

生成遗漏、可推导条件误拒答、矛盾数字归Generation；已召回必要规则在pool/单位准入损失归Evidence选择；当前引用格式拒绝属于正确守门，不能把它当作需放宽的来源契约。旧Interpreter问题仍未证明恢复。本候选正式关闭，不继续同类字段/Prompt变体。

下一项最高价值工作是在既有冻结失败与保护正例上，把必要条件在pool到单位间丢失收敛为确定性最小反例，核对能否在原限额与来源身份不变的条件下通用修复；没有可证伪的最终质量收益假设前不启动新的付费对照。已见条件仍误用的模型能力缺口单列，未校准Judge不获重写权。

## 已完成的模型能力与产品范围边界

此前获准的8次Flash/Pro固定上下文对照已全部完成并封账：最终内容PASS由1/3至2/3、9方面由7完整2部分至8完整1部分；Pro修正GOAWAY的OR应用，但TCP两侧仍漏探测机制，QUIC前缀两侧仍失败，Pro认证正例有主体引用缺口。峰值Token成本约4.23倍；无模型晋级或追加授权推定。详见同目录 `V030_GENERATION_CAPABILITY_DIAGNOSTIC_REPORT.md`。Lossless Representation保持否证关闭。

3GPP未扩大资料或新增付费E2E：RAN1真实技术附件已完成可信导入/40条引用定位的工程验证；TS38.212仍因Type3缺Unicode映射失败。仅提取文本或猜测字形不能冒充可信导入。12题仍NOT_RUN，资料正文/公式/表格不随外发包。

审核沿用一份紧凑ZIP及内容寻址结构，所有实际问题、历史、用户答案、原始输出、实际模型上下文、必要绑定摘录、Gold/Owner边界及独立空白人工表保留；完整PDF/几何/PG/HTTP原wire及中间原始观察明确LOCAL_NOT_INCLUDED并绑定本地权威。26次保留SSE可重建文本/usage/stop/DONE；5次gzip EOF未观测，全体完整HTTP尾部NOT_AVAILABLE，不为补尾重发。

同一Grant封账audit29：233logical /580generation /90Judge /640COMPLETE /30历史KNOWN_NOT_SENT /48pilot；保守预留50.248653CNY，不是账单。原200CNY总授权及期限不变，Agent pilot48/48耗尽；此次8次额外模型绑定已用完。当前资源只读核验：自有DB0/index0、root2与model16运行、39个历史容器保持停止，41容器/27卷未改。未实施新清理。

当前 **NO_GO**。完整33最新合法交付仍30/33，语义质量/Claim支持未达门槛；Human0/HUMAN_PENDING、Independent Test NOT_RUN，均不代签。不执行发布、不以局部方面改善改变GO条件。
