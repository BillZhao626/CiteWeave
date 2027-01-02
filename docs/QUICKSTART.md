# 本地运行与复现

现有封存运行的零新增推理诊断、临时来源快照恢复和只读 PG 校验，见
[研究运行入口](RESEARCH_GIT_AND_RUN.md)。它们需要已有私有资产，不包含在新安装中；
不要用历史已封存启动器发送新请求。M1/R1 采用决定仍为 HOLD。

本页对应当前本地候选源码。最新正式发布仍为v0.2.0；Python 0.3.0rc1，frontend/API/UI 0.3.0-rc.1是同一受限预发布身份，未正式发布。见[能力合同](V03_BOUNDED_RC_CONTRACT.md)及[候选Release Notes](V03_RC_RELEASE_NOTES.md)。

## 选择评审分支

新工作目录可用下面的命令取回评审分支。若本机已有项目，请保留原工作树、分支、配置、数据库和原文，先确认正在评审的提交。升级前请阅读[迁移和历史兼容范围](ARCHITECTURE.md#本机导读的证据与历史)。

```powershell
git clone --single-branch --branch codex/v03-receiver-study-20270102 https://github.com/BillZhao626/CiteWeave.git
cd CiteWeave
```

## 安装依赖与离线检查

准备 Python 3.12、Node 22.20+、pnpm 11.19.0。在仓库根目录运行：

```powershell
python -m pip install uv==0.12.13
uv sync --frozen
pnpm --dir apps/web install --frozen-lockfile
uv run --frozen python scripts/check_release.py
```

依赖安装需要访问公开仓库。检查入口清空提供商 Key 与运行配置，启用离线模型标志，执行后端 Ruff lint/format、`pytest -m "not integration"`、PDF.js 资产与 notices、生成 OpenAPI/TypeScript 一致性、前端 typecheck/lint/Vitest/build 和文档链接检查。它不下载模型或语料，不需要 `.env`，不运行真实服务或提供商。

单独验证前端或后端时，可使用实际入口：

```powershell
pnpm --dir apps/web test
pnpm --dir apps/web lint
pnpm --dir apps/web typecheck
pnpm --dir apps/web build
uv run --frozen python -m pytest -q -ra -m "not integration"
uv run --frozen python scripts/check_contracts.py
```

## 隔离的真实服务烟测

需要 Docker Linux containers 与 Compose 2.24.4+。先完成上述前端构建，再运行：

```powershell
uv run --frozen python scripts/smoke_release.py
```

脚本使用现有 Dockerfile/Compose、新建临时项目和卷、随机临时凭据及内部网络；验证 PostgreSQL/Redis/Qdrant、迁移、API readiness、静态应用/PDF.js/原创手册和空队列 worker。再复用镜像切到 CPU 会议模式，核对认证、七套示例文件哈希、预览无写入、生成关闭和入库专用队列。它不读取本机 `.env`，不提交摄取或生成任务，不连接模型／提供商；结束后仅清理自身的隔离资源。首次镜像构建或拉取可能需要网络。

只检查 Compose 语法而不启动服务：

```powershell
docker compose --env-file .env.example -f deploy/compose.m0.yml -f deploy/compose.m1.yml config --quiet
```

`.env.example` 是占位符与安全默认值，不是部署凭据。不要运行会输出完整解析配置的命令分享凭据。

## 在同一议题里追踪会议和实测结果

使用本页的 [Windows CPU 环境](#在-windows-上用-cpu-读自己的文件)。先在新目录安装或备份旧库并[演练升级](ARCHITECTURE.md#升级和回退)。以下命令适用于仓库根目录的 PowerShell 7。先预览依赖，只在首次安装时用第二条。已有对应环境时直接用第三条。若复用可信的模型缓存，为各条命令附加相同的 `-ModelCache` 路径。

```powershell
.\scripts\m1.ps1 -ReaderCpu -ResearchDesk -Action Plan
.\scripts\m1.ps1 -ReaderCpu -ResearchDesk -Setup
# 再次启动
.\scripts\m1.ps1 -ReaderCpu -ResearchDesk
```

在[本机首页](http://127.0.0.1:18080/)使用本机生成的 `.env` 里的 `CW_ADMIN_TOKEN` 登录。打开[议题和场测示例](RESEARCH_WORKSPACE.md)，首轮选「一起读四份原稿」。第一次确认后会建库并索引文件。等文件就绪，再按「开始对读」。首页的「比较两份场测表」使用同一个示例库。

```powershell
.\scripts\m1.ps1 -ReaderCpu -ResearchDesk -Action Status
.\scripts\m1.ps1 -ReaderCpu -ResearchDesk -Action Stop
```

要试用[PDF 原页研究](RESEARCH_WORKSPACE.md#在原页上保留一项有条件的判断)，先完成安装并备份数据。用上面的参数停止试验实例，在该实例已生成的 `.env` 将 `CW_READING_PDF_AREAS_ENABLED` 设为 `true`，然后用同一组 `-ReaderCpu -ResearchDesk` 参数重新启动。导入 PDF 时还需勾选「PDF 原页研究」。默认关闭。关闭时保留新程序和研究服务，将该项改回 `false` 并重启。该模式只供本机查页、标记和核实，不能使用自动回答。旧版本不自动切换。[实现和回退](adr/0415-pdf-study-areas.md#兼容与验证)。

要[同时核对两份原页资料](RESEARCH_WORKSPACE.md#从两份-pdf-开始核对)，在已启用 PDF 原页研究的同一实例增加 `CW_READING_PDF_PAIRS_ENABLED=true`，重启并刷新。新开一个问题，选择同一资料库中的两份原页资料。无需开启题注或查找的其他实验开关。改回 `false` 并重启可停用新入口，保留原页研究和研究议题可继续查阅已收录的原件。

若要把个人判断带回自己的实验笔记，在开启双页研究的工作台打开「研究议题」，选一条已经保存判断的原图议题。点「抄录判断与原页位置」，核对文件名、工作区版本和框的位置，再点「全选文字」，按自己设备上的复制键。预览不会自动复制。两处标记即使在同一页，也可按左、上、右、下四条边分别找回。文件名里的版本字样和工作区的版本号可能不同。核查时请对照相同文件的 SHA-256 和 PDF 文件页码。

只带走你有权保留或分享的内容。抄录含个人原话和文件信息，保存到别处的文字不会随更正或撤回而更新。先确认载入的记录仍然有效。编辑中、原标记已经移除或无法确定选区时，先回到原件重新核对。详见[个人判断与原页](adr/0439-note-originals.md#把个人判断和保存当时的选区带到实验笔记)。

要[保留一页并读另一页](RESEARCH_WORKSPACE.md#在同一篇-pdf-里核对两处)，保留上述开关，在同一实例增加 `CW_READING_PDF_SPREADS_ENABLED=true`，重启并刷新。只选一份原页 PDF 即可使用。确认没有待核实的保存结果后，将新增开关改回 `false` 并重启可恢复此前入口。

若要[按个人笔记复算](RESEARCH_WORKSPACE.md#把算式和假设留在原图旁边)，保持原页研究与框选开启，另设 `CW_READING_PDF_ARITHMETIC_ENABLED=true`，重启并刷新。从已收录的原页标记进入「研究议题」。所选依据和数值须自行核查。保存结果确认后可将该项改回 `false` 并重启，旧笔记仍可读。

若常需在同一篇 PDF 的几处标记间往返，可在同一实例的 `.env` 另加 `CW_READING_PDF_SESSION_ENABLED=true`，同样重启。默认关闭。每次切换仍核对权限和文件。关闭该项并重新打开议题即可恢复逐次下载。详见[核对与回退](adr/0418-open-study-document.md)。

要在收录前[核对两段原文](RESEARCH_WORKSPACE.md#在收录前核对两段原文)，在同一原页研究实例设置 `CW_READING_PDF_CHECK_ENABLED=true` 并重启。用自己看见的词查找，点页码定位命中行。刚保存的选区可留在正文上方作对照。不要求开启原页线索。改回 `false`、重启并刷新可以停用，不会删除已保存标记。

第一次翻论文时想看[原页线索](RESEARCH_WORKSPACE.md#从原问找到第一处可核对的位置)，在已启用原页研究的实例另加 `CW_READING_PDF_LEADS_ENABLED=true`，按上面方法重启。它使用原问里的词和图表编号在本机找页。系统没有替你判定哪个数字可比。该项默认关闭，独立于同篇原件保持打开的选项。改回 `false`、重启并刷新页面即可停用。

这条路径包含 `-TraceContributions`。按[试读步骤](RESEARCH_WORKSPACE.md#看清上次核对后有哪些变化)核对几条判断，记下进度，再改写一条，重开时可以直接看到变化。新功能默认关闭，CPU 版不调用云端回答模型。停用前先结束或取消手头的编辑。改回原有启动组合时保留新程序与数据库。要继续查看议题，请重新开启研究工作台。

要试用[原文选段](RESEARCH_WORKSPACE.md#在原文里看见一条会改变结论的限制)，先用上面的安装命令生成本地配置，再按原参数停止实例。在该实例已生成的 `.env` 中设置 `CW_READING_SOURCE_CAPTURE_ENABLED=true`。默认关闭。仍使用上面的 `-ReaderCpu -ResearchDesk`。停止后将该项设为 `false` 并重新启动，可隐藏选段入口和卡片上的位置，已保存的原文和修订仍在。若终端也设置了同名变量，以启动时实际传给 Compose 的值为准。先备份，整套旧程序不能直接读取升级后的库，见[回退说明](adr/0403-reader-selected-passage.md#上线验证和回退)。

还想[按章节核对原话](RESEARCH_WORKSPACE.md#不知道原文用什么词)时，在同一 `.env` 中保留 `CW_READING_SOURCE_CAPTURE_ENABLED=true`，再加上 `CW_READING_SECTION_BROWSE_ENABLED=true`，按原参数启动。仅在单份 DOCX 阅读中提供入口，默认关闭。关闭第二项即可保留原文选段，已有议题不受影响。

要在已有条件原文上[复核未决事项](RESEARCH_WORKSPACE.md#同一个缩写可能指两组不同条件)，在同一试验实例的 `.env` 设置 `CW_READING_CONDITION_PASSAGES_ENABLED=true` 和 `CW_READING_DECISION_SCOPE_ENABLED=true`，按原参数重新启动研究工作台。两项默认关闭，无需外部模型。第一项只开通首问的条件原文，第二项允许在相同资料范围内核查未决表述。要停用新追问请将第二项改回 `false`，用当前应用重开已保存的记录。

### 生成接收机实验记录

先按[安装说明](#安装依赖与离线检查)准备 Python 开发依赖。在仓库根目录运行下面的命令，输出目录必须尚未存在。单独生成文件只用本机 CPU，无需启动服务、下载模型或设置 API 密钥。

```powershell
uv run --frozen python scripts/reader_walkthrough.py .\receiver-run --ofdm
```

打开 `OFDM-receiver-notebook.pdf` 看实验参数及误码计数，用 `OFDM-paired-audit.pdf` 按接收包追溯差异。另有六份 CSV 和两份 NumPy 数据供[复算](RESEARCH_WORKSPACE.md#哪些包值得精校正)。其中两份 PDF 引用同一批数据。请保留终端输出的 SHA-256 以及本次 Git 提交号。

要复现工作台画面，按上面的 `-ReaderCpu -ResearchDesk` 说明准备独立实例及本地向量模型。按相同参数停止，在该实例的配置中将 `CW_READING_PDF_AREAS_ENABLED`、`CW_READING_PDF_PAIRS_ENABLED` 设为 `true`，重新启动。在同一资料库先后添加两份 PDF，各自勾选「PDF 原页研究」。保留其他原始数据用于本机计算。按[核查步骤](RESEARCH_WORKSPACE.md#哪些包值得精校正)打开、框选和重开。若要关闭试用入口，恢复这两项的原值并重启。已有标记与材料仍在，需要同一功能配置才可继续核查。

若要对照逐包记录，同时开启 `CW_READING_PDF_ARITHMETIC_ENABLED=true` 并重启刷新。保留 `OFDM-paired.csv`，从已保存的议题点「核对逐行数据」。[从分组追到同一个包](RESEARCH_WORKSPACE.md#从分组追到同一个包)演示改分界、查看反例和选回原表。还可以[保留一段和全表相反的结果](RESEARCH_WORKSPACE.md#保留一段和全表相反的结果)，重开后直接复算这段。两次测量分开保存时，试试[核对两份表](RESEARCH_WORKSPACE.md#复测时哪些记录真的能比)，用两张可手算的小表看哪些记录不能比。保存前请先检查汇总能否写入工作区。关闭这项后，已保存的明文笔记仍可读。

### 核查一次可复算的链路实验

从仓库根目录执行以下命令。使用上面安装步骤所含的开发依赖，指定一个不存在的新目录。

```powershell
uv run --frozen python scripts/reader_walkthrough.py .\my-link --link
```

生成一份 PDF 图表和一份 Word 计数记录。文件内容由本机按位仿真生成。阅读时使用上面的 `-ReaderCpu -ResearchDesk`，先按同一配置停止实例，在本地生成的 `.env` 中设置以下选项并按原配置重启。修改已存在的项，不要重复追加。

```dotenv
CW_READING_PDF_AREAS_ENABLED=true
CW_READING_PDF_CHECK_ENABLED=true
CW_READING_PDF_SESSION_ENABLED=true
CW_READING_TABLE_DISCUSSION_ENABLED=true
CW_READING_TABLE_READOUT_ENABLED=true
```

[从三次提问、核对原图到写下个人判断](RESEARCH_WORKSPACE.md#用有限样本判断链路是否可靠)。仅本地导读，无需生成模型密钥。首次安装和建立索引仍需要前述依赖与本地向量模型。五项均可改回 `false`、重启并刷新，原有议题与文件不会因此删除。

### 在一份实验报告里比较两种信道

若想从一个条件找起，可以在上面的研究工作台配置里另行打开这两个实验选项。两项均默认关闭。

```dotenv
CW_READING_SAME_FILE_ENABLED=true
CW_READING_AUTHORED_COMPARISONS_ENABLED=true
```

重新启动，在同一个导读中只勾选仿真生成的 Word 记录。先问「这份 BPSK 实验比较了什么？」，再问「在 6 dB 时，两种信道的误码率分别是多少？」。点每处原文标记，检查试验对象、信噪比和误码率，再用原表的错误比特数复算。生成的示例属于仿真，不支持外场覆盖结论。

工作台展示的是作者原段。正文里有多个候选时可能需要你进一步指定对象。关闭第二项即可退回原有的同篇读法，两项都关则退回默认文件范围检查，重开已有阅读请继续用支持新记录的构建。参见[依据、限制和回滚](adr/0425-author-comparison.md)。

### 把原表和原图放在同一条个人判断里

使用上面的原图、原表和研究工作台设置。停止实例、备份数据并升级到配套构建后，在实例的 `.env` 增加 `CW_READING_FIGURE_NOTES_ENABLED=true`，重新启动。该项默认关闭，需要数据库迁移到 `0031`。

1. 在 Word 记录里找原表，将误码率及错误比特数所在的表收入一个文字议题。
2. 在 PDF 原页上框选曲线和原计数，把标记收到一个原图议题。
3. 打开「研究议题」，从文字议题旁边点「图文核对」。选择原图议题，点「并排看这组原图」，选好要保留的标记。核对相同信噪比下的试验次数，再写下判断。仅在自己已核对两边后勾选确认。
4. 重新打开时用「继续图文核对」回到记录。可修改或撤回个人判断，原来两份议题保留。这里不自动识别两个文件是否同一实验，判断不进入模型回答。

将最后一个开关改回 `false` 并重启即可隐藏入口。保留数据库，已有判断时不要降级库表。见[图文判断与回退](adr/0427-research-pairs.md)。

## 从空库试读会议和提案

在满足[Windows 本地运行条件](#在-windows-上用-cpu-读自己的文件)的仓库根目录，选择这一组启动参数即可试读风港无线。首次安装执行前两条。已有同一套 CPU 依赖和模型文件可直接用第三条。复用自己信任的缓存时，在每条命令上加相同的 `-ModelCache` 路径。先停止同端口上的其他工作台。

```powershell
.\scripts\m1.ps1 -ReaderCpu -GuidedReview -Action Plan
.\scripts\m1.ps1 -ReaderCpu -GuidedReview -Setup
# 再次使用已有安装
.\scripts\m1.ps1 -ReaderCpu -GuidedReview
```

在[首页](http://127.0.0.1:18080/)登录。看到「告警该重发几次？」后，按[六个问题的试读步骤](LOCAL_READER.md#从本次会议追问到上一次)操作。只有「我的资料」和早期示例时，核对是否启动了新版本 API 和网页、是否用了上面的开关。预览后可以取消。确认后资料会写入本机，已有相同版本可以复用。看不到「试读下一问」时也可以手动选择文件和输入问题。

```powershell
.\scripts\m1.ps1 -ReaderCpu -GuidedReview -Action Status
.\scripts\m1.ps1 -ReaderCpu -GuidedReview -Action Stop
```

开关默认关闭，组合启用会议与提案、历史引用、条件核查、章节与问题导读。不会启用生成、人工版式或本地译注。关闭时保留当前可读旧记录的程序，用原来的启动组合重新启动。已有新格式记录的库不能直接切换到无法识别其版本的旧程序。[字段和回退](adr/0372-guided-review.md)

## 加问文件身份

完成上面的 CPU 安装后，先用原启动方式停止旧进程。要试验题头、正文归属和短暂切题后的回返，在同一安装中运行以下命令。

```powershell
.\scripts\m1.ps1 -ReaderCpu -SourceRoles -Action Plan
.\scripts\m1.ps1 -ReaderCpu -SourceRoles
```

该选项包含上面的跟读能力，默认关闭。不需要为已有文件重复入库。[把核对文件的追问插在两次讨论之间](LOCAL_READER.md#核对文件身份后继续原来的追问)。停止可用 `-ReaderCpu -SourceRoles -Action Stop`。恢复原选项请保留当前版本程序，移除 `-SourceRoles` 并用原参数启动。打开旧答不依赖开关。[适用条件和回退](adr/0373-source-roles.md)

## 同时读提案和会议记录

首次安装请先看 [Windows 环境、磁盘检查与缓存](#在-windows-上用-cpu-读自己的文件)。在新的项目目录、依赖准备好且没有旧实例占用服务时，可直接启用四份示例。

```powershell
.\scripts\m1.ps1 -ReaderCpu -TraceContributions -Action Plan
.\scripts\m1.ps1 -ReaderCpu -TraceContributions -Setup
```

在首页选「一起读四份原稿」，按[四问试读](LOCAL_READER.md#用四问核对一次提议)检查从提案切到会议记录时会引用谁的原话。安装需要本机索引模型和基础服务，试读无需生成服务凭据。默认未开启本功能的工作台不显示该入口。

已安装本机 CPU 版并停止原实例后，在仓库根目录执行下列命令。此前使用自选缓存、紧凑安装等选项时请同时保留。

```powershell
.\scripts\m1.ps1 -ReaderCpu -TraceContributions -Action Plan
.\scripts\m1.ps1 -ReaderCpu -TraceContributions
```

此选项默认关闭，包含 `-SourceRoles`。请用同一版本的 API 和前端。[生成一份提案和一份纪要](LOCAL_READER.md#核对提案是否获批)，核实提案中哪些建议已通过，哪些仍待评审。停止请用启动参数加 `-Action Stop`。保留当前程序并去掉 `-TraceContributions` 可恢复以前的新建行为。[格式限制与历史兼容](adr/0376-contribution-trace.md)

## 在 Windows 上用 CPU 读自己的文件

适合比较文件、查看依据和追问。需要 Windows x64、PowerShell 7、Python 3.12、Node 22.20+、pnpm 11.19.0 和 Docker Desktop 的 Linux 容器。无需 NVIDIA 驱动或模型服务商密钥。首次安装需要网络。

在仓库根目录先看模型文件缺多少，再安装和启动。

```powershell
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -Action Plan
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -Setup
```

`-MeetingDesk` 是可选的会议阅读入口，开启会议报告和署名提案两个功能。省略时保留普通导读和两份纪要的示例。除下列命令外不需编辑配置文件。

第一条只检查本地文件，不安装依赖。空缓存的 `missing_bytes` 为 514965546，约 491 MiB，对应 14 个文件。还需为 Python 和前端依赖、容器镜像、原件及数据库预留空间。已有缓存时，给两条命令都加 `-ModelCache "D:\Models\hub"`，将示例路径换成你信任的 Hugging Face Hub 缓存目录。之后使用同一参数启动和校验。默认缓存位于项目下的 `.cache/huggingface/hub`。校验发现文件变动会停止，请先检查缓存。

打开[工作台](http://127.0.0.1:18080/)，用本机生成的 `.env` 中的 `CW_ADMIN_TOKEN` 登录。仅在自己的电脑上使用此凭据。看到「本机导读 · CPU」后，可以[试读两份报告和两份提案](LOCAL_READER.md)、[对读三份署名提案](LOCAL_READER.md#三家提案里谁谈了隐私)、试读日常纪要或新建资料库。只有点确认才会上传示例到本地服务。

启动后可分别检查服务、停止、复核依赖和文件，再用现有安装启动。

```powershell
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -Action Status
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -Action Stop
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -Action Verify
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk
```

希望减少 CPU 模式导入时的内存占用，可以在上述命令上统一加 `-CompactReader`。这是可选项，只能与 `-ReaderCpu` 一起使用。按默认方式安装更适合已有 CUDA 环境。紧凑入口要求项目锁定的 CPU 版 PyTorch 与相同的分词器和权重。已有 CUDA 版时保留原安装，省略这个参数。先核对缓存再启动，例如在已安装好独立 CPU 环境时运行

```powershell
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -CompactReader -Action Plan
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -CompactReader -Action Verify
.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -CompactReader
```

切换前先按原方式执行 `-Action Stop`。缓存目录和启动参数在同一次运行、检查和停止时保持一致。[两种 CPU 路径的取舍](adr/0348-compact-reader.md)

需要按上一答的引用追问原文时，可在启动和后续管理命令中另加 `-LinkedSources`。例如安装完毕后执行 `.\scripts\m1.ps1 -ReaderCpu -MeetingDesk -LinkedSources`。这个可选项只在 API 打开 [上一答原文核对](adr/0340-previous-answer-originals.md)。普通分组与保存功能不需此参数。关闭后保留兼容的客户端和读取服务。

如需从已引用的例外核对新数值，可另加 [`-CheckConditions`](LOCAL_READER.md#从原文核对数值条件)。

若要指定较早的回答作为追问对象，可将 `-LinkedSources` 换成 `-ReplyToAnswer`。请先看[使用方法和旧库兼容范围](LOCAL_READER.md#选中旧回答继续)。

### 可选的提案对读

只想试试内置示例可以继续用 `-ReaderCpu -MeetingDesk`。要只看点名的几家、保留型号并追问原文，请在 API 和前端都升级后选择 `-CompareAuthors`。此选项包含 `-MeetingDesk` 与 `-LinkedSources`。它只在 API 为署名对读打开 `CW_READING_PROPOSAL_SCOPE_ENABLED`，不增加模型或修改工作进程。首次从空目录安装时给启动命令加 `-Setup`。已有服务请先按原参数停止。使用自选缓存或紧凑模式时，后续命令保留相同选项。

```powershell
.\scripts\m1.ps1 -ReaderCpu -CompareAuthors
```

接着[生成三份原创提案，完整走一遍四问](LOCAL_READER.md#从三份提案里只追问两家)。希望明确指定历史回答、核对条件及范围时可以加 `-ReviewEvidence`。也可以单独使用 `-ReaderCpu -MeetingDesk -ReviewEvidence`，沿用原来的提案范围。各选项默认关闭。

结束后用同一配置停止。下例对应上面的启动命令。

```powershell
.\scripts\m1.ps1 -ReaderCpu -CompareAuthors -Action Stop
```

已使用环境变量控制提案范围的部署仍按原设置工作。独立的 `CW_READING_PROPOSAL_HEADINGS_ENABLED` 仅用于[满足条件的单条小节](adr/0352-proposal-sections.md)，此演示不需要打开。停用新写入不会删除历史。写过新记录的数据库需要[兼容读取器](adr/0359-signed-positions.md)，整套降级使用升级前的备份。

### 可选的理由追问

适用于[两份带编号清单的提案](LOCAL_READER.md#追问两家为什么这样建议)。先停掉当前实例，升级前端和 API，保留升级前的数据库及原件备份。使用以下配置启动。

```powershell
.\scripts\m1.ps1 -ReaderCpu -ExplainProposals
```

该配置包含 `-CompareAuthors` 和 `-ReplyToAnswer`，在服务端开启 `CW_READING_PROPOSAL_REASONS_ENABLED`。默认关闭。入库照常需要本机嵌入模型。理由来自原件，追问不调用外部生成服务。退出时执行以下命令。

```powershell
.\scripts\m1.ps1 -ReaderCpu -ExplainProposals -Action Stop
```

要试用[给原因划线的对照](LOCAL_READER.md#同一句里的原因和时间)，把启动和停止命令中的 `-ExplainProposals` 都换成 `-CheckReasonScope`。这个选项已包含理由追问，另外为 API 开启 `CW_READING_REASON_CLAUSES_ENABLED`。仅开启原选项仍使用旧判定。切换前等待处理结束并停掉当前实例。[记录兼容与回退](adr/0368-cause-clauses.md#限制和回退)。

无新增数据库迁移。写入提案依据后，请保留能读取新记录的版本。停用新写入和整套降级的区别见[兼容说明](adr/0364-proposal-rationale.md)。

切换模式前先等任务结束，用当前模式的停止命令关闭服务。两种模式共用数据与端口，不要并行启动。切回完整工作台前按下节安装需要的完整模型。CPU 导读会保留已提交的阅读记录，关闭生成问答、Agent 和新评测执行。已排队的评测需由完整模式的工作进程处理。

在 Windows 上已核对固定 CPU wheel、最小模型文件集、真实入库、六轮跨文件试读、五轮日常纪要回查、失败恢复和 Compose 配置。该试验复用了同版本的其他依赖。首次从空机联网安装全部依赖和在其他硬件上的耗时仍待验证。参见[实现边界](adr/0316-cpu-document-reader.md)。

## 可选的章节选读

使用[步道试验的虚构报告](LOCAL_READER.md#试验报告里的结论能用在哪些场景)，可以先核查两种设置的测量差异，再沿用上一答确认适用条件。按上面的 Windows CPU 准备步骤操作，启动与停止都使用同一组参数。

```powershell
.\scripts\m1.ps1 -ReaderCpu -CheckReasonScope -ReviewEvidence -SectionGuides -Action Plan
.\scripts\m1.ps1 -ReaderCpu -CheckReasonScope -ReviewEvidence -SectionGuides -Setup
.\scripts\m1.ps1 -ReaderCpu -CheckReasonScope -ReviewEvidence -SectionGuides -Action Stop
```

演示时在第二条与第三条命令之间使用工作台。已有环境按上文正常启动流程，不用重复安装。章节选读默认关闭。它使用可核查的 DOCX 原段，不改变文件的登记身份，不联网生成总结。升级和回退时保留能读取新记录的前后端，见 [兼容范围](adr/0369-evidence-sections.md#取舍与恢复)。

如需试用[按问题选择原文](adr/0370-question-evidence.md)，把三条命令中的 `-SectionGuides` 一致替换成 `-QuestionGuides`。它包含章节选读。此选项默认关闭。试验范围包括有原文对照和限制条件的报告、可逐项对应的会议记录及部分有两层表头的数值比较。请核对具体条件。文件格式或主题不匹配时仍可能只显示原段或要求补充信息。换回旧策略时，先用原参数停止，再去掉新开关启动同一版程序，避免旧程序误读新记录。

## 完整工作台的 Windows 环境

前提：Windows 11、PowerShell 7、Python 3.12、Node 22.20+、pnpm 11.19.0、Docker Desktop（Linux containers）及兼容 CUDA 12.6 的 NVIDIA 驱动。参考机器为 16 GB RAM / 8 GB VRAM。首次安装需要网络及模型/依赖磁盘空间；完整 CPU-only 或 Linux 模型部署尚未验证。

```powershell
.\scripts\m1.ps1 -Setup
```

该脚本安装锁定依赖和 E5/BGE 模型，构建前端，启动本地模型 gateway、PostgreSQL、Redis、Qdrant、API 和 worker，并执行迁移。`experiments/bootstrap.py` 为首次安装生成随机本地配置，不覆盖已有 `.env`。

| 服务 | 本机 loopback 端口 |
| --- | --- |
| 工作台 / API | 18080 |
| 本地模型 gateway | 18081 |
| PostgreSQL | 15432 |
| Redis | 16379 |
| Qdrant | 16333 |

打开[工作台](http://127.0.0.1:18080/)，使用本机 `.env` 的 `CW_ADMIN_TOKEN` 登录。不要把 token 发送到 issue、日志或前端构建变量。新安装是空知识库；创建知识库、上传 `apps/web/public/original-handbook.pdf`，等待 READY 后可检查文档、结构和原文。

也可以从首页直接点「试读两份会议纪要」，预览后确认使用示例库，等待两份 Word 文档就绪。点击「开始对读」并发送问题，再试试逐项比较、纠正范围和引用回查。详见[试读指南](LOCAL_READER.md)。示例库与同名个人库分离。导读使用本地提取与计算，不调用外部生成服务。

首页「本机导读」可以新建资料库或选择已有资料库。知识库管理位于 `/library`。进入工作区只携带可编辑的草稿，发送前确认版本和范围。导读与业务会话的历史彼此独立。

真实生成使用自己的 `DEEPSEEK_API_KEY`，在启动终端配置后执行：

```powershell
.\scripts\m1.ps1 -Action Up
```

该命令把本地配置传入服务，但不创建 Conversation 执行授权。真实生成和模型评测可能计费；公开 CI 不执行它们。没有 Key 时可读取已有文档和 Run，但无法获得新的真实生成答案。

状态与停止：

```powershell
.\scripts\m1.ps1 -Action Status
.\scripts\m1.ps1 -Action Stop
```

Stop 保留数据卷和原文。升级前同时备份 PostgreSQL 与 `.runtime/blobs`；不要删除卷模拟升级成功。

## 公开技术语料

```powershell
uv run --frozen python scripts/fetch_public_telecom.py
```

脚本从官方来源获取固定版本并检查哈希，保存到忽略目录 `.runtime/private/public-telecom`。官方字节变化时先检查版本，不关闭校验。来源、归属与使用条款见[语料](CORPUS.md)和[数据声明](DATA_NOTICES.md)；原始标准与图片中的历史记录不随 Git 下载。

结构化标准上传需要显式参数，API 示例为：

```text
POST /v1/knowledge-bases/{kb_id}/documents
  ?filename=rfc9114.pdf
  &license=permission-held
  &ingestion_profile=telecom-protocol-pdf-v1
Content-Type: application/pdf
Authorization: Bearer <your-local-admin-token>
Idempotency-Key: <a-new-unique-key-for-this-upload>
Body: official PDF bytes
```

`license=permission-held` 是调用者持有适用许可的声明，须先核对 RFC 的 IETF Trust 或 MQTT 的 OASIS 条款。结构化路径上限为 32 MiB / 600 页；普通 UI 兼容上传上限为 10 MiB。等待持久 READY，再在 Documents/Structure 检查章节、Parent/Child 和原文 span；结构化查询使用 `telecom-structural-v1`。

产品图片中的回答使用 `answer-telecom-consistency-v1`。显式选择相同 prompt 时，可在本机 `.env` 配置以下非秘密字段并执行 Up：

```dotenv
CW_TELECOM_ANSWER_PROMPT=answer-telecom-consistency-v1
```

默认仍为 `answer-telecom-v1`。该设置不改变旧 Run，也不保证生成文字与图片相同。

## 会话执行与检查页面

`/health/ready` 只表示数据库可读且 API 启动迁移已执行，不表示模型或 Conversation runtime 已开放。

当前多轮执行要求服务器端 `CW_CONVERSATION_RUNTIME_POLICY` 精确绑定 workspace/Conversation/请求、绝对期限及有限 calls/input/output/CNY；`CW_CONVERSATION_TOKENIZER` 指向 hash 校验的官方离线 tokenizer，并需本地 E5/BGE gateway 与提供商 Key。没有通用默认授权或公开 grant API；仅设置 Key 不会开放会话。policy 结构由 [RuntimePolicy](../src/citeweave/conversation_runtime.py) 定义，旧授权不可复用。

已有记录的 Ask、Run/Trace、Publication 和 Context 检查不调用生成提供商。Context 的候选与引用解析细节依赖可选本地观察记录；缺失或核对失败显示明确可用性状态，持久查询与当前 Evidence 仍单独读取。Operations 仅执行有界服务探测。路由与读取契约见[API](API.md)。

## PostgreSQL 回归与恢复

涉及历史选择、发布、授权、取消或并发锁的修改，在本机 PostgreSQL 管理员配置下运行隔离集成测试；测试创建/删除自身 UUID 命名数据库，不直接迁移已有应用数据库。必须先确认配置指向 loopback PostgreSQL。

```powershell
$env:CW_RUN_INTEGRATION = "1"
uv run --frozen python -m pytest -q tests/test_conversation_postgres.py tests/test_conversation_runtime_postgres.py tests/test_context_inspection_postgres.py tests/test_runtime_reliability_postgres.py
```

数据库凭据由本机环境／配置提供，不写进命令、仓库或报告。上述测试使用合成数据和受控提供商传输，不能证明真实模型质量。其余受影响集成模块与完整方法见[可靠性](V02B_RUNTIME_RELIABILITY_M1.md)、[可观察性](V02B_OPERATIONAL_OBSERVABILITY_M2.md)及[并发测量](V02B_CONCURRENCY_PERFORMANCE_M3.md)。

只读恢复检查：

```powershell
uv run --frozen python scripts/reconcile_conversations.py --workspace <workspace-uuid> --limit 32 --inspect
```

去掉 `--inspect` 会显式执行过期持久状态 reconciliation，须由操作者决定；不会自动调用提供商或重派 UNKNOWN。

API 启动执行 `alembic upgrade head`，当前唯一 head 为 `0023`。首次初始化与重复迁移由隔离烟测验证；历史迁移不重写，已有生产数据升级／备份恢复尚无完整验证。回归、恢复测试和物理引用校验不构成生产 SLO 或通用语义质量认证。

DOCX 支持显式 `docx-structure-v1`、`docx-structure-v2`、`docx-structure-v3`，XLSX
支持 `xlsx-structure-v1`，单文件最大 32 MiB。原生段落、表格与单元格引用按文档
部件及结构定位。DOCX 数学源可回查已恢复的原生表达式，未恢复的对象和缺失
内容单列。PPTX 原生导入尚未实现。原生配置在发送前拒绝未授权的外部模型请求。

原创 DOCX 和 XLSX 夹具已通过真实 PostgreSQL、Qdrant、本地检索和原件 API
验收。完整 TS 38.212 v19.4.0 Word 在此前获准的本地隔离验收中达到 READY。
3GPP 问答实证按具体任务和运行身份保留，正式独立评价待完成，源材料仍遵循
各自的本地处理和分发许可。[Office 数学源及本地能力](adr/0121-source-formulas-and-explicit-local-research.md) · [3GPP 开发验证](V030_RFC_AND_3GPP_TRANSFER_REPORT.md)。
