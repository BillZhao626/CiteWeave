# CiteWeave v0.3.0-rc.1 本地准备与V04交接

2026-10-12，基线338fa40，仍在本地`codex/v03-rc-readiness-v04-roadmap`。
Owner明确接受Candidate B的[受限产品合同](V03_BOUNDED_RC_CONTRACT.md)。
**PRODUCT_SCOPE_APPROVED** 与正式Human答案审查是两种不同决定；Human0/Judge未校准保持不变。
本轮准备预发布、复验工程与M0/M1，不使用任何历史付费余额。

| 身份 | 实际含义 |
| --- | --- |
| PRODUCT_SCOPE_APPROVED | Owner批准基础RAG、显式A0、Core/Workspace的有限范围，按合同限定环境/默认/语义与性能 |
| LOCAL_RC_PREPARED | Python0.3.0rc1、API/前端/UI0.3.0-rc.1统一预发布；源码构建wheel、锁/契约/静态前端和隔离安装验证；不是已发布0.3.0 |
| ENGINEERING_VERIFIED | 原392关键证据与本轮新入口复验分别绑定；缺失/失败不升级；具体最终结果见结构化状态 |
| REAL_MODEL_VERIFIED | 历史真实E5/BGE和有限原生FC协议闭环；本轮只有本地模型检索测量，新的付费Provider/Judge请求0 |
| RELEASE_NOT_AUTHORIZED | 不Push/PR/Tag/Release、不生产迁移、不激活A1/V2默认；正式公开版本仍0.2.0 |

本地源码HEAD、锁、构建和原始验证见[结构化状态](V03_RC_FINAL_STATE.json)。
[Release Notes](V03_RC_RELEASE_NOTES.md)、[M0/M1运行和测量合同](V04_M0_M1_HANDOFF.md)、
[ADR0051](adr/0051-local-prerelease-critical-ci-and-performance-baseline.md)说明实施与替代。

## 本地候选身份与部署

Python采用PEP440 `0.3.0rc1`；前端/API采用等价SemVer `0.3.0-rc.1`。
后台release.py提供API身份，页面直接读取package.json，生成OpenAPI/TS检查不放宽。
uv离线lock/sync已执行，只改变本项目版本条目，其余120包锁条目与338fa40逐对象一致。
wheel仅含src包，未包含私有/raw/模型材料，不是脱离源码目录即可部署的整套应用。
正式运行仍需要源码Prompts/前端/配置、已许可模型和LocalBlobStore。
前端build与API版本的安装烟测独立记录，最新正式0.2.0 Tag保持原样。

默认无Agent Runtime返回503；Conversation显式配置；V2/A1关闭，pool20/补齐false、
原scope/offset/Quote/Acceptance/账本及schema0015不改变。没有新Alembic迁移。
原升级备份/恢复与0015拒绝降级证据经本轮hash复核；新装烟测在自有命名空间验证当前候选。
业务库未启动/迁移。历史全DB恢复仍PARTIALLY_VERIFIED；不得以合成单KB恢复宣称任意业务回退。

## CI复验与失败保留

完整492项manifest来自338fa40：392关键、3历史专项PASS、97历史NOT_RUN。
本轮精确选择392，保留原收集顺序、检查missing/extra/skip；原三项专项未重跑时明确历史复用。
新owned PG/Qdrant/Redis服务、loopback显式admin、UUID/OID/marker库、唯一收据根与硬网络边界。
创建/清理均绑定容器ID/name/owner标签/image，临时服务使用tmpfs，原35容器/21卷不修改。

首次新入口存在观测模块循环导入，导致collection失败；已修复为observer惰性导入并验证fresh
process import。第二次342中341通过/1失败：排序导致module fixture的空表迁移断言变成末尾；
恢复原pytest顺序并加选择回归。第二次47产品通过、3support通过，但清理器因synthetic ledger-only
索引名而安全拒绝；已限定实际materialized目标，并保留所有存在外部集合的完整归属和未知集合拒绝。
失败被记录为失败；不能以47断言PASS说清理PASS。
最终ci-03在新的UUID服务环境实际342+47+3=392全部通过，关键skip0；完整退出清理通过，原35容器/21卷精确恢复。原始XML逐节点统计见状态，非关键分母/未运行不冒充本轮通过。

CI源码/manifest/hash、服务和模型身份、完整日志/JUnit/状态/清理均本地保留。
远程工作流配置已提供，但未触发或注册runner，**REMOTE_NOT_VERIFIED**。
长期broker故障/多worker压力、Linux真实模型全链、在线漏洞库/完整SBOM审核仍未验证。

## M1固定基线

沿用既有冻结六源snapshot、scope只含NIST/USGS；检索问题绑定原始两个实际proposal。
预先固定10次检索（2warmup/4serial1/4concurrent2），真实本地E5/BGE/Qdrant/PG，Provider0。
新增默认关闭的ContextVar观测；SQL SHA无参数、连接获取、fetch/JSON/ORM解码、Atom数量、
Pydantic span/Block几何/resolve、BM25/RRF、BGE queue/inference、Pack/Tool期限与CPU/RAM/GC。
GPU/网关资源为实际采样、进程数据与health峰值，不是kernel tracing。
失败不补样、不调deadline/pool/batch、不声称优化胜出；实际attempt表见最终状态/收据。
本轮固定10/10 OK；serial1四样本2485–3645ms，并发2四样本3803–4452ms。没有补样或调参。原付费USGS内部阶段缺失，根因仍UNDETERMINED。

测量阶段是包含关系，不能求和；fetch/解码合并阶段不伪称纯JSON解码，checkout包含pre-ping；
并发时GC为process-wide，有限采样不证明GC因果。观测开销尚未独立校准，不宣称生产p95/SLO。
M1已准备可复跑数据/模型/硬件/源码/配置合同，后续单因素优化须严格输出/权限/几何等价。

## 实际审核与取证

原`.runtime/evaluation/e5b/rc-20261012/view-03/`五格式完整包保持原始字节。
本轮根`.runtime/evaluation/e5b/rc-final-20261012/`包含新工程/测量收据及：

- `review-full-02/`：六槽全部真实input/raw/visible final/context/tool Trace，加本轮完整工程/性能证据。
- `review-lite-02/`：实际可见答案优先，所有六槽和原始context/tool Trace不截断；省去体积大的旁路诊断，
  加轻量Owner checklist、关键证据和same-execution-relation/原manifest/ZIP哈希。不是用Gold代替回答。

两者各有HTML、完整可读Markdown、JSON、hash manifest和portable ZIP；相同execution身份/原收据
哈希与原完整包关联。最终实际字节大小、逐byte哈希、确定性双构建、独立解压和便携浏览器校验见状态。
Owner已批准产品范围，答案正式Human审核仍PENDING，表单未填。

开发级Citation回归新增metadata provenance隔离：metadata.pages=3可验证实际Context字段，但
RFC2119答案的[E1]引用正文没有页数声明；metadata匹配不能自动升级为cited-span语义支持。
未改写原答案或历史AI判断，也未修改正式Gold/评分或生产Citation验证器。

真正需要后续Owner决定的是正式发布/默认、真实Human/Gold与校准，以及触及核心语义或业务环境
的重大选择。本轮普通安装、测试、修复、本地提交和自有资源恢复由Codex完成。
下一步按M0入口维护基线，依据M1数据提出有界单因素优化；不继续A1付费循环。

## 最终取证校验

Full约1.73MB/180哈希，Lite约0.76MB/30哈希；两次构建字节一致、独立解压逐byte一致，
Full/Lite及两份独立解压各一次实际浏览器（4工作流）链接/下载通过。新旧实际执行身份不变。
110份原RC显式allowlist哈希不变；1464份允许UTF-8文件未命中已知配置秘密，覆盖限制见安全收据。
最终30项交付focused回归通过。原106MB五格式包仍保持不变，未发布任何材料。
最后状态文件增加完成校验信息，包内保留打包时快照，避免把自身ZIP哈希写进自己的manifest。
