# 下一轮真实检索基线对接门禁 — 2026-10-16

**BLOCKED。源侧精确 Gold 候选已完成；整体33题尚不能启动现有产品的真实检索基线。不是 Human Gold 正式认证或产品检索质量认证。**

直接输入入口为 `.runtime/evaluation/recovery-20261015/precision-20261016/v6-r2/retrieval-baseline-entry.json`。它绑定33题的 `retrieval-baseline-inputs.json`（SHA256 `4aef7319a971d002c5afbf2615d1bf4ca72ac5850a34a943598c13cd02d96056`）、评分侧 `retrieval-baseline-labels.json`、执行分类和产品映射报告。Core 原有接口输入另在 `PRIMARY_DOMAIN_DATASET_VNEXT/core-development/`。这些都是 NOT_RUN 规划文件，执行授权为 NONE。

| 门禁 | 当前证据 | 启动前必须完成 |
| --- | --- | --- |
| 源侧 Gold | 33题、96必要方面、110独立精确范围，固定PDF逐范围物理核验通过；全部PROVISIONAL | 对选定case/version/Gold进行真实来源优先人工审核；导入仍用现有审核契约，不制造身份、时间或独立性 |
| 原生解析 | RFC9000、9001、9002均实际拒绝，错误为 `unsupported_glyph_to_codepoint_mapping`；影响46范围/16题 | 对不支持的字形做明确、有限、版本化修复并重新核对原PDF；不能静默换源、换规范版本、改原Gold offset或把整页当精确命中。本轮未修改产品解析器 |
| 离线映射 | 其余5PDF的64范围可按明确映射投影到原生块；17题可离线投影 | 这些是CALLER_SNAPSHOT、虚拟离线UUID，不是产品身份。真实摄取后重新生成并核验投影；新scope UUID也会改变产品canonical哈希 |
| 持久版本 | 未启动PG、未读取业务库，实际DocumentVersion/READY绑定0 | 仅在明确授权的自有隔离环境摄取固定PDF；PG读回workspace/KB/Document/不可变DocumentVersion、raw SHA、parser/profile、canonical blob、READY提交及PUBLISHED索引 |
| Chunk与索引 | 离线EvidenceSpan能用已有解析/绑定/解析器验证器定位；实际ChunkRow、结构子块和Qdrant未验证 | 读回实际Chunk/EvidenceSpan、所有AND片段、结构membership/hash、集合配置/payload/fence和embedding身份；重新验证漂移。只认精确同版本覆盖，不认同页/相似文本/局部条款 |
| 分组与分母 | 单轮24、多轮4、Agent4、治理1；主答案质量32、治理独立1 | 保留原任务、问题和多轮前缀；按任务类型冻结实际执行方式、Agent工具权限/轨迹。治理不得进入答案质量均分；不提供215题混合总准确率 |
| 模型输入 | 仅question/history/scope_source_ids；Gold、参考答案、必要方面与证据位置均在评分侧 | 检索只摄取授权来源PDF；不得摄取审核包、Gold或候选参考答案。Tool观察必须来自实际读取，不得从Gold补上下文；记录实际检索输入与Generation消息哈希 |
| 有限执行授权 | Provider/Judge0、真实运行0，无新预算或调用授权 | 第二份真实评测Prompt明确选题/哈希、代码、模型与修订、Prompt/formatter、检索配置、工具、owned资源、请求/任务/金额上限、截止时间和停止规则；既有余额不构成新授权 |

映射采用原PDF SHA和版本、物理页及完整字形序列绑定。页面提取会生成空白并展开7种排印连字；离线适配器只允许这两类显式变化，保存原字符位置到原生块字符位置的结果，其他字符、大小写、否定、条件和标点必须精确且唯一。真正打分时使用原生字面范围的offset/quote SHA及产品版本身份，不以去空白后的字符串直接计命中。

将每个原SourceRange替换为其全部已核验原生片段；同一alternative中的片段保持AND，不同alternative保持OR。保留原group_id和necessary-aspect映射。若任一依赖缺失、原生投影不唯一、Parser/Canonical/版本不同或实际索引成员未验证，则该范围BLOCKED，不能据剩余片段推断组完整。现有 `EvidenceResolver`、`RangeMetricInput` 和 `support_coverage` 可验证该组合；Human待定时语义评分仍为MISSING。

独立Test继续未开封。它不是开展已授权Exposed Development诊断的前提，也不能被这33题替代；未来独立质量确认须另行建立保管与独立性证据。先前模型实验、失败、成本和已耗尽的任务限额保持冻结。
