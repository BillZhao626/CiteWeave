# Candidate B — Owner批准的受限产品合同

2026-10-12。Owner在338fa40验收后明确批准 **PRODUCT_SCOPE_APPROVED**。
本合同批准产品范围与本地RC准备，不是Human答案评分、实验默认或正式发布授权。
正式发布仍0.2.0；本地候选Python `0.3.0rc1`，前端/API/UI `0.3.0-rc.1`（同一预发布身份）。
最终构建/回归状态见[本地RC交付](V03_RC_FINALIZATION.md)。

| 能力 / RC状态 | 实际环境与已验证行为 | 适用边界 | 未证明性质 | 默认配置 | 对应回归入口 |
| --- | --- | --- | --- | --- | --- |
| 上传/摄取/READY/恢复：SCOPE_APPROVED | Windows、自有PG18.1/Qdrant1.16.3、原创文字PDF、真实E5/BGE；READY提交前不可读，失效attempt隔离，kill/restart恢复 | 支持profile、本地blob、有界lease/fence和有限重试 | OCR/任意PDF、长期多worker/broker中断、生产吞吐与零停机 | LocalBlobStore；原摄取profile和队列合同不变 | test_m1_endtoend、test_m2_lifecycle、test_structural_ingestion、test_runtime_reliability_postgres |
| Hybrid/BGE：SCOPE_APPROVED | 实际dense/BM25/Qdrant/RRF、BGE token身份与降级回归 | 原scope、版本与排名合同；Qdrant可重建 | 一般召回率、语义优势、p95/SLO；USGS原付费失败精确原因 | structural pool20、branch4、BGE单网关；本轮M1 group60仅独立测量 | test_structural_query_integration、test_structural_ingestion、test_query_admission |
| RAG/Pack/Citation：SCOPE_APPROVED | 真实检索+确定性Provider的API/UI旅程；授权不可变span、PDF逐字节与逐字符高亮、已接受final | 最终验证后显示；缺来源/降级须明确；引用quote合法和语义支持分别记录 | 本轮合成答案不等于新真实LLM质量；无全面语义认证 | 原answer prompt/profile；补齐false，A13/V2关闭 | test_m1_endtoend、test_provider_phase_fencing、test_product_inspection、test_conversation_evidence_postgres |
| 多轮状态/历史：SCOPE_APPROVED | 实际PG/API/React；head冲突、去重、澄清/纠正/拒答/UNKNOWN、回读 | 只投影已接受历史；当前授权Evidence不由旧历史代替 | 开放域连续研究质量、跨会话Memory、长期容量 | interpretation relevance-v1、refusal exact-v1；Runtime显式配置 | test_conversation_postgres、test_conversation_evidence_postgres、test_conversation_browser |
| 显式A0只读工具环：SCOPE_APPROVED | 历史真实原生FC的search/metadata/span→模型→严格final与API/UI回读；本轮无新付费 | 仅显式注入有界Runtime和当前scope，禁止业务副作用；A1不在承诺内 | 通用自主规划/多文档完成率、注入免疫 | 无Runtime返回503；不从环境余额自动授权调用 | test_agent_postgres、test_agent_api_postgres、test_agent_tools_postgres、test_a13_postgres |
| Agent权限/幂等/账本/Trace：SCOPE_APPROVED | 实际PG、worker-loss、ProviderPhase预留、DISPATCHED/UNKNOWN、原始wire与tool身份绑定 | 至少一次执行、幂等有效结果；不确定派发不重发 | 物理exactly-once、第三方撤销计费、全量可恢复保障 | 原账本、绝对deadline、有限tool/decision预算、默认实验关闭 | test_agent_postgres、test_a1_faults_postgres、test_conversation_provider_postgres、test_provider_phase_fencing |
| Evaluation Core：SCOPE_APPROVED | 冻结输入/ScoreRevision、版本hash/分母/缺失值、迁移与导出回归 | 工程平台，缺失不能PASS；正式标签须真实人员 | Human Gold/Judge校准、科学Benchmark认证、F1 | Human0，Judge未校准；不新增Core/评分语义 | test_evaluation_foundation_postgres、test_evaluation_e2_runtime_postgres、test_portable_review |
| Workspace：SCOPE_APPROVED | 认证真实API/React、历史六槽与空白表单、Trace/原文/重载 | 只读显示真实状态，计划NOT_RUN保留 | 独立人类审核尚未发生；静态展示不证明质量 | 无Provider调用，评审PENDING | test_evaluation_workspace_api、test_evaluation_core_browser历史专项；critical中的API/浏览器与offline组件回归 |

上述回归对应[固定492项清单](../contracts/release-critical.json)中的392项关键选择及已有专项。
本地重复入口区分342 owned、47 product、3 support；不会把3项历史专项PASS纳入392，
也不会把97项历史NOT_RUN改成PASS。基础范围ENGINEERING_VERIFIED与历史REAL_MODEL_VERIFIED
分别说明；产品批准不提升现有质量证据等级。

A1自主多文档研究和V2全面启用 **EXPERIMENTAL_DEFAULT_OFF**；Linux/CPU-only完整真实模型链
**NOT_VERIFIED**。Human/Judge **SCIENCE_PENDING**。任何正式Release/Push/PR/Tag、生产迁移与
默认激活仍 **RELEASE_NOT_AUTHORIZED**。不需要Owner批准普通命令或已授权工程修复。
