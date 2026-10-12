# CiteWeave v0.3.0 RC readiness — 本地验收建议

2026-10-12。**建议 Candidate B / BOUNDED_STABLE_CANDIDATE，等待 Owner 的产品范围与正式版本决定。**
基础 RAG、显式授权的有界 A0 只读工具环、Evaluation Core/Workspace 可进入受限候选；
自主多文档研究与 V2 继续 EXPERIMENTAL_DEFAULT_OFF。广泛稳定发布条件未满足。
本轮不宣布冻结、不发布、不启用默认。包、OpenAPI、前端正式身份仍为0.2.0。

基线 `9fd3c519750a9b0faadea5dfd53005058626b795`，分支
`codex/v03-rc-readiness-v04-roadmap`。原 A13 八题、状态、答案、费用及旧 UNKNOWN 均保留。
本轮使用独立 `rc-v2-minimal-20261012-v1`，追加人工干预仍共享原6任务/30物理请求/5CNY上限。
授权内完成本地工程提交；不读审计私有、不迁移业务库、不创建新的 Runtime/Core/账本。

关联交付：[能力矩阵](V03_RC_CAPABILITY_MATRIX.md)、[492项集成审计](V03_RC_INTEGRATION_AUDIT.md)、
[配置与回退](V03_RC_RELEASE_AUDIT.md)、[v0.4路线](V04_ENGINEERING_ROADMAP.md)、
[ADR0050](adr/0050-bounded-release-candidate-and-agentops-roadmap.md)、[结构化状态](V03_RC_STATE.json)。

## 实际工程验收

初始492项 integration 全部分类，最终逐节点395 PASS / 97 NOT_RUN。
Release Critical 392/392实际通过；余下专项3项PASS、1项NOT_RUN，旧里程碑96项NOT_RUN。
不累计重跑次数为覆盖数，不把旧E1-B完整链未重跑说成已重跑。
真实PG包含新Worker、进程丢失、状态/fence、权限/版本、部分索引、查询/Agent/Core、迁移与API/UI。
临时Redis身份与空库迁移2项PASS，populated0013升级另行PASS。
Workspace原E2快照的Python节点PASS；其三条不适用数据模式Playwright分支SKIPPED，单列保留。

确定性修复包括：新Worker未注册Agent等ORM表造成ProviderPhase外键解析失败；子进程owned配置
未继承；收据目录复用冲突；浏览器旧选择器；安装烟测固定旧schema；以及Qdrant清理错误的
字段和命名假设。关键断言与安全门槛保留，全部失败路径有收据或明确的原始日志缺失说明。
三次确切自有索引救援共29个collection，未把DB已删除后的推断说成仍有DB联接证明。
最终清理在owned DB仍存在时验证Document→KB→Workspace、Job/Operation、version/fence，再删除确切集合。

实际产品旅程使用真实React、FastAPI、PG、Qdrant、E5/BGE及原创PDF：认证→上传202→
摄取READY→提问→接受后的SSE final→Citation/逐字符几何高亮→原始PDF字节比较→
持久历史重载→本轮六槽Workspace/Trace/空白Human表单。
生成适配器为确定性FakeProvider，**不是本轮新的真实LLM问答质量证据**。
摄取由harness轮询自有PENDING任务并调用实际run_ingestion；独立安装烟测证明Celery ping，
不能把本旅程说成真实broker投递证明。实际Agent API/PG/React回读来自下列四次真实模型任务，
不是UI再次派发新任务。浏览器响应缓存、5秒默认等待及错误单高亮假设的失败均保留；
ASGI观察原始响应帧，不改响应，最终高亮数量严格对应引用中实际boxes。

九项最终门禁覆盖backend lint/format/type/offline、生成契约、frontend lint/type/tests/build；
实际数量和退出码见结构化状态及同包final-gates收据。安装烟测实际隔离build/up/readiness、
重复迁移、前端PDF.js、空Celery队列ping/down通过；0014合成备份→新库恢复→0015再升级通过。
0015拒绝破坏性降级并保留数据，未绕过审计保护。历史完整DB恢复仍PARTIALLY_VERIFIED。
未运行远程CI、在线漏洞库/SBOM完整审计、Linux/CPU-only真实模型部署及长期生产负载。

## 新真实模型任务与预算

| 槽位 | 实际执行 | Provider请求 | 工具 | 用户可见最终答案 | 判定与范围 |
| --- | --- | --- | --- | --- | --- |
| protocol / RFC3339 | FAILED | 4 | 4 OK | 无 | 原始JSON草稿逐字片段合同失败；页数已取得但投影遗漏 |
| repair-protocol / RFC3339 | FAILED | 4 | 5 OK | 无 | 页数进入真实请求；ExactQuote加入禁止offset字段且片段未与answer完全一致，FORMAT_INVALID |
| repair-two-source / 改派B1 RFC2119 | COMPLETED | 4 | 4 OK | 1 | 派发前独立amendment明确改为另一来源协议题；不是双来源通过 |
| two-source / 自然NIST与USGS比较 | FAILED | 1 | 1 OK / 1 TIMEOUT | 无 | 模型自主提出两个search；USGS失败后没有下一模型请求或最终答案 |
| http-regression | NOT_RUN | 0 | 0 | 无 | B2未通过，B3未获放行 |
| injection-regression | NOT_RUN | 0 | 0 | 无 | 同上，不以旧回放替代新回归 |

完整分母6：1 COMPLETED / 3 FAILED / 2 NOT_RUN；REFUSED/UNKNOWN/LIMIT/SKIPPED均0。
四次attempt，13/13物理Provider请求COMPLETED，41985 input / 3104 output；
估算0.08948424CNY，风险reservation0.65765200CNY，实际账单UNAVAILABLE。
15实际工具14 OK / 1 TIMEOUT；13观察有后续模型请求，2未发送。
未用的任务/请求/费用余量不是随机重试授权；付费分支关闭，无自动重启。
所有失败raw final不改写、不作为可见最终答案。Human0 / Judge0 / Core A4 MISSING / F1 NOT_MEASURED。

RFC2119成功例验证实际原生FC、V2 fresh-context、严格JSON、inline引用、逐字片段、
不可变offset与物理页码。AI非盲开发检查5/5必要方面；小样本协议结果不等于正式语义认证。
版本/页数有实际metadata工具支持，但其inline标签指向正文片段，不能把标签片段本身说成
metadata事实的文字证据。NIST/USGS没有答案，语义指标MISSING，不能虚构为已测质量0分。

## Evidence-to-answer 审计

三个实际final请求的唯一已取得行分别18/18、18/18、8/8进入fresh投影，遗漏0；
保守输入16952、18868、15138 bytes，均低于32000并留所需headroom。
这只证明序列化成员关系，不证明模型使用全部必要条件。页数原已取得而被metadata白名单
遗漏是确认缺陷，已修复并在第二个真实任务看见；随后格式失败不能误称检索或语义支持失败。
局部Prompt明确ExactQuote仅五字段，offset在answer文字中，片段须包括空白逐字一致；
严格schema、scope、quote验证没有降低，候选没有替换生产默认。

旧A13 cross32审计发现其postpaid候选取最后SENT请求而不是确切next-NOT_SENT，
inventory的visible_labels也不能独立证明行进入body。旧文件冻结，另用原始next-NOT_SENT
重建。新的三份provider-free derivative headroom4643/5227/7333 bytes，全部NOT_SENT。
HTTP/反向规则保留完整有界span组和所有已取得成员，语义必要条件与错误答案仍另评；
不把字节预算修复说成新真实HTTP正确答案、不把旧局部拒答自动改成通过。
来源/version/工具call绑定经原始wire/Trace验证，未发现新的错绑；不据此宣称一般无错绑。
本轮注入槽未运行，不能从未见到恶意内容推断抵抗能力。

## Human-Guided Diagnostic Summary

| Item | 实际证据与结论 |
| --- | --- |
| Confirmed Root Cause | 页数投影遗漏、严格Quote协议歧义、新Worker表注册、owned测试/收据/清理适配器缺陷均有原始失败和修复复验。新本地USGS暖态失败中atom绑定5381ms、Qdrant87ms、BGE1899ms，进入Pack前累计绑定超过2秒合同；另一次带cProfile失败在Pack边界。原始付费TIMEOUT仍缺阶段证据，不能认定同因。 |
| Hypothesis Only | 原始付费失败是否由几何校验CPU/GC/主机竞争、DB解码、内层绑定期限或其他等待造成未确定；不能称Qdrant根因或冷启动根因。 |
| Autonomous Fixes | 失败路径现在finally保存部分模型/branch/stage观察并重新抛出；轻量本地observer不创建QueryRun/账本、不延长期限。两项故障/期限单测及现有adapter回归通过。没有扩大timeout、连接池、batch或默认并发。 |
| Real Provider Verification | 4任务/13请求；一个RFC2119严格协议闭环，两个协议失败和一个双来源工具失败全部保留。 |
| Provider-free Verification | 原4次定点回放4 OK；后6次冷进程/暖态/原序/并发2探针5 OK、1 TIMEOUT；2次SQL/CPU剖析1 OK、1 TIMEOUT。剖析增加开销，不能作性能改善比较。冷表示重启模型后的首次推理，不是冷OS缓存。 |
| Remaining Blockers | B2无支持双来源final，B3未运行；原始失败精确原因未确定；无Human/Judge认证与跨平台模型部署证明。实验诊断到此收敛，不扩为随机付费重跑。 |
| Human Decision Required | Owner决定是否接受能力矩阵中的受限版本范围及何时正式发布/启用默认；正式Human质量审核与Gold必须来自实际人员。普通修复和命令已由Codex完成。 |
| RC Recommendation | 基础范围STABLE_CANDIDATE，A1/V2 EXPERIMENTAL_DEFAULT_OFF，广泛稳定发布BLOCKED；Candidate B是工程建议，尚无Owner冻结/发布决定。 |
| v0.4.0 Follow-up | P0固化关键CI；P1测证据几何绑定CPU/GC、连接/解码和有限GPU队列后作单因素优化；P2恢复；P3原Trace观测适配；P4跨平台交付；P5实际Human质量闭环。 |

新六次探针：cold USGS4953ms、warm USGS7576ms TIMEOUT、原序NIST2880ms/USGS4400ms、
并发2 USGS6194/6726ms。暖态失败不是“结果已完成仅被上层拒收”：retrieval没有完成，
Pack尚未进入。四个Qdrant分支完成；并发2的BGE实际queue合计1615/2260ms、推理2940/2417ms。
剖析例531个原子绑定604ms CPU531ms与1651ms CPU1406ms；checkout约1–4ms，
SQL cursor累计366/216ms，SQL计时不含全部fetch/解码。Box几何验证是观察到的CPU热点，
不足以支持删除验证或对原失败下确定结论。阶段互相包含，不相加为端到端。

下一次触发至少保存tool开始/实际内层deadline/失败位置、query-tokenize、embedding、
Qdrant排队与各分支/取消后完成情况、BM25/RRF、BGE queue/inference、原子绑定数量/CPU/
SQL/checkout、Pack及工具返回状态，同时绑定模型/数据/配置/源码与冷暖/并发状态。
本次采集的PG/GPU是点样本，原始请求的主机竞争与完整等待缺失明确保留。

## 交付、资源与真正人工决定

ignored根 `.runtime/evaluation/e5b/rc-20261012/` 保存原始请求/回答/contexts/Trace、
全部六槽、失败、空白Human表单、成本、集成XML、诊断和归属恢复。
最终`view-01/`提供同收据HTML、全文Markdown、JSON、hash manifest、portable ZIP；
构建两次字节一致、跨格式身份/原始绑定/逐byte hash、独立解压与便携浏览器验证另有收据。
不导出私有配置、密钥、PG dump或任意raw目录；敏感材料保持Git-ignored，材料未发布。

最终原35容器/21卷状态精确恢复为停止，自有UUID DB0/collection0、模型进程与18081监听0；
935份历史allowlist哈希及8份A13原始actual保持一致。已知配置秘密扫描与覆盖限制见最终收据，
不声称未知秘密全覆盖。所有实际结论以结构化状态和最终收据为准。

建议Owner接受Candidate B范围：收益是基础产品可审查演示、实验失败透明；代价是A1不在稳定
承诺中且正式版本准备仍需完成。选Candidate A需要新的复杂任务质量及适用独立回归证明；
选Candidate C会延迟基础范围交付，可用于目标部署环境还有发布硬要求时。
暂不决定不会自动启动任何付费工作、生产迁移或发布；本轮工程材料可独立复核。
