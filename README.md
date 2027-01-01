# CiteWeave

**追踪一项提案，核对两组数据，带着出处继续研究。**

本分支供评审 `0.3.0-rc.1` 的本机导读、对话状态与证据发布。最新正式版仍为 [v0.2.0](https://github.com/BillZhao626/CiteWeave/releases/tag/v0.2.0)。[试读指南](docs/LOCAL_READER.md) · [安装](docs/QUICKSTART.md) · [版本与迁移](CHANGELOG.md)

React / TypeScript / FastAPI / PostgreSQL / Redis / Celery / Qdrant

[![CI](https://github.com/BillZhao626/CiteWeave/actions/workflows/ci.yml/badge.svg?branch=codex%2Fv03-receiver-study-20270102)](https://github.com/BillZhao626/CiteWeave/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## 误码减少主要来自哪些包？

同一次接收机仿真中，打开频偏精校正后一共少错 541 位。把总表和分组表放在一起看，能发现其中 529 位来自残余频偏较大的 1,539 个包。这个分组用了仿真真值。换成接收前导能测到的量，还能提前找出值得精校正的包吗？

![在研究议题核查同一组接收机仿真的误码总数、分组贡献和个人判断](docs/assets/product/receiver-study.png)

[生成两份原始 PDF 和逐包数据](docs/QUICKSTART.md#生成接收机实验记录) · [核查分组与随机对照](docs/RESEARCH_WORKSPACE.md#哪些包值得精校正) · [仿真源码](scripts/ofdm_experiment.py)

研究议题里还能[用原表换一个分界，追到同一个包](docs/RESEARCH_WORKSPACE.md#从分组追到同一个包)。两个种子合计少错了 1,081 位，但 8,192 个包中有 1,725 个反而变差。逐行核算在本机浏览器完成，需要手动选列，默认关闭。

图中为 18 dB、种子 9257 的本机开发示例。读者选择两处原文并写下自己的判断。示例可离线复算，使用合成信号，未做硬件测试。

## 多发两次，效果就更好吗？

两张场测表把时延和送达率放在了不同位置。选择同一班次，确认哪些是前提、哪些要计算。工作台能把差多少和哪里不能直接比放在一起，点读数可以看原表。把提出方案的人、理由和会议里的备选项收进同一议题，再次回来时从书签继续。点「研究小结」可以看到哪些判断改过、哪些仍待复核。

![对照个人判断和会议草案，沿依据回到原文](docs/assets/product/research-issue.png)

[用六份原创 Word 文件试做一次](docs/RESEARCH_WORKSPACE.md) · [启动 CPU 研究工作台](docs/QUICKSTART.md#在同一议题里追踪会议和实测结果) · [配对与计算](docs/adr/0395-investigation-workspace.md) · [研究进度与版本保护](docs/adr/0396-research-progress.md)

示例中的机构、会议和数据皆为虚构。此入口要手动选择比较对象、核对条件并填写判断。运行全程无需云端回答模型。

## 提案写了三次，会上定了吗？

“最多重发三次”出现在一家公司的建议里。会议草案也写了 3。读到这里还差一步，得确认这个数是已选结果，还是候选值。

![从先前的厂商提案切回第八次会议草案，在原稿里核对备选值和待确认条件](docs/assets/product/guide-proposed-limit.png)

[从首页一起读四份原稿](docs/LOCAL_READER.md#用四问核对一次提议) · [Windows 安装与开关](docs/QUICKSTART.md#同时读提案和会议记录) · [选材和原文依据](docs/adr/0379-meeting-option-check.md)

四份 Word 文件是项目原创的虚构练习。使用本机 CPU 导读，用户逐轮决定参考哪些文件。上图中 “1” 和 “3” 都在备选清单里，现场人员还要确认是否需要额外重试。这个例子只说明对应格式的处理方式，不能代表任意文档上的问答效果。

## 从这次会议追问到上一次

“上次也提过这个问题吗？” 单看这句话，读者问的对象已经不在句子里。工作台可以顺着上次核对的短确认消息，回看两次会议的条件与后续安排。

![第三问加选上次的报告，在两份草案中核查同一个长度范围](docs/assets/product/guide-meeting-comparison.png)

[插问草案性质再回到技术问题](docs/LOCAL_READER.md#核对文件身份后继续原来的追问) · [从四份原创 Word 开始试读](docs/LOCAL_READER.md#从本次会议追问到上一次) · [在本机启用](docs/QUICKSTART.md#从空库试读会议和提案) · [试试只向一方追问理由](docs/LOCAL_READER.md#从两家意见追问到其中一家)

示例里的机构和会议均为虚构。使用 CPU 导读，依据段落和文档结构给出摘录与有限的中文解释，不需要生成服务。只有你选定并发送的问题才会写入阅读历史。未获采纳的建议和待核实的事项不能作为标准要求。

[两家为什么提出不同建议？](docs/LOCAL_READER.md#追问两家为什么这样建议) 一份提案先说做法，再列预期好处。另一份写着「为满足上述设计要求」。点开引用，核对它指的是前面哪几条。

[试读一份会议草案](docs/LOCAL_READER.md#在一条摘要下核对完整条件)，点开摘要旁的「看条件」，检查哪些人可以例外、哪几天适用、还有谁需要作决定。

## 追问「那时延方面呢」，仍只看刚才两家的方案

三份提案都谈了同一型号，提问只点名两家。一家从按下对讲键开始计时，另一家从设备唤醒后计时。点回答旁的段落，可以核对起点、统计方法和断线后的处理。

![仍然勾选三份文件，追问沿用两家署名和 TX7，列出五处原文](docs/assets/product/local-proposal-scope.png)

[生成三份虚构的 Word 提案，亲手复现四轮对话](docs/LOCAL_READER.md#从三份提案里只追问两家) · [本机启用方法](docs/QUICKSTART.md#可选的提案对读) · [选中旧回答继续追问](docs/LOCAL_READER.md#选中旧回答继续)

此例走本地原文抽取路径。文档和问题用于演示可核查的阅读流程，不能据此推断真实机构的主张或生成模型的准确率。

## 试读三份提案，再找回中途问过的问题

谁建议离场后当晚删除登记记录，谁主张一开始就不留姓名？在「夜读提案」里，三家都提交了方案，只有两家提出了能定位的隐私建议。

![两份提案的隐私建议与第三方的证据缺口](docs/assets/product/local-forum-privacy.png)

[打开试读步骤](docs/LOCAL_READER.md#三家提案里谁谈了隐私) · [查看共同议题](docs/assets/product/local-forum-topics.png) · [用原问找回当时的回答](docs/assets/product/local-past-questions.png)

用 `-ReaderCpu -MeetingDesk` 启动。首页选「试读三份署名提案」，确认文件与署名，发送「这几家分别提了什么建议？」。从「找共同议题」依次查隐私、预算和费用。最后点「搜索提问」，输入「隐私」，可以在新标签页核对那次提问和原文，当前草稿仍在原页。

### 读到一条建议就能追问理由

在建议旁点问号，先核对作者、版本和段落，再发送。即便已经聊到另一篇，也能回到当时那条建议。[用两家客运站的提案试一遍](docs/LOCAL_READER.md#从旧回答里选一条建议)

### 只记得文件时，按资料版本找回原答

两次都问“这份手册主要讲了什么？”，第一次约在东门，第二次改到了西门。在「搜索提问」里选手册 v1，只看当时读过第一版的回答。点开旧答可以核对原件，当前页保留未发送的草稿。[用两版手册和一张器材表复现五轮阅读](docs/LOCAL_READER.md#只记得文件也能找回旧回答) · [查看实际界面](docs/assets/product/local-edition-lookup.png)

## 从两次会议读到两家提案

第 17 次会议把 **48 小时**留待讨论，第 18 次决定试验 **72 小时**。这等于正式配置改成 72 小时了吗？

![从提案回到两次会议，右侧同时保留试验安排和正式时长待定的原文](docs/assets/product/local-meeting-return.png)

在 Windows 上按[启动说明](docs/QUICKSTART.md#在-windows-上用-cpu-读自己的文件)运行 `.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -Setup`。从首页试读「岛站通信」的四份原创 Word 文件，核对标题、会议编号和署名，选第 18 次报告先读。

1. 问「这次会议主要定了什么？还有什么没定？」接着问「跟上次比，告警上报有什么变化？」核对并确认要一起看的两份报告。
2. 问「两家公司的告警上报方案有什么不同？」切换到署名提案。问「会上采纳了吗？」时可以看见证据限度。
3. 问「回到刚才那两份会议报告，备用电源怎么定的？」确认文件，点击第 18 次报告的待定段，向上读试验安排。

关闭页面后也可以接着读。首问后点「保存分组 · 4 份」。重开时从首页回到最近的导读，核对原件后用回这组资料。哪怕上一问只用了某家提案，下一问仍能选回两份会议报告。

[试读、保存与重开](docs/LOCAL_READER.md) · [资料分组的实现](docs/adr/0335-confirmed-opening.md) · [入库失败后的恢复](docs/adr/0337-local-recovery.md)

三套试读均使用原创虚构资料。截图是实际工作台操作。导读按原文结构选取证据，用户可以核对并修改每次选择。试读无需生成模型或 API 密钥。

## 用两次会议纪要试读

Windows 电脑可用 `./scripts/m1.ps1 -ReaderCpu -Setup` 启动本机导读。无需独显和生成服务密钥。[查看环境要求和安装前空间检查](docs/QUICKSTART.md#在-windows-上用-cpu-读自己的文件)。

“这次跟上次比，主要改了什么？” 从首页点「试读两份会议纪要」，确认使用示例库。两份 Word 文档就绪后点「开始对读」，再发送问题。界面按同名章节并排显示原文，周六开放时间、预约人数和待定事项各有出处。

![河岸书房两次会议纪要的逐项对照与按原文计算的时长差](docs/assets/product/local-comparison.png)

接着试试「只看第一次会议，周六几点关门？」和「说错了，改看第二次。」从第一次的 16 时切到第二次的 18 时。追问「那最晚几点能进去？」可同时核对闭馆时间和提前停办的条款。点「查找原文」，输入「周六」，在本轮资料中检查哪些段落没有被直接摘录。[带图示例与边界](docs/LOCAL_READER.md)

入库需要本地索引服务。普通问答与 Agent 单独授权。

## 从技术回答回到原文

选择知识库与不可变文档版本，提问后从答案中的 Citation 回到 Evidence 原文，再定位 PDF 页与高亮。引用绑定授权的版本和精确区间。原文位置正确，仍须核对它是否支持相应结论。

![CiteWeave 工作台的答案、引用、证据原文与原始 PDF 并排核对](docs/assets/product/product-workspace.png)

## 多轮问答与上下文检查

在 Context Inspector 的「证据选择与引用」中，展开「模型实际收到的证据」可查看输入次序和已核验的示例分组。对照下方引用，可以分清模型拿到了哪些材料、回答最终用了哪些行。需要已授权的对话、可验证的观察记录与生成回执。旧记录缺少这些材料时界面会明确提示。[本分支的变更与限制](CHANGELOG.md)。

Conversation 保存会话范围与已发布 head，Turn 保存原始请求，Run 保存一次执行。后续问题通过有界历史选择和指代／省略解析形成当前查询，再重新检索文档证据。Relevant History 是实际声明相关的历史来源；Recent History 是近期候选，两者不等同。Working State 只继承实际存在且仍有效的结构化状态。

![真实第二轮追问：保留两轮问题、已接受结果和当前引用](docs/assets/product/multiturn-followup.png)

Context Inspector 分开展示历史候选、相关来源、近期来源、输入状态、解析结果和当前 Evidence。持久 Trace 提供已记录的查询与使用身份；可选本地观察记录只有与持久身份及请求／响应哈希核对后才展示细节，缺失或不可验证时明确标注。候选分支与近期归属属于本地观察。历史问题和状态帮助理解意图，历史答案不会成为本轮文档证据。

![Context Inspector：实际历史选择、解析查询与当前证据分开展示](docs/assets/product/context-inspection.png)

以上三张技术问答图片来自真实运行界面。新安装不包含图片中的语料或历史记录；RFC 9114 摘录归属见[第三方声明](THIRD_PARTY_NOTICES.md)。

## 架构

![CiteWeave 架构：查询与会话、Dense/BM25/RRF/BGE、当前证据、发布，以及入库与存储职责](docs/assets/architecture/readme-architecture.svg)

图由 [`scripts/generate_readme_architecture.py`](scripts/generate_readme_architecture.py) 生成，使用原生 SVG 文字与显式留白，避免 GitHub 交互式图表裁切标签。

PostgreSQL 是业务权威；Qdrant 是可重建索引；Redis 是可恢复的任务传输。逻辑 Document 与不可变 DocumentVersion 分开，索引只在持久 READY 提交后开放。同步 Conversation 查询不经过 Redis/Celery。详见[架构](docs/ARCHITECTURE.md)与[API](docs/API.md)。

## 工程能力

- **证据身份**：E5 Dense + BM25、RRF 融合与 BGE 精排生成有界 EvidencePack；引用解析授权来源版本、精确原文区间和 PDF 位置。
- **一致发布**：Acceptance 在同一事务发布答案、下一轮状态、Conversation head 和 Run 终态。UI 使用稳定幂等 key 恢复身份并读取持久结果。
- **可靠执行**：有界安全 retry、UNKNOWN 禁止自动重派、取消与过期结果 fencing；持久 Trace 支持诊断，恢复与 reconciliation 显式执行。至少一次执行保证有效结果幂等，取消不能保证停止上游计算。
- **并发事务**：Acceptance 复用 SQLAlchemy Session，避免同一 Transaction 递归 checkout 耗尽 Connection Pool；只读来源检查使用 PostgreSQL `SELECT … FOR SHARE`，保留来源修改与发布的锁约束。

本地合成 HTTP/PostgreSQL 工作量在并发 5 时，优化前后 p95 为 **2824.3 → 1943.7 ms（−31.2%）**，成功吞吐为 **1.919 → 2.925 workflow/s（+52.4%）**。模型、检索与提供商响应是合成的；这是指定工作量的观测结果。方法、失败分母与复现边界见[并发测量](docs/V02B_CONCURRENCY_PERFORMANCE_M3.md)。

## 质量验证

Memory M1 与 Retrieval R1 已封存为 **HOLD**，研究候选保持默认关闭。
[研究交接入口](RESEARCH_HANDOFF.md)提供真实失败、零新增推理诊断、关闭配置、恢复点与后续未运行实验；局部证据覆盖增加没有被表述为通用回答质量收益。

技术问答按实际检索路径核对必要原文经过召回、重排和选择后是否进入模型，再用真实答复核查条件、角色、结论和引文支持。跨文档比较、多轮和 Agent 研究保留各自的任务与证据分母。Evaluation Core 记录匹配输入、失败回合和历史正例，并分别保留开发评价、独立评审和发布验收结果。[质量收敛与验收标准](docs/V030_QUALITY_CONVERGENCE.md)

## 快速开始与验证

准备 Python 3.12、Node 22.20+、pnpm 11.19.0。在仓库根目录运行：

```powershell
git clone --single-branch --branch codex/v03-receiver-study-20270102 https://github.com/BillZhao626/CiteWeave.git
cd CiteWeave
python -m pip install uv==0.12.13
uv sync --frozen
pnpm --dir apps/web install --frozen-lockfile
uv run --frozen python scripts/check_release.py
```

安装需网络；检查本身无需 `.env`、服务、模型或 Key，覆盖后端 lint/format/离线测试、生成 API 类型一致性、前端测试/lint/typecheck/build 与文档链接。真实服务的隔离烟测使用 `uv run --frozen python scripts/smoke_release.py`。

Windows 11 / PowerShell 7 / Docker Desktop Linux containers / NVIDIA CUDA 12.6 的完整工作台使用 `./scripts/m1.ps1 -Setup`；该命令下载锁定模型并启动本项目服务。打开 [本地工作台](http://127.0.0.1:18080/)，使用本机生成的 admin token 登录。详细依赖、停止、集成验证和备份步骤见[快速开始](docs/QUICKSTART.md)。

默认 Conversation runtime 不开放新执行。真实会话需要服务器端匹配请求的有限调用/token/CNY/期限授权、校验过的 tokenizer、本地模型及提供商 Key；仅设置 Key 不会开放会话。真实生成会计费，公开 CI 不调用提供商。现有文档、Run、Trace 和检查页面可按授权读取。

## 发布与边界

最新正式发布仍为 **[v0.2.0](https://github.com/BillZhao626/CiteWeave/releases/tag/v0.2.0)**；此分支供研发评审，未创建新标签或正式发布。

此前获批的范围为 V03 Candidate B。当前分支增加的本机导读仍需单独评审。包标记保留 0.3.0-rc.1（Python 0.3.0rc1）。见[批准能力合同](docs/V03_BOUNDED_RC_CONTRACT.md)、[本地RC准备](docs/V03_RC_FINALIZATION.md)、[Release Notes](docs/V03_RC_RELEASE_NOTES.md)和[v04 M0/M1交接](docs/V04_M0_M1_HANDOFF.md)。A1/V2实验默认关闭，Human/Judge科学认证待完成。

本项目为个人独立实现和维护的证据 RAG。仓库不包含或再分发前雇主／团队内部代码、私有语料、专有文档或凭据，来源边界见[说明](docs/PROVENANCE.md)。本地回归、真实单例运行和引用定位不证明通用语义质量或生产容量；完整 Linux/CPU-only 模型部署及生产数据升级恢复尚未验证。

原创代码采用 [MIT](LICENSE)。模型、依赖和第三方摘录保留各自条款；完整标准 PDF、模型、数据库、索引及本地运行记录不随 Git 发布。参见[语料](docs/CORPUS.md)、[数据声明](docs/DATA_NOTICES.md)、[第三方声明](THIRD_PARTY_NOTICES.md)和[文档地图](docs/README.md)。
