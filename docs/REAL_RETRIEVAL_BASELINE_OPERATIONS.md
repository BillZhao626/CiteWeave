# Real retrieval baseline operations

本轮入口为 `scripts/real_retrieval_baseline.py`，固定读取最新 Dataset v6 与33题
`retrieval-baseline-inputs.json`。任何一个授权 SHA 不匹配即拒绝执行；不能改用旧
v3/v4/v5 数据。原始输入与评分标签分开，`execute` 不接收 Gold。摄取采用产品
`catalog.upload` → `run_ingestion`，包括真实 lease/fence、canonical、Chunk、
Parent/Child、BM25、E5、外部写入及 READY/PUBLISHED 提交。没有另建摄取/检索平台。

运行目录必须为 `.runtime/evaluation/retrieval-20261016/` 下的新目录，不能覆盖
既有结果。父目录需有本轮明确验证的 `sources.json`、`environment-01/verified.json`、
`test-admin.json` 和 `qdrant-owned.json`。配置只读已证明归属的 loopback 测试服务，
不得从项目业务 DSN 推导连接。首次环境恢复须记录容器/卷清单，核对既有 owner label、
完整容器ID、image、实际端口与原状态；所有旧 RAGFlow/业务容器保持停止。

复跑必须使用新的会话父目录、重新生成的环境绑定和新 UUID 数据库。不要将本轮已经
停止服务后的端口或 READY 收据直接作为新会话的在线证明。已有环境辅助代码
`evaluation_a13_environment` 可显式绑定新 RUN 和已验证 OLD 记录；它只启动两个
归属已核验的测试容器和单独的隐藏模型进程。日志不打印凭据；不得复制完整数据库URL
到终端。新模型进程按 PID、创建时间和命令 SHA 记录归属。

主脚本在 `owned_database` 上执行既有 Alembic 迁移，创建独立 KB/DocumentVersion。
八份 PDF 各读取实际 PG、canonical blob、结构/Chunk 和 Qdrant payload/count。
支持的 Parser/Profile 为显式 `telecom-protocol-pdf-v2`，旧默认不变。原始来源范围
经 `project_clause`/`EvidenceResolver` 投影；映射报告保留全部110范围和AND/OR。

基线顺序为3题Smoke、完整33题状态矩阵（24单轮和1治理实际检索，4多轮/4完整Agent
不派发模型）、必要时一项 pool20→60 候选、两轮固定24题重复测量。候选只由实际
RRF范围流失触发，先保存假设与唯一变量。重复测量不能替换第一次基线的失败状态。
默认参数、任务问题、scope、前缀、源文档和数据版本均不能为了提高成绩而改变。

`scripts/real_retrieval_tool_probes.py` 可在同一已证明的 UUID/OID/marker 上做4个
固定问题的真实只读组件探针：搜索后仅机械选择第一个实际返回 span 读取及元数据。
不读 Gold、不预置正确证据、不声称自主工具规划成功。它最多等待3600秒，仍无来源的
案例保留 NOT_RUN；探针与摄取可能重叠，不能混入串行性能基线。

`scripts/real_retrieval_metrics.py` 只读取评分侧标签和真实结果。排名以真实
retrieval child 为单位；相关性是同一真实版本上与投影 Gold 的严格字面区间重叠，
一个 Child 只计一次，完整必要支持另按原范围联合和AND/OR计算。Dense/BM25每集合
独立排名，先每题内集合等权，再题间等权；不得按不可比原始BM25分数捏造跨集合排名。
没有Gold的集合不能制造零分或成功分。RRF/BGE按产品全scope排名。

`scripts/real_retrieval_delivery.py` 从既有收据生成同一批次 HTML、完整可读
Markdown、结构JSON、SHA manifest、portable ZIP。包含全部33个计划状态、完整
实际输入/Pack/候选文本/模型请求/Trace/重复和候选、真实工具观察、空缺评估。没有实际
生成答案时必须显示 NOT_RUN/null。生成后比较全文JSON身份和解压字节hash，再用
`scripts/real_retrieval_browser.cjs` 分别核查原目录和解压目录的33题与相对链接。

本轮固定交付入口为 `review-03`，`review-01`及首次浏览器失败保留。构建器是当前
实验收据的导出脚本，依赖本轮已保存的 actual-verification、MQTT margin diagnosis、
资源清理和失败日志，不是新建的通用评测平台。先运行 `real_retrieval_next_inputs.py`
生成24份实际Pack的NOT_SENT消息草案；不得把准备DTO当作已实际执行的Interpretation。
当前Markdown/JSON/HTML都包含完整数据，ZIP解压后所有相对链接可用。

结束前主脚本导出独立 PG dump，保留原 blob 与所有失败记录。只根据实际 IndexRow、
job、version、fence及workspace归属删除本轮集合；只由既有 UUID/OID/marker guard
删除独立数据库。之后停止本轮模型进程、恢复测试容器原停止状态并比较全部旧容器/卷
清单；不执行 prune/reset。新数据模型进程、索引、数据库均不成为默认在线服务。

已知边界：本轮无新增付费调用、无生成、无人审审批、无Judge校准、无独立Test读取；
不通过离线或探针结果补填完整Agent/多轮状态。历史DB recovery仍为PARTIALLY_VERIFIED。

预启动manifest的源码哈希范围是 `src/citeweave/*.py` 的递归产品文件，最终复核全部
未变；实验driver没有单独在启动前冻结文件哈希，运行期间有格式整理。最终提交中的
driver是交付源，不能倒称其Git提交或每个异常行号就是启动时快照。实际输入、产品
源码、版本/索引、模型身份、评分映射和全部原始结果仍有独立绑定与回执。
