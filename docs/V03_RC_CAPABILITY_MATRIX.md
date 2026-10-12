# v0.3.0 能力边界与候选矩阵

2026-10-12。本表是本地验收判断，包/API/UI 的正式身份仍为0.2.0；不是发布或默认启用。
证据入口：[验收报告](V03_RC_READINESS_REPORT.md)、[逐例集成审计](V03_RC_INTEGRATION_AUDIT.md)。
`STABLE_CANDIDATE` 仅表示下列有限环境与合同可进入受限候选，不代表科学认证或容量保证。

| 能力 | 分类 | 已有实际证据与本轮边界 | 正式稳定范围或下一条件 |
| --- | --- | --- | --- |
| Document/不可变Version、上传、摄取、READY | STABLE_CANDIDATE | 自有PG/Qdrant、原创PDF、真实E5/BGE；READY持久提交前不可见，重复请求/过期attempt/部分索引回归 | 本地文字PDF及已支持profile；不承诺OCR、任意文档或大型吞吐 |
| 摄取恢复、outbox、lease/fence | STABLE_CANDIDATE | 实际PG状态转换和外部部分写入；真实进程kill/restart；Redis身份和Celery安装烟测 | 有界恢复、幂等有效结果；broker真实重启/多worker长期压力留给v0.4 |
| Dense/BM25/RRF/BGE | STABLE_CANDIDATE | 本轮实际模型/索引产品链；旧E1-B真实组件身份保留；无新排名默认变更 | 有限工程正确性；不称普遍语义质量胜出，BGE降级必须显示 |
| EvidencePack/Citation/原文 | STABLE_CANDIDATE | exact span、版本/权限、原文byte与页码、API/UI引用回读 | quote有效不等于语义支持；必须看实际上下文和任务方面 |
| 单文档问答 | STABLE_CANDIDATE | 本轮真实检索+合成Provider产品回归，历史真实生成收据另列 | 有限本地演示；不把合成答案称为新真实LLM质量结果 |
| 多轮RAG/持久历史 | STABLE_CANDIDATE | 实际PG/API/Chromium、幂等、head冲突、纠正/澄清/UNKNOWN/拒答 | 只使用当前授权Evidence；完整开放域质量不在稳定承诺内 |
| 原生Function Calling协议 | ENGINEERING_VERIFIED_ONLY | A0.1实际原生闭环；本轮4新任务/13请求，严格JSON成功与失败均保留 | 已验证协议路径，不提升为通用自主研究能力 |
| A0只读Tool Loop | STABLE_CANDIDATE | 授权内search/metadata/span、真实工具与模型、持久结果/Trace、默认503与反例 | **仅显式注入有界授权Runtime**；默认关闭，不提供无授权付费启动 |
| Agent状态/权限/预算/UNKNOWN | STABLE_CANDIDATE | 原PG权威/ProviderPhase账本、重复请求、Worker丢失、DENIED/UNKNOWN不重派 | 执行可靠性与模型质量分开；不保证物理exactly-once |
| Evaluation Core | STABLE_CANDIDATE | 冻结合同、迁移/评分/来源绑定/导出/缺失值与回归 | 工程平台；Human0/Judge0，F1未测，不能称Benchmark认证 |
| Evaluation Workspace | STABLE_CANDIDATE | 认证真实API/React，旧E2精确快照回归与新6槽投影、Trace/表单/重载 | 只读显示真实状态；缺失审核保持PENDING |
| 真实模型工作证据集V2 | EXPERIMENTAL_DEFAULT_OFF | RFC2119实际fresh-context+严格JSON/引文通过；前两协议失败保留；旧cross32回放身份限制公开 | 小样本协议兼容已验证；复杂任务质量未通过，不作泛化结论 |
| 自主多文档研究 | EXPERIMENTAL_DEFAULT_OFF | 新NIST/USGS任务USGS工具TIMEOUT，未出最终答案；离线诊断不能证明原因 | B2未通过，B3未运行；不得列入广泛稳定发布 |
| 原生模型服务跨平台部署 | NOT_VERIFIED | Windows本地网关与真实模型可用；Docker服务安装烟测独立通过 | Linux/CPU-only/GPU容器整套真实链未证明 |
| Human Gold/Judge可靠性/语义Benchmark | BLOCKED | 无实际独立审核或校准标签 | 等待真实人员/输入及适用的新授权，不阻断无关普通工程 |

稳定范围采用原有默认检索和安全边界。A13/V2、pool60、段落补齐、候选解释协议仅本轮
独立配置使用；不自动成为正式默认。UI明确显示Agent实验边界。
广泛自主研究发布条件未满足；受限候选仍须在正式版本准备时更新元数据、绑定镜像与
源码、完成适用授权的发布审查，不能把本地验收判断当成已发布版本。
