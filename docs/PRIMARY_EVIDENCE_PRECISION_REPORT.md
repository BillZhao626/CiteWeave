# Primary Gold Evidence Precision Closure — 2026-10-16

**ENGINEERING_COMPLETE / HUMAN_REVIEW_PENDING / RETRIEVAL_BASELINE_BLOCKED。** 源侧33题精确候选已交付，整体产品检索基线判断为 **BLOCKED**，原因是现有原生解析器实际拒绝3份固定RFC。本轮没有作Human Gold正式认证，也没有认证产品检索质量。

交付目录：`.runtime/evaluation/recovery-20261015/precision-20261016/v6-r2/`。人工入口为其中 `PRIMARY_DOMAIN_DATASET_VNEXT/HUMAN_REVIEW_PACK_VNEXT/human-checklist.html`，旁有精简Markdown/JSON、完整同批次Markdown/JSON、空白决定表、hash manifest及便携ZIP。审核对象恰为33题，每题展示原问题、最少必答、原文证据、AI建议和待人工确认事项。全部实际答案、检索/生成上下文、工具轨迹和人工评估仍缺失，明确NOT_RUN，不拿Gold替代实际输出。

| 项目 | 结果 |
| --- | --- |
| 精确Gold修订 | 33/33题；17题修订必要方面边界，另16题必要结论不变 |
| 原整页引用 | 74/74逐处追溯保留；69处细化必要证据，5处仅保留阅读上下文/可选说明 |
| 新主要相关性标注 | 133次精确范围引用、110独立范围；整页主要标注0 |
| 必要方面 | 原99项→96项；96/96绑定支持组，保留AND/OR契约 |
| 长度 | 以110独立范围的Unicode codepoint计：49–899，中位249.5，P90=502，总31707；原始完整长度列表在precision-summary.json |
| 长度分布 | 1–100：10；101–250：45；251–500：43；501–1000：12 |
| 定位 | 110独立范围固定PDF物理出现核验通过，无法定位0；语义与最小充分性仍待人审 |
| 可执行分类 | 普通单轮24、多轮上下文4、Agent工具4、来源/版本治理1；身份和总数保留 |
| 报告范围 | 主答案质量32；来源/版本治理1单列。Scope manifest v2与实际聚合过滤隔离该均分/分母 |
| 原生映射 | 5份PDF/64独立范围离线投影通过；3份RFC/46范围因原生解析失败BLOCKED。按case计17可离线投影、16阻塞 |
| 真实结果 | 实际运行0、正式Human审批导入0、Provider0、Judge0、独立Test读取0 |

PTO题现将应用数据85ms、Initial/Handshake理论60ms和握手确认后的实际密钥/恢复状态分开；删除题外退避强制项，并引用已在语料中的RFC9001丢密钥条款。缓存must-understand题保留有条件SHOULD与未知指令处理，将隐私说明降为可选。版本治理题保留RFC9114原文RFC0793引用及RFC9293取代关系，单独报告。

其余定向修订涉及：HEAD中间方转发规则、push具体错误码、SETTINGS greasing细节、未终止流控状态、超流限错误码、路径挑战随机性、部署性能免责声明、持续拥塞后的窗口动作、PTO探测数量、握手认证设计理由/失败拒绝、TCP主动被动OPEN记账、缓存额外指令、MQTT配额上限及存储边界。题外内容保留为可选，不增加硬评分义务。未重新语义审计原182题；其完整case/policy、所有材料及旧运行历史保持不变。

6个案例有明确提醒供Human判断：PTO实际空间状态、must-understand规范强度、来源版本治理、未给运行数据的1ms保证、NAT重绑定与主动迁移区别、QoS2与业务事务提交边界。这些不是已批准结论。其余27题也需确认最小充分性、前提、主体、否定、规范强度、例外及版本；AI物理定位不能替代语义审核。

原生产品映射检查实际调用现有 `parse_structural_pdf`、`bind_span` 与 `EvidenceResolver`，不启动服务。RFC9000/9001/9002均返回 `unsupported_glyph_to_codepoint_mapping`，失败记录保留。其余5份PDF使用明确的空白/排印连字投影后，每个原生字面范围均能解析到离线EvidenceSpan。生产模式的durable-READY检查拒绝全部离线快照。实际DocumentVersion、PG持久canonical/Chunk、Qdrant集合及embedding/config/payload身份全部待真实摄取和索引恢复后核验。原生parser/canonical与源侧parser/canonical不可混用；同页、近似文字或错版本不算命中。

原生预检报告保留实际先行候选的 `input_dataset_sha256`（`6d637169ead43181fbef9282e1dd2d29d6ae404c3050e8ac942dc21a21f34d3f`），未伪装成最终候选上的新执行。最终构建对全部110个原范围的结构、版本、offset及hash逐一完全一致核对后重新绑定该物理预检证据；语义调整和来源顺序变化不被当作新的模型或检索测量。

原问题、多轮前缀、family、split均未改变。32题模型输入逐字段不变；仅PTO题的未来来源scope追加既有RFC9001以覆盖必要生命周期条款。未向模型输入加入Gold/参考答案/offset/必要方面。生产RAG/Agent、检索排序、默认配置、迁移和索引均未更改。

完整版本差异在审核包 `version-diff.json`，逐题保存原始完整case/Gold/74范围、新候选和新旧hash。v5交付目录155个文件逐字节复核一致；其他182题逐case哈希一致。保留所有原构建、原解析器输出、失败的长路径导出、早期测试失败和离线映射失败。该保全声明只覆盖列出的文件和对象，不扩大为全历史数据审计。

固定标识：

| 对象 | SHA256 |
| --- | --- |
| v5 combined基线 | 508ef4e1e7e19202e5925be52a2e284d477ac4bb2506bbba55399e3f10e2404f |
| v6 combined候选 | 305045508759a8fbf81da63179cad668331cca1f1d22883b06cd7f4f18505b8c |
| primary v2候选 | cca87ec7f44a1eeb4db8bbabce61214a4a0867dc92ef528e14cb38e7d095d71c |
| 33题版本差异 | 244acb9ad47d2dfe9cc2d67abb859e2cf01f79f4f7cf2628f8dde7d3ee5e739f |
| 审核ZIP | 669fd19323f264c6c65d6495d4e90697b29586a01fbdbc25835d83db51dfee3d |
| review manifest文件 | 696506555200f57aac9ec85a849da2bc5893533473b135cd4d53d9f9e0885b6c |

工程代码提交 `7886eccc1090cc08e314eb513b997dee2dab5f21`，便携路径保护修复 `d956bbde138051c583715dccefa69cb0d0de50aa`。本地提交，无推送/PR/Tag/Release。

验证：九项配置门禁通过，后端1474 PASS / 494 DESELECTED（492服务集成及2个保护内容读取测试），前端74 PASS；最终重点114 PASS。110个PDF范围、33题Core输入、原目录及解压后33题/34本地链接均通过；102个构建文件重复生成逐字节相同，其中49个审核文件、46个哈希成员。两条现有依赖弃用告警保留，未运行数据库集成或产品真实检索；合成标签测试不代表模型质量。完整凭据在短目录的gates-final、verify-r2、browser-r2、portable-browser-r2、determinism-r2.json及final-integrity-r2.json。

第二份真实评测Prompt的剩余门禁详见 [PRIMARY_RETRIEVAL_BASELINE_READINESS.md](PRIMARY_RETRIEVAL_BASELINE_READINESS.md)：先解决3份RFC的原生解析、对选定子集做实际Human审核、核验自有READY/PUBLISHED版本与Chunk/Qdrant身份，再冻结确切模型/工具/Prompt/输入与有限执行授权。独立Test继续未开封；不沿用旧付费余额或自动重启。
