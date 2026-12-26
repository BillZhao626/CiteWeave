# CiteWeave 0.3.0-rc.1 · 本机阅读工作台评审稿

当前评审分支为 `codex/v03-local-reader-20261225`。正式版仍是 [v0.2.0](https://github.com/BillZhao626/CiteWeave/releases/tag/v0.2.0)。本次没有创建正式标签或发布版本。下方另存早期 Candidate B 的历史记录。

## 试用重点

- [比较报告和提案](LOCAL_READER.md)。从首页试读四份原创文件，按原文核对分组，依次比较两次会议与两个提案，再返回会议原文。可从待定条目直接核实相邻的决定。提案的署名不会变成会议采纳或标准生效的依据。
- 在导读里添加一至四份资料。支持可解析的 PDF、DOCX、XLSX、UTF-8 纯文本和 Markdown。用户可以修正文件选择、沿用问题、核查引用以及查找没有摘录的内容。资料格式会影响结构还原效果。
- [网络中断后核对提交](adr/0334-reading-receipts.md)。仍以工作区、原问题、文件顺序、父轮和原键共同核对。确认不到的结果会提示继续核对。另一窗口先提交时需用户决定是否继续。
- [本机入库恢复](adr/0337-local-recovery.md)。如处理服务中断并耗尽尝试，恢复服务后可为原件显式创建后续版本，保留失败记录。只对符合条件的本机版本开放。
- [CPU 启动](QUICKSTART.md#在-windows-上用-cpu-读自己的文件)。加 `-ReaderCpu -MeetingDesk` 启用上述试读，不需要提供商密钥。完整工作台仍需匹配的模型环境和另外的生成授权。

## 升级与使用边界

- 按[迁移说明](ARCHITECTURE.md#本机导读的证据与历史)先备份并在独立环境演练。当前迁移头为 0025。旧版后端可能不识别新版回执。关闭会议开关不需要修改数据库。不要混合部署新客户端和旧接口，或对真实数据强制降级。
- 两组示例为原创虚构资料，实测可用来检查界面、引用位置及版本恢复。它们无法证明任意材料上的总结质量、语义检索提升或生产并发容量。长文导读采用有限摘录。打开真实原文后仍要判断其是否支持结论。
- 本地摄取需要工作进程和索引服务。首次准备模型与依赖需要空间和网络。CPU 导读没有开放普通会话生成或 Agent 执行。已有严格评测、人工校准和发布审批要求仍然有效。
- 可在[持续集成](https://github.com/BillZhao626/CiteWeave/actions/workflows/ci.yml?query=branch%3Acodex%2Fv03-local-reader-20261225)核对具体提交的安装、离线测试和隔离服务结果。服务检查无需模型，无法替代实际入库与浏览器验收。

## 2026-10-12 历史记录 · 本地 Candidate B

2026-10-12。**PRODUCT_SCOPE_APPROVED / RELEASE_NOT_AUTHORIZED**。
最新正式公开版本仍为0.2.0。本地Python候选为 `0.3.0rc1`，SemVer/API/UI为 `0.3.0-rc.1`。
这是同一预发布身份的两个标准表示；未创建Tag/PR/Push/Release。

批准范围：[Candidate B能力合同](V03_BOUNDED_RC_CONTRACT.md)。包含已有上传/摄取/READY/恢复、
Hybrid/BGE、RAG/Pack/引用、多轮持久历史、显式授权的A0只读工具环、Agent权限/幂等/账本/Trace、
Evaluation Core和认证Workspace。适用环境和合成/真实模型证据限制随合同列出。

本轮变化：统一候选身份和锁/生成契约，固化392关键节点自动入口与完整492历史清单；
新增默认关闭的本地阶段观测和固定M1测量；轻量审核包含实际可见答案、证据、完整实际请求/工具
Trace与关联哈希。来源授权、原文offset/几何、排名、schema/head0015及最终Acceptance均未放宽。

A1自主多文档研究、V2全面启用保持EXPERIMENTAL_DEFAULT_OFF；Human0/Judge未校准。
本轮不调用付费Provider，历史余额不再使用。旧失败/UNKNOWN不修改、不重发。
原付费USGS超时根因仍未确定；本地观测过绑定期限/几何热点，不宣称已修复原付费失败。

安装与运行：锁定源码与依赖，从本地源码工作目录运行；Python wheel为候选身份构建验证，
不宣称单独wheel包含前端、Prompts、模型与部署资源。模型资源须按许可在项目内显式预置。
新装隔离Compose实际烟测与CI日志见[交付报告](V03_RC_FINALIZATION.md)。远程CI未触发。

升级前备份PG、原始blob、身份manifest；0015拒绝破坏性降级。无业务库迁移，
无schema变化，回退采用fix-forward或同套已验证完整备份/恢复。历史全DB恢复仍PARTIALLY_VERIFIED。
Linux/CPU-only完整模型链、长期容量、科学认证与在线供应链漏洞审核均未证明。
