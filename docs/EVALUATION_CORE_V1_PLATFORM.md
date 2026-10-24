# Evaluation Core v1.0 — 操作入口

## 真实质量批次（2026-10-24 本地接入）

同一 `/evaluation-workspace` 现在可选择保存的 quality42、quality50 与局部
quality54，查看完整任务、必要方面、合法终态、缺失、同题两版实际答案、引用、
实际 Context 和 Trace。quality50 虽从15/33增至16/33，但方面75/96降至72/96、
合法终态33/33降至32/33，因此拒绝晋级。描述性比较不证明单一代码因果。

导入只读取本机原始收据，独立保存 Core 输入与 ScoreRevision。正式语义分仍为
HUMAN MISSING；历史 AI_PROVISIONAL 与 MSS 的单例 Owner 决定分别展示。局部7题
不会拼入完整33题；无最终答案的任务保留缺失和分母。此功能不调用 Provider。

```powershell
.venv/Scripts/python.exe scripts/evaluation_quality_workspace.py --archive .runtime/evaluation/release-quality-20261017 --output .runtime/evaluation/e3/my-quality-view-01
# 已显式设置本机 CW_TEST_POSTGRES_ADMIN_URL 后，复用自有 UUID 库启动器：
.venv/Scripts/python.exe scripts/evaluation_workspace_server.py --projection .runtime/evaluation/e3/my-quality-view-01 --output .runtime/evaluation/e3/my-quality-session-01 --port 15203 --duration 600
```

输出目录必须全新；原始资料不存在时拒绝导入，不能用合成数据替代真实验收。
使用原有访问令牌登录。只允许登录写入，原始归档不通过 HTTP 公开。
新详情接口仍验证认证、workspace、索引、文件字节 SHA 和内部任务身份。
启动前保存 `database-owner.json`（仅 name/OID/marker）。提前停止时在该会话输出目录
创建 `stop-requested` 文件，等待进程自然退出并核对 `server-receipt.json` 的 REMOVED。
OS 强杀可能跳过清理；不可仅凭库名删除。验收记录保留首个强制结束会话的残留观察。
OpenAPI 为类型源；更改后运行 `scripts/export_openapi.py` 和前端 `generate:api`。
独立浏览器用例是 `playwright.quality.config.ts`，与历史 E2 的固定68回合用例分开。
设计、不可比较边界与回退见 [ADR0107](adr/0107-archived-product-runs-in-evaluation-workspace.md)。

以下为保留的 E0–E5 原有操作与审核流程。

平台入口为现有 React 的 `/evaluation-workspace`，后端 `GET /v1/evaluation-workspace`。需要配置的本地冻结投影和原有访问令牌，API 不提供原始目录或 Provider 请求下载。没有评测写 API；Human/Judge 审核通过本地绑定版本的 CLI 导入，再发布一个新只读投影。

## 一次完整操作

在仓库根目录，用锁定开发环境执行以下 PowerShell 命令。所有 output 必须是未存在的 `.runtime/evaluation/e3/` 子目录；示例名称再次使用需换成新名称。真实 E2 archive 是本机忽略文件，不随公开源码分发；不存在时不能伪造该复现。

```powershell
.venv/Scripts/python.exe scripts/evaluation_core.py run --output .runtime/evaluation/e3/my-regression-01
.venv/Scripts/python.exe scripts/evaluation_core.py compare --baseline .runtime/evaluation/e3/my-regression-01/experiment-view-baseline.json --candidate .runtime/evaluation/e3/my-regression-01/experiment-view-candidate.json --output .runtime/evaluation/e3/my-comparison-01
.venv/Scripts/python.exe scripts/evaluation_core_gates.py --output .runtime/evaluation/e3/my-gates-01
```

`run` 不重新调用生成模型，执行68项离线计划评分、原始历史拒绝回放、16项确定性 Agent 沙箱轨迹、两个标准比较和审核准备。原 execution、旧评分、已完成成本和540个 E2 JSON 文件 hash 保留。新 `score-*-1.json` / `score-*-2.json` 是 E3 新评分链，不是覆盖原 E2 成绩。`comparison-changed-rubric.json` 明确阻止混口径；`comparison-same-version.json` 是相同真实执行的同版配对校验，没有系统优化结论。

没有本机 E2 材料的公开安装可以运行 `pytest -q tests/test_evaluation_core_v1.py` 的原创工程控制，但不能重现真实 E2 archive 或声称新的模型成绩。

## 安全查看工作台

E3-Final收紧了启动准入：必须由操作者在进程环境中明确提供
`CW_TEST_POSTGRES_ADMIN_URL`（本机管理连接，database必须为`postgres`，不得有URL query覆盖；
包含凭据，勿输出、提交或放入截图）。缺失时拒绝启动，不从业务DSN回退。
启动器创建UUID库并核对本次OID/随机marker；只匹配UUID名称的现存库不能用于启动或删除。
普通FastAPI app配置evaluation root时也必须处于同一自有上下文；不要直接用业务app启动命令。
共享PG测试同样需要此变量。具体证据与失败恢复范围见
[数据库安全复核](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md)。
最新冻结projection与rubric/metric@2见 [最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md)。

本机原应用数据库停留在其原有迁移版本，直接启动完整产品应用可能触发既有自动迁移。因此 E3 提供一个复用同一 app 的隔离启动器，先创建自己的 UUID 数据库、关闭 Provider、限制 HTTP 写入，再展示冻结评测投影。启动和清理不会迁移配置数据库。

```powershell
docker desktop start --detach
docker start citeweave-m0-postgres-1
.venv/Scripts/python.exe scripts/evaluation_workspace_server.py --projection .runtime/evaluation/e3/my-regression-01 --output .runtime/evaluation/e3/my-workspace-session-01 --port 15203 --duration 600
```

在本机浏览器打开 `http://127.0.0.1:15203/evaluation-workspace`，使用已有访问令牌登录。不要把令牌写入文档、命令日志或截图。默认600秒退出，最大3600秒；提前停止使用输出目录中的 `stop-requested` 哨兵，结束后删除且仅删除该启动器拥有的 UUID 数据库，保存 server-receipt。PostgreSQL 的启动/停止仍由操作者管理；若原来停止，使用结束后停止同一个项目容器。Qdrant、Redis、Worker、模型均不需要启动。

已有适当业务环境也可配置 `CW_EVALUATION_WORKSPACE_ROOT`；这是显式选中一个 workspace.json，不是扫描忽略目录。原始 source/quote 审核应在本地 Gold HTML/JSON 包完成。

实际用户操作路径：

1. 登录并进入 Evaluation Workspace，核对真实 E2 68回合/60族、1Accepted/1UNKNOWN/66NOT_RUN；Synthetic Agent 独立标签。
2. 选择 `e2-normative-must`，查看逐项 layer、unit、分母、方法、缺失和展开的计算口径；物理引用与语义支持分开。
3. 在 Trace 查看 Dense/BM25、RRF/top20、BGE/Pack/context、必要组与丢失；失败类别 RRF_CUTOFF。
4. 在 Evidence 查看 source/version、DocumentVersion、block、精确 offsets 和 hash。这里没有提供原文或私有内容。
5. Human Review 显示 PROVISIONAL、输出可用性和待审；候选队列可跳转9项材料。
6. 版本身份查看 Dataset、原 Experiment、Execution、新 ScoreRevision、Rubric、审核引用与校准协议。
7. 展开 changed-rubric 对比，看到0可测配对与不可直接比较的原因。
8. 过滤 UNKNOWN，查看历史来源拒绝、没有 Generation/Acceptance、不能自动重试；其质量分母仍在计划中。
9. 选择 Agent、搜索 permission，查看 actual sandbox 轨迹、authorization 硬失败和工程标签；刷新页面重新读取冻结投影。

以上路径已在 production Vite build、真实 HTTP认证、隔离 PG、Chromium 上操作验证。断言没有 JS 错误、除登录外没有 POST，也禁止后端外部 HTTP dispatch。截图仅作为布局证据，不代替这些操作。最终运行/截图位置见 [验证](EVALUATION_CORE_V1_VALIDATION.md)。

## 审核与刷新

输出含可填写的 `human-form-actual.json`、`schema-human-import.json`、`review-plan-actual.json`、`gold-blind.html`、`gold-proposals.html` 和9项候选盲审包。空表的 reviewer/attestation/time/labels 刻意未填，不能直接通过校验。具体独立审核、批准、Judge 导入、批次统计和工作台刷新命令见 [E4 可执行交接](EVALUATION_E4_GOLD_JUDGE_READINESS.md)。

`workspace-refresh` 支持两人审核和第三人仲裁；保存新的 ScoreRevision、input-current、审核收据和 workspace.json。只有显式切换新 projection 才展示新状态，原投影不覆盖。分歧保留 UNCERTAIN；没有已校准 Judge 时仍为 PENDING。

没有实际输出的任务使用 `gold-workspace-refresh --workspace ... --packet ... --approval ... --output ...` 更新 Gold。它重放原批准收据，核对精确 task/proposed Gold 身份，仅保存新 Gold/投影，执行仍为 NOT_RUN，不生成答案评分。页面同时展示当前审核 Gold 与评分原输入 Gold；两者不同时需显式同版重评分。合成 RAG 审核不会增加真实 Human 计数。
