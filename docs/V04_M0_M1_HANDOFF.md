# V04 M0实施与M1阶段化基线

2026-10-12。M0范围为固化已批准的受限候选，不扩大A1、不增加框架或付费实验。
执行结果和收据见[RC Finalization](V03_RC_FINALIZATION.md)与[结构化状态](V03_RC_FINAL_STATE.json)。

## M0 自动入口与依赖

`contracts/release-critical.json`固定338fa40的492节点及原结果：395PASS/97NOT_RUN，
其中392Release Critical、3历史非关键PASS。新入口精确选择392；本轮新结果不覆盖原状态。
旧96项M0/DEV0012专用用例与1项E1B全链保持原NOT_RUN；3项已通过专项可以复用原证据，
本轮未再运行时标HISTORICAL_PASS_NOT_RERUN，不冒充本轮新通过。

```powershell
uv sync --frozen
pnpm --dir apps/web install --frozen-lockfile
uv run --frozen python scripts/prepare_web.py
pnpm --dir apps/web build
uv run --frozen python scripts/ci_critical.py --output .runtime/ci/my-fresh-run --model-python .runtime/ml/Scripts/python.exe
```

此入口从零创建三种UUID标签临时服务，不读取业务DSN。模型必须按许可预置于项目模型缓存，
`.runtime/models.json`固定模型revision和本地路径；显式模型Python需已有正确CUDA/torch/
sentence-transformers版本，不自动下载模型。要求Docker、Python3.12、Node及锁定web依赖，
并预置Chromium。缺少资产时明确失败，不自动转为skip或合成模型。

| 组 | 精确数量 | 环境 | 运行/清理 |
| --- | --- | --- | --- |
| owned |342| 真实PG；其中少量真实Qdrant/E5/BGE/React浏览器，其他模型/Provider显式合成 | 各模块自行UUID/OID/marker库；子进程继承证明；唯一fault收据根 |
| product |47| 新owned外层PG、空自有Qdrant、真实E5/BGE，原创PDF、合成Provider | DB仍存在时按KB/workspace/version/job/fence验证确切index清理，再drop库 |
| support |3| 空库重复迁移、populated0013升级、实际Redis8.2.9身份 | owned库保护；Redis在新临时命名空间 |

选择插件保留pytest收集顺序，检查missing/extra/skip均失败。首轮循环导入与第二轮排序错误
保留原日志；修复反例回归不删除迁移空表断言。超时不会无限重试。
最终新入口ci-03实际392/392 PASS（342/47/3、0skip），退出清理PASS；原失败ci-01/02保留。
服务ID/name/owner标签/image digest逐项验证；退出仅销毁本轮新服务及tmpfs数据，原35容器/21卷
精确恢复，不做全局prune。原始源码哈希/manifest、环境、JUnit、退出码、清理结果保存。
测试socket限定loopback，Provider key空；不重复派发旧实际Agent任务。

分组修复复验可用`--groups owned`等明确选择，输出记录该组实际分母，不能把342说成392。
默认入口仍完整392。最终集合并集取逐节点XML，不累计重试数量。
`.github/workflows/release-critical.yml`为手动可信Windows/GPU self-hosted job；
无PR/fork/push触发、无付费Key、精确allowlist工件。当前 **REMOTE_NOT_VERIFIED**，
未注册/调度远程runner。后续Owner有目标环境时可显式配置并调度，不需要引入新Runtime。

## M1 测量合同与当前基线

`scripts/m1_baseline.py`使用同一六源snapshot的7796 children，检索scope仅NIST/USGS两个
不可变版本。snapshot内所有dump/point/blob hash先验证后恢复到新owned PG/Qdrant，最终清理。
问题为原始两个模型提出的search query，未引入Gold/隐藏Rubric或新的Provider调用。
固定group60、Qdrant branch4、BGE batch20/单GPU网关、工具8秒、累计绑定2秒、PG pool4+2/5秒。
group60是诊断候选配置，不变更正式默认pool20。源码、模型权重/分词文件SHA、硬件/驱动/RAM、
scope、查询、配置及数量随manifest冻结。

两次warmup（NIST/USGS各一）、四次serial1（两查询交替各二）、两批concurrent2（各四个attempt），
总10attempt、测量8，闭环有限负载，无自动成功补样。所有TIMEOUT/ERROR保留，不改变deadline。
仅报告逐attempt、计数、min/median/max和具体阶段；小样本不称p95/p99/SLO或性能优化收益。
实际表见交付状态；最终不是cProfile吞吐比较，没有优化候选或before/after胜出。

观测默认关闭，通过evaluation-only ContextVar明确开启；沿用现有Trace sink，不增加账本：

| 阶段 | 测量方法与范围 |
| --- | --- |
| DB checkout | engine.connect上下文包括pool等待/pre-ping；不能把整段当纯pool等待 |
| SQL/fetch/解码 | cursor事件记录SQL SHA与耗时，不记录参数；atom读取记录完整fetch/JSON/ORM解码，SQL是包含关系，fetch减法仅近似，不称纯JSON解码 |
| Atom/几何 | 记录实际数量、Pydantic span及Block（含char_boxes几何）校验、不可变resolve耗时/当前thread CPU；所有原授权/offset/hash/Box判定执行 |
| Qdrant/BM25/RRF | 原分支delegation实际耗时；BM25需专门stage，RRF原Trace；不将dense/sparse执行时间相加为墙钟 |
| BGE | 每batch实际queue/inference、pairs/token身份；网关实际并发1，排队成本单列 |
| Pack/Tool | 原structural_evidence_pack、绝对/内层deadline、工具状态和总时间；失败阶段保存，未进入阶段MISSING |
| CPU/RAM/GC/GPU | 0.5秒process RSS/CPU、host内存、GC callbacks/count与thread CPU；并发时GC是process-global；GPU health/资源前后采样，不能推断kernel时间或GC因果 |

累计阶段互相包含，不求和构造端到端。观测自身开销尚未校准，属于有观测条件的基线。
原始付费USGS失败缺阶段证据，根因仍UNDETERMINED。本地热点不授权删除几何/来源校验。
若后续优化：先给可证伪单因素假设与相同数据/负载/机器/版本对照，证明输出、span/box/
scope身份逐项等价，保留失败与无收益；触及核心语义/业务数据必须另行Owner决定。

M0已交付精确CI入口与本地证据。M1已交付有限实际Baseline及测量方案，尚未交付优化成果。
下一阶段优先量化Block几何校验/GC、fetch解码与模型排队，随后再评估局部优化；
连接池/timeout/缓存/batch配置没有在本轮调大。长期容量、Linux模型部署和远程CI仍需独立验证。

## 本轮固定Baseline实际结果

10/10 OK，其中2warmup不进入测量统计；8测量全部保留，不补样。真实CUDA RTX4060 Laptop、
E5/BGE冻结revision、PG/Qdrant新owned恢复（7796 children）及配置见manifest。并发2的延迟是负载条件，不是优化前后。

| 条件 / 查询 | 两个实际样本（ms） | 原子绑定读取次数合计 / attempt |
| --- | --- | --- |
| SERIAL1 / NIST | 2485.0 / 3644.8 | 528 |
| SERIAL1 / USGS | 3033.1 / 2927.1 | 623 |
| CONCURRENT2 / NIST | 3802.7 / 3989.1 | 528 |
| CONCURRENT2 / USGS | 4303.4 / 4452.0 | 623 |

原子数是所有atom-binding调用的读取总数，可含同一原子的重复访问；不等于唯一证据或最终Pack行数。
串行四样本阶段范围：fetch/JSON/ORM读取合计174–285ms、atom binding174–294ms、Block几何
Pydantic校验52–93ms、BGE1497–1787ms、branch整体88–1226ms、Pack190–297ms。
这些阶段互相包含；本轮另有一次branch较慢，不能笼统称Qdrant在所有条件都不重要。
没有性能改进或原付费根因结论，观测开销未校准。原失败缺失的阶段信息不会由本轮成功补齐。
