# E5-Dev：Interpretation 可靠性与 Grounded Answer 开发复测

2026-10-11，Asia/Shanghai。**DEVELOPMENT_EXECUTION_COMPLETE / QUALITY_IMPROVEMENT_PARTIAL / SCIENCE_PENDING**。
本轮全部12个新RAG回合已尝试：10 Accepted、1 UNKNOWN、1 FAILED、0 NOT_RUN、0 SKIPPED。
这不是10个语义正确答案。完整SHOULD段落的检索覆盖改善已实测，但修复后SHOULD没有进入Generation；
同条件MUST前后都正确，没有新的胜负结论。所有候选保持默认关闭。

## 身份与范围

| 项目 | 精确身份 |
| --- | --- |
| 核对起点 | clean `22a05815a1ec223341d50e3c455303928d6cbf44`；已读AGENTS、HANDOFF、Recovery报告/状态及相关ADR |
| 分支 | 本地 `codex/v03-e5-dev-reliability`，无push/PR/tag/Release |
| 实际RAG Source | `22959b301c783cfa7fc62423244762947208ab71`；每次发送前检查完整src/scripts/prompts证书 |
| 交付工程Source | `3634d9ba8e233cd7f9615672f9e8bc26dc2cb4be`；增加只读工作台、恢复工具和审计顺序修复，未用于付费RAG |
| 预注册 | `e5-dev-20261011@1`，SHA256 `7d8a3b10f7c556ad59de3553fdecda505de3b8491854fbd6b3ad1c6b9ba29f17` |
| before | `e5-dev-20261011-before@1`，manifest SHA256 `22822b5b5d64786c9779a9fbca96ec91ca247ecf2e3520a9fe4ce9a51c2a7fbb` |
| after | `e5-dev-20261011-after@1`，manifest SHA256 `b54c4765c78289a2946fc9abb590acf45f63651908d293dc43b5648fe57fadb1` |
| 可比口径 | 两组 `evaluation-e5-development-rubric@1-e5-development`；相同题目、6份来源、物理快照、必要方面和范围；只改变Pack策略 |
| 真实参数 | 两组同用relevance-v2、terminal-optional-v2、pool60、answer-telecom-v1；before单行续接，after完整物理段落 |
| 数据 | 原有许可来源RFC2119、RFC3339、NIST SP800-145、USGS Circular1301、RFC2616、RFC9111；6个READY版本/7796 child |
| Judge | 独立Prompt v2与v3、各自manifest/原文/请求/ReviewPlan/Rubric/模型身份；DeepSeek alias `deepseek-flash`，实际观察 `deepseek-flash`，后端权重版本不能固定 |
| 原始根目录 | ignored `.runtime/evaluation/e5/dev-20261011/`，保留失败设置、草稿、原文与全部分母 |

Source证书文件的字节SHA256为 `9d3ef8c74c3003b5cbc4f3a2355d54a6d5c6cddb024f0c9992efa764cf7c9c4c`。
两组Rubric对象逐字相等，SHA256为 `e8e2a25dcee537f8095c0947836be3f03f92d505cc37343ccf86c8c572a308b6`；
最终投影前105行的状态、评分、执行/评分修订、Rubric/Gold/Task/Dataset/Experiment身份逐项复核未变。
付费阶段未改变证书内源码；后续交付提交不能被当作当时运行的Source。没有业务迁移、第二套Core、
真实Agent执行或历史评分覆盖。E3评分、Acceptance、ledger、scope、offset、UNKNOWN恢复语义保持冻结。

## 四类历史UNKNOWN：逐项原始回放

`baseline-01/baseline.json`重建Recovery全部12状态（7/4/1），用冻结真实请求和输出回放产线组件。
历史请求payload与重建的typed context逐字核对；这是组件回放，不能冒充四次新的完整Runtime执行。

| 原失败 | 根因分类与证据 | 本轮修复与实际结果 |
| --- | --- | --- |
| `interpretation_format_quote_occurrence` | partial-transfer输出用意译“Identify the remaining compliance condition”冒充原文；且提出两个task。属于结构化输出/逐字来源错误，逐字校验正确拒绝 | v2明确整道复合题仅一个原文task。错误原输出仍拒绝；新after原文task通过并Accepted，答案同时包含strong validator及client-compliance条件 |
| `interpretation_signal_conflict` | USGS三个逐字有效片段被当作三个task；单一ResolvedSignals.task与Prompt说明不一致。没有证据证明模型不懂USGS事实 | v2显式max distinct task1，整题literal作为task。新after Accepted，准确回答作者、河流、三种属性；没有放宽signal校验 |
| `interpretation_correction_unavailable` | 把前一Acceptance UUID当StateItem；真实WorkingState为conversation-state-v2且active state为空，不能合法撤销该ID。属于身份命名空间误用，不是可静默重解释的历史状态类型错误 | v2公开精确可用StateItem ID与SourceRef pair，空表不得correction。新after避开错误UUID，但提出continue+改变task，继而UNKNOWN `topic_relation_conflict`；只完成局部修复 |
| 拒答标点/citation拒绝 | 已完成Generation原文“证据不足，无法回答”缺终止句号，exact-v1将合法拒答当缺引用；属于协议识别过窄 | default-off terminal-optional-v2只枚举这两个完全匹配句式，保存原文并记审计，绝不补标点。离线含跨轮/逆向控制通过；新future-leap是带句号原文Accepted，**不能将它归因于缺标点扩展** |

新增跨轮冲突已建立正常/逆向回归：显式保留原文entity和真实历史topic、不给冲突的新task，可合法完成；
带新task继续拒绝；shift同时继承历史继续拒绝。没有丢弃真实模型fact、改UUID或把UNKNOWN提升为Accepted。
Schema类型、occurrence错误类型、假来源、合法StateItem修正/Acceptance误用、额外事实拒答等均有控制。

## 全部新任务与实际答案

| 任务 | before | after | 开发观察 |
| --- | --- | --- | --- |
| MUST | Accepted | Accepted | 两个答案均完整表达absolute specification requirement，实际引用支持；没有前后增益 |
| SHOULD follow-up | Accepted | UNKNOWN | before未选择历史，混入SHOULD NOT；after在Interpretation发生task冲突，无实际答案，不存在语义配对 |
| source ownership | Accepted | FAILED | before正确NIST但IETF缺失且被无支持地括号提及；after连接失败KNOWN_NOT_SENT，没有检索/Generation |
| USGS provenance | 未配置before | Accepted | Dale W. Blevins/Missouri River/suspended sediment/turbidity/velocity准确，实际引用包含题名和作者 |
| combine partials | 未配置before | Accepted | same representation、同strong validator、引用HTTP client要求同时说明；实际Pack/引用支持。没有取得外部HTTP章节，因此不扩展解释该章节全文 |
| future leap | 未配置before | Accepted | 原文拒答，durable kind=evidence_insufficient；只限授权来源和所问未来日期 |
| version invalidation | 未配置before | Accepted | RFC9111 origin规则与旧host变更说明分开；没有把新origin规则归给RFC2616，但RFC2616 §13.9仍缺证，旧条件未完整回答 |
| cloud counts | 未配置before | Accepted | 5/3/4完整、有支持 |
| GPU absence | 未配置before | Accepted | scoped evidence_insufficient；不是整个世界或所有文档不存在GPU建议的证明 |

before3/3 Accepted；after9/9尝试，7Accepted/1UNKNOWN/1FAILED。两个scoped abstention是Accepted子集。
12回合总延迟6.707–13.603秒，包含本地排队、模型与提交，不是纯检索耗时。
USGS、partial-transfer、future-leap的历史UNKNOWN方向这次确实获得Accepted；四个原始非法/局部失败输出
仍保留原状态。旧12与新12任务配比不同，不能用7/12→10/12宣称因果提升或总体语义准确率。
v1→v2缺少同次同上下文付费随机对照；只可给出原始反例、机制、合法新输出的局部执行改善。

10份新Accepted ReviewPlan、逐Claim/必要方面、准确Generation Context及引用与7份旧Accepted材料可直接审核。
Owner表为非盲开发评价，reviewer/time均空、标签PENDING、independent_blind=false；Human实际0。
AI句子Claim方案有复合事实，部分标签为UNCERTAIN；不能把Claim数当独立答案样本或正式准确率。

## Evidence完整性与成本

同一READY快照做9题×4策略=36次provider-free消融，恢复后再做36次；另有4个逆向/HTTP检索题×4=16次。
retrieval/assembly未接收Gold答案、必要方面或范围。原默认策略、seed4/6、Pack6400chars/2048BGEproxy/
96spans与新增字符不超过min(seed_chars,3200)均保留。完整段落为同version/artifact/Parent、连续ordinal/
membership、同页及有限字体/间距规则；最多8child/24atom，越界或无法证明段落终止时放弃整组。

| 策略（初次各9） | 中位检索ms | 最大ms | 平均BGE pairs | 最大Pack UTF8 bytes / proxy tokens |
| --- | ---: | ---: | ---: | ---: |
| pool20 | 1434.510 | 2215.691 | 20 | 5451 / 2045 |
| pool60 | 1551.197 | 3619.532 | 50.333 | 5451 / 2028 |
| pool60+单行 | 1604.921 | 3663.378 | 50.333 | 5451 / 2041 |
| pool60+物理段落 | 1690.893 | 3704.425 | 50.333 | 5451 / 2028 |

恢复复测对应中位数1444.989/2012.021/1676.997/1875.669ms，不能忽略调度/缓存变化。
pool60平均BGE工作量为pool20的2.52倍；最长检索约3.7秒（恢复约4.0秒）。有限样本不足以给普适成本结论，
没有证明默认扩大池值得；段落候选未扩大所有上下文长度，但预算机会成本明确存在。

SHOULD单行Pack只覆盖192/260必要范围字符，完整组0/1、必要方面0/2；段落覆盖260/260，组1/1、方面2/2。
Pack由758bytes/333proxy变为764bytes/336proxy。全部题的有限组覆盖5/9→6/9、方面13/19→15/19；
两个无正向组的拒答题为N/A，不用于“缺失证明”。这只证明有限范围进入Pack，不证明语义支持或实际答案。

正向SHOULD两种Pack均残留一个SHOULD NOT的语义条件片段（本题1/1，来自原seed）；段落新增的是完整正向组，
没有移除既有错误干扰。没有SHOULD after Generation，Citation Support只能审核before实际答案，其混用仍失败。
MUST实际前后支持完整；partial-transfer实际条件及USGS事实得到支持；version task虽有部分支持仍不完整。

逆向SHOULD NOT/MUST NOT两题的段落候选都没完成核心定义（2/2缺证）：较早的关键词说明段消耗seed-relative
追加预算，核心完整组被拒绝。HTTP header/invalidation控制也不能让Missing RFC2616 host组自动出现。
不得把残留干扰或不完整反向组隐藏成成功。跨页/文档/artifact/Parent/不连续/降级等合成逆向控制拒绝越界；
实际READY/逐点与授权版本范围核验未出现非法来源。语义版本归属与无关条件仍需上述逐案审核，不能用物理
权限正确替代语义错误频率。因此不推荐段落候选或pool60成为新默认。

## Judge：格式与判别能力分别报告

历史2原始结果保留：1INVALID围栏JSON、1SCORED且IETF aspect错误PASS。format-probes-01只移除一个完整
json围栏，记录original/normalized原文与哈希，再走严格Schema/plan绑定。派生SCORED不改原INVALID，也不修语义。

新v2预注册6例，4次COMPLETED/SCORED、2NOT_RUN（after SHOULD/organization无Accepted plan）。
独立v3增量2例、2COMPLETED/SCORED，使用剩余两个Judge调用；不把原6例未运行改为已运行。
合计6新Judge，8计划案例（含2未运行），Human0，UNCALIBRATED，正式accuracy/precision/recall/F1均NOT_MEASURED。

| 对象 | v2 | v3 / 限制 |
| --- | --- | --- |
| 旧MUST遗漏absolute谓词 | aspect/context/cited support与context sufficiency判FAIL | v3未重测；新after MUST v2判PASS且有实际支持 |
| 旧IETF机构遗漏 | 正确判aspect FAIL | v3仍FAIL，保留旧错误PASS作对照 |
| 旧NIST定义归属 | 错误判aspect FAIL，且若干支持性判定过严 | v3判PASS；但对否定结论/推论仍有过度要求，不等于评分器可靠 |
| SHOULD full implications遗漏/混入反向条件 | 错误aspect PASS、context sufficiency PASS；c02支持FAIL | v3仍错误aspect/context sufficiency PASS，c02支持还变PASS，存在支持性回退 |
| 跨轮历史使用 | v2缺实际历史却PASS | v3carryover/history correction等UNCERTAIN，未凭空认证 |
| 格式 | 新6输出均直接合法JSON，严格SCORED，探针IDENTITY | 历史格式错误未改写；只观察6次，不能宣称格式问题永久消失 |

v3明确禁止强制答案正文打印DocumentVersion UUID，并区分标题/机构表达及语义等价句。
SHOULD反例仍被错误拼接，说明多加Prompt说明没有可靠实现逐必要谓词判别。保存每次Prompt/model/Rubric/
原始输出/版本，拒绝宣布校准成功或只根据SCORED宣布质量提升。

## 可重复运行、Workspace与资源

owned-ingestion-snapshot-01保留10,619,333bytes PG custom dump、6份Qdrant向量/载荷及全部哈希、原blobs与binding。
snapshot receipt SHA256 `40b315d54efa4a28c7270ae7bccc2f86f9e39dbbd7b0c771a21e877ef4ef0b64`；
binding SHA256 `8fa881c5d20c748e4b1f146fd36c9de6239449fb0507d7925fbd37e0536c931f`。
两次恢复分别46.626/39.913秒，均新建UUID/OID/marker，验证PG READY、source/parser/canonical/blob/结构与7796外部
child精确载荷后才检索。没有来源不明业务快照复用。36Prompt复测逐字一致；32份整个material一致，4份USGS
仅拒绝跨页atom的审计顺序不同。交付Source已按incoming物理顺序修复并有回归；没有改历史原数组。

provider-free工具：evaluation_e5_baseline/review/projection/restore/workspace；restore支持--controls-only。
CLI依赖本机ignored收据与已证明自有服务，不能当公开安装/CI入口；所有输出须fresh，配置/DTO在副作用前验证。
evaluation_e5_dev与Judge是本轮已耗尽的付费入口，**不得据此自动重新运行**。未来新候选/paid campaign另需授权。

最终 `view-02/workspace.json`117行，旧105行状态/分数保留，新12行追加。复用React/FastAPI认证只读工作台，
展示实验身份、所有状态、Trace/Pack、Actual Generation Context、Claim/必要方面、非盲Owner空表、AI暂定审核、
六个新Judge及原两个结果身份、成本/延迟/根因和检索比较。正式语义Score仍MISSING，Human0。
实际FastAPI/隔离PG/Chromium4流程通过，未触发除本地登录之外的写操作或Provider发送；认证失败控制通过。
静态Owner新10表/23链接与旧7表/14链接通过，均精确绑定plan SHA。截图已检查。测试服务器现已停止。

只复用已证明归属的PG `cw-e4bc-pg-42d4fdad50a3`与Qdrant `cw-recovery-qdrant-b18489a4e39c`，完整ID/label/
镜像/loopback证据在environment-01。未创建新Docker容器或卷。最终原35容器、21卷及停止状态精确保留；
owned UUID DB0、Qdrant collection0、本地模型停止。业务PG/旧RAGFlow本轮未启动或连接；无global prune/reset。
1670份历史小型收据/审核文件哈希复核未变，这是明确文件子集，不是所有旧数据完整未触碰声明。
604份本轮非私有文本产物扫描未发现已配置SecretStr/自有密码；私有test-admin.json明确排除，未做binary dump
秘密认证。没有费用账单或未知秘密全域证明。历史DB recovery仍PARTIALLY_VERIFIED。

## 回归、费用与失败保留

最终9 required gates全PASS：后端lint/format、配置mypy9文件、生成OpenAPI/TS一致、1243offline（464integration
deselected、2上游弃用warning），前端lint/type/72tests/build。build原有大chunk warning保留。
83focused通过；owned PG runtime2+safety2+foundation3=7通过；浏览器wrapper1通过驱动4Chromium流程。
之前的full-gates-final-01真实1failed/1241passed保留：新投影曾允许历史20CNY视图provider25；恢复历史24/2限制
后final-02通过。保留早期错误路径、参考审核draft、progress错表诊断及收据；均不得改写成功。
摄取RFC2616 READY附近的heartbeat StaleAttempt警告保留；最终durable READY/6735逐点核验成功，不宣称无竞态。

最终28个预留attempt：27COMPLETED（11Interpretation/10Generation/6Judge）、1Interpretation KNOWN_NOT_SENT。
无未决传输、无重派历史UNKNOWN、无充值/采购。实际usage98,628input/12,991output（cache hit12,800）；
保守预留101,050input/114,688output。RAG估算0.03933368CNY、Judge0.09871432CNY，合计**0.13804800CNY**；
风险预留**1.119604CNY**，共享上限5CNY，子包RAG3/Judge2不是可相加的新预算。**实际账单UNAVAILABLE**。
官方价格/alias已于发送前核对，原始响应哈希和计价revision留存；参考[DeepSeek官方价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。
估算使用收据usage与产品rate card，预留按保守高峰价，二者都不是Provider账单。
12新RAG回合与6Judge调用子限均耗尽；剩余金额不是下一轮自动运行授权。

## 下一轮优先级

1. 显式解决continue里的task角色与更换问题：保证模型输出合法typed decision，禁止丢弃fact/伪造历史或恢复UNKNOWN。
2. 处理“关键词说明段先扩展”占用追加预算；完整规范段作为结构组分配预算，携带可审计组来源，保留SHOULD/SHOULD NOT边界；先补两个反向控制。
3. 修复RFC2616 host段和IETF来源的Pack缺失；把检索消融与真实Generation改善分开，再测候选。
4. Judge用明确必要谓词与时序/主语/对象约束，检查支持性与推论过度拒绝；v3不得成为默认裁判。
5. 收集Owner真实非盲逐Claim/Aspect开发标签；独立Human Gold/正式校准仍按原冻结协议推进，不能由本轮AI或Owner初评替代。

本轮工程与有界Development工作已完成，已观察到局部执行覆盖和正向段落覆盖改善；完整SHOULD回答、机构/旧版
证据、Judge可靠支持性和科学认证仍未完成。复盘、原始证据、成本及失败全部保留。
