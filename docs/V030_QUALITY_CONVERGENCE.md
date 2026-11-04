# CiteWeave v0.3 质量收敛主线（当前代码 0.3.0-rc.1）

持续 Goal：ACTIVE。独立分支 `codex/v03-quality-convergence-20261103`，从当前
`5fccd2106ed59d587c4e1b9b528957702ed2a5fe` 建立，不恢复旧工作树。
首次核对的推理基线为 `f4adaa442c44d2e488387d1055d01299d6b28cca`。
当前仍 **NO_GO**。新增一次授权RAN1对照为0/1完整PASS、Final0/1，不能晋级；
RFC新候选仍未测。
最新阶段状态与源码冻结身份位于
`.runtime/v030-quality-convergence-20261103/STATUS.md`、`candidate.json`；
原审计、52行矩阵及历史实际成绩仍按各自原始身份保存。
后续迁移/文档验证见 `.runtime/v030-quality-convergence-20261104-migrations/STATUS.md`。
该后续迁移阶段的394份推理/配置/契约字节与e54abed相同，不产生新模型成绩。
再后的新授权真实RAN1对照见 `.runtime/v030-ran1-authorized-20261104/STATUS.md`、
完整 `owner-review/owner-review.md` 及同收据JSON/hash/portableZIP。
前端已由主线审查并本地整合，阶段见 `.runtime/v030-mainline-integration-20261104/`。
整合后完整离线门禁2960backend PASS、2Windows SKIP、552integration未运行、
103frontend PASS、lint/format/contracts/typecheck/build和mypy14 PASS；最终浏览器仍
未完成，未冻结合格统一RC。后端327冻结文件与实际e54保持一致；19份既有前端文件
发生变化，不能声称整合后的394文件仍全字节相同，也不产生新推理成绩。

## 中文质量成绩单

| 指标 | 最新实际依据 | 本阶段状态 |
|---|---|---|
| RFC 主32题完整 PASS | Champion 14/32；bff42bb 13/32，未晋级 | 新候选 NOT_RUN |
| 必要方面 | bff42bb 主32题 64/93；原33归档64/96 | 发布要求 ≥85% |
| Claim Support | LDPC单题6/6已复核结论组，仅AI开发预审 | 正式关键Claim审核未认证，要求≥90% |
| 严重错误 | bff42bb有3题AI阻断错误 | 新候选未评，要求阻断错误0 |
| Final交付 | bff42bb技术文档Final29/32；治理题单列无Final | 不等同完整答案正确 |
| 3GPP方案A | f4 LDPC仅1/1、3/3；新e54 RAN1为0/1、Final0/1；Polar/Agent未重跑 | 不能拼接各候选最好答案 |
| 正式验收 | Human PENDING；独立Test NOT_RUN；Owner GO未给出 | NO_GO |

完整实际旧答案、原始引用、上下文与工具轨迹仍在原始受保护材料中：
`.runtime/remediation-20261101/REMEDIATION_STATUS.md` 和各独立实际批次。
不得将本文的归因说明替换为新的模型答案或Gold，也不得重标历史分数。

## 恢复依据与本阶段边界

读取当前 AGENTS/HANDOFF、最新 REMEDIATION_STATUS、原始架构审计与52行
AUDIT_EVIDENCE_INDEX。保留它们的原始字节、证据身份和状态，新增修复证据
单独记录于 Git-ignored `.runtime/v030-quality-convergence-20261103/`。
原付费总账4454行、SHA256
`2ddea3c960f5461b86c1c72a0b9a4818df8838e9259319f92a017ed6ce7ca270`。
原RFC请求、Gold、Champion、UNKNOWN数据库和历史索引不变。

启动时实查旧 generation/retrieval/product PID均已退出，两个项目自有容器
已停止；39个历史容器保持停止。历史15225入口不能当当前可用服务。仅启动
经过ID、owner label、image、volume核对的自有PG用于只读证据检查和新建
owned测试库；不向任何旧模型派发，不续用耗尽/过期的manifest。

## 本阶段实施与减重

已确认最早责任层：PG不可变Version登记元数据没有进入生成来源表。按
[ADR0127](adr/0127-registered-source-metadata-in-model-input.md) 接入既有
capture/selector/catalogue/Agent/validation，使用相同预算与身份校验。
四处重复的来源表构造改用现有metadata模块内的共享纯函数；不增加服务、
评测平台、通用Prompt、Review层数或问题专用答案逻辑。

此改造不证明模型答对。RAN1实际已消费#125标题却回答#126，Polar草稿漏
条件，Agent选错条款，各自保持失败。后续从保存的真实wire分别判断已进入
的内容、遗漏内容和仍无法证明的适用条件，不重复全仓架构审计。

继续追溯确认：原RAN1导入preflight有 `catalogue_status=approved`，PG版本
没有该字段；来源文件SHA完全相同。新增可选原始登记字段供新版本显式传入，
须有manifest登记，不能由标题推定技术结论。缺省时保留原metadata序列化身份。
现有不可变版本未回填，须由同一保留原文建立新不可变版本，才能在实际产品中
验证该登记状态。原 `approved` 不等于技术共识，也不是Human Gold。

组件回放复现了三份实际旧Pack字节。固定投影后Polar保留完整20规则原子、
移除原3个可选页首原子和1个可选原子；LDPC原文原子全保留；RAN1保住实际
会议标题、移除1个可选原子。分别2031/1681/2029 BGE tokens，均未抬2048
预算。会议巨大正文节点原先就未完整装入，仍不声明全文语义完备。完整登记、
URL、清单SHA保存在快照；模型来源表只投影判断字段。完整字段投影曾挤掉
Polar条件，该失败对照保留，不能只展示最后通过结果。

Agent搜索观察以不可变版本ID携带登记字段，不把每次Pack的S1标签当作Agent
稳定来源别名。公开Runtime、PG接受/读取、Agent实际元数据工具及搜索观察均由
真实owned-PG与authored HTTP控制覆盖；不是新模型或真实研究质量认证。

相关迁移保护测试曾把head硬编码为0019，实际head已是0022；已改为检查
Alembic当前head，并保留0015旧行升级不变、登记不可修改及有损回滚拒绝断言。
这是已复现测试维护错误，不计入答案能力收益。

后续又实际复现了四处同类head断言失败，保留旧行、预算和回滚保护后，103项纯
owned-PG检查通过。架构导航已纠正旧0.2元数据及早期A0能力描述。
上一阶段完整工程检查发生在最后导航提交前，提交后的文档标签曾被发布metadata
guard拒绝；该旧记录不能当作最终提交的全门禁证明。已修正候选标签，保持guard及
其allowlist不变，重新执行完整工程检查及最后文档/提交后的metadata检查。
这些检查不替代模型质量、Human或独立Test，也不关闭原52条审计状态。

## 新授权RAN1真实对照（2026-11-04）

Owner明确授权新的一题/最多两次本地单发。沿用冻结原问题、原文SHA、模型、
采样和预算，从同一保留DOCX建立新不可变登记版本；不回填旧版。实际经过上传、
PG、解析、E5/Qdrant与READY提交，9739原文片段及偏移投影与旧版完全一致。
正文会议标题、报告版本与原登记approved均进入实际生成输入。

实际Run `eb692073-4bb9-4f53-8d44-6ba9653e84f0` 的解释/生成两次调用均完成，
0ProviderUNKNOWN、0付费、0正文外发、0重试/Review/Agent/Judge；但生成仍混淆
正文报告身份与页眉、把登记文档编号当作报告版本，并缺少合法引用标签，最终
`generation_citation_invalid`，业务UNKNOWN、无Final。新单题严格0/1、Final0/1、
必要方面0/3且3MISSING；旧381同题仍FAIL、Final1/1。不能算质量净收益。

来源表达还未完全消歧：压缩证据文本不携带Word正文/页眉part身份。一次对照只能
判定当前8B加现有表达组合不合格，不能分离容量与表达的因果贡献。不得再调整同
8B的Schema、seed、输出上限、通用Prompt或Review层数，也不放松校验发布错误草稿。
没有已验证更强且可直接切换的合法本地替代配置；后续须有资源/许可可核验的本地
配置、有界冻结协议及独立授权，受限正文继续不得外发。

本次2/2额度已耗尽，原到期2026-11-05T02:12:42Z不变。现有Core保留旧新单题的
描述性对比与Human MISSING，原四批workspace未改；真实IAB已核对缺失Final、
实际上下文和NO_GO，0控制台错误。两份实际PG转储保留，临时自有库/新索引精确清理，
原42库/29阶段hash/账本/Gold/52证据及41个旧容器状态保持。前端另建的独立容器与
卷保留，不当作本主线残留清除；该UI分支尚在开发，未完成统一候选整合。

工程减重只声称四处重复构造收敛到已有模块的纯函数。自5fccd21至bf67de6净增
862行、删除31行（含测试/契约/文档），没有全仓净减行或维护工时收益证据。

## 八项瓶颈与正式完成标准

| 瓶颈 | 起点状态 | 关闭所需证据 |
|---|---|---|
| P0-1 必要证据 | PARTIALLY_FIXED | 正式入口中必要来源/规则/条件真实进入模型，Agent自主获取 |
| P0-2 生成/校验/发布 | PARTIALLY_FIXED | 正例保全、负例阻断及真实完整Final收益 |
| P0-3 路径能力一致性 | PARTIALLY_FIXED | Conversation、Agent与旧Ask能力分别验收；不以Factory存在结案 |
| P0-4 稳定质量净收益 | OPEN | 冻结RFC主32题≥27完整PASS、单列治理题；同题比较 |
| P1-1 异常传播 | PARTIALLY_FIXED | 可靠性/worker loss/UNKNOWN与恢复验收 |
| P1-2 科学评测 | PARTIALLY_FIXED | 复用Core、正式Claim审核、Human及独立Test |
| P1-3 技术语义 | OPEN | Polar、RAN1、复杂Agent真实答案能力验证 |
| P1-4 交付治理 | PARTIALLY_FIXED | 统一RC、工程/浏览器/前端整合、Owner正式GO |

原52项状态保留：2 FIXED_AND_VERIFIED、25 PARTIALLY_FIXED、6 OPEN、
18 NOT_APPLICABLE、1 BLOCKED。未凭本阶段组件修复批量关闭原发现。
Goal只有在用户规定的全部正式条件达到后才complete；权限/资源缺口下完成
其余合法工作并保留NO_GO，不能用“本阶段完成”代替产品发布。

## 前端所有权与兼容交接

UI现代化由另一份独立对话/分支/worktree负责。本主线不修改React页面、
样式或组件的并行开发工作树；其实现fafc402/最终交接738a651已提交，主线审查后
经a72b5e6本地整合，原工作树保留。128份实际材料与全量复核包已逐字/hash验证。
本次仅后端 `StructuralBinding.source_metadata` 可选字段以及Pydantic模型中的
可选 `SourceMetadata.catalogue_status`、两份OpenAPI和
`apps/web/src/generated/api.ts` 发生契约变化。
新增字段不改变现有请求、required字段、响应状态、SSE事件或引用定位合同；
确认现有Web读取可接受该字段后生成契约。前端整合时从最终后端重新生成，
审查UI分支差异、测试与真实浏览器证据，再冻结统一RC。当前完整工程回归通过，
但Owner启用内置浏览器后，工具重新初始化仍报告Work禁用；Light、窄屏、剩余真实
页面与最终截图未标为通过。不能用HTTP或旧截图代替此门禁。

主线还修复了新增依赖许可交付缺口：115个新增锁定包中，两个数学渲染包缺少完整
monorepo许可，现按各版本固定gitHead与SHA补入离线notice构建，其余原许可保持。
实现集成净增代码与样式，不宣称全仓净减行或维护成本已经下降。

## 外部授权和资源

既有付费RFC批次已经结束，旧本地manifest已耗尽且过期，不自动续用。新独立
RAN1控制已授权并耗尽2/2，不带来后续调用权限。当前
硬件实测约16GB RAM、RTX4060 Laptop 8GB VRAM；不能把更大模型的可下载性
当作已在本机可用或技术能力合格。后续模型与来源表达判断须先冻结实际输入、
模型/执行器SHA、资源预算和单次有界方案，再单独取得新本地推理授权。
受限3GPP正文始终留在合规本地环境。新付费RFC、正式Human/独立Test和
Release分别授权；新付费只在冻结候选、工程检查及局部真实控制充分后提出。
