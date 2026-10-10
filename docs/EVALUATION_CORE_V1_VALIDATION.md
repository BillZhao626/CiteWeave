# Evaluation Core v1.0 — 冻结验证

本页保留初轮E3历史验证。最新E3-Final独立门禁采用用户指定的新A–G定义，见
[最终验收](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md) 和
[独立数据库安全复核](EVALUATION_CORE_V1_DB_SAFETY_REVIEW.md)。新源码候选94b16b3；
实际1138offlinePASS/464integrationDESELECTED、72frontendPASS、8自有PG/browserPASS，
另重复1次最终冻结投影browser路径；不累加为9个独立案例。
初轮恢复的表hash证据不等于完整历史Schema证明。新隔离门禁VERIFIED，恢复证据PARTIALLY_VERIFIED。

本报告区分工程门禁与科学认证。最终代码/运行身份见 [冻结清单](EVALUATION_CORE_V1_FREEZE.md)。E3 新付费 Provider/Judge 调用0，实际 Human 标签0；没有重新派发 E2。

## 工程 Gate

| Gate | 结果及证据 |
| --- | --- |
| A 契约 | PASS：共享 Task/Dataset/Source/Gold/Rubric/Score/Store；新输入/评分封套验证 task、metric membership/version/unit、source/task byte drift、不可变输入及追加版本。语义 MEASURED 还需 reviewed Gold、Human 方法及 plan/review 引用；PROVISIONAL不能直接注入正式成绩 |
| B 测量规则 | PASS（工程范围）：既有 AND/OR 多范围/来源覆盖、删减、替代证据、错误版本/权限控制；原子 fact/context/cited/aspect 分母、部分/拒答标签处理、missing/UNKNOWN、Fake Human Gold/Grade drift 反例。语义聚合控制是合成标签，不认证自动语义判断 |
| C 执行复现 | PASS：68项真实计划的新评分链；原540 JSON bytes hash不变；旧分数独占保留；同版配对与异版阻止；实际 history messages/response hash 与 validator 回放，预算/账本不变 |
| D Agent | PASS：16项实际纯内存轨迹，正确/错误参数、工具、必要步骤、合法替代、权限、依赖/结果消费、恢复/超时、不安全 retry、循环与错误终态；敏感输出、换 key 重复和伪造终态负例。没有真实 LLM Agent 分数 |
| E 操作 | PASS：真实认证 HTTP + production build + Chromium，完整9步 UI 操作、过滤/队列/刷新、Trace/Evidence/版本；32个 Core 专项检查包含scope/路径/泄漏拒绝。另实测隔离 workspace server 的401/200/405/SPA与自有DB清理；审核与校准14条 CLI 路径实测 |
| F 工程与保护 | PASS：全离线1120 PASS、462 integration DESELECTED、0 FAIL；前端72 PASS；lint/format/generated contracts、mypy新8模块、frontend lint/typecheck/build通过；实际隔离PG/浏览器6 PASS。原业务19表hash/44DB/264集合配置与点数最终匹配，33容器/19卷保留并停止 |
| G 科学有效性 | PENDING：真实 Human Gold0、Judge0，代表性、独立确认和广泛真实完整任务质量没有认证；不能将前六项工程PASS转换成语义正确率 |

全部完整门禁以最终 `gates-07/gates.json` 为准；frontend源码未因最终backend缺失保护而变化。当前 mypy 是增量8模块的检查，follow_imports=skip，不宣称整个历史产品严格类型化。离线 deselection 是环境门禁，不与另外6个实际PG测试混为全461/462集成覆盖。重复运行不累加为独立证据。

## E2 真实收据重评分

实际 manifest `158157d2c98d14c46f9ab4a67bbfbda7e2f24f323b1900f4c39fdc865ca68b45`；全计划60族/68回合，153方面，Gold全PROVISIONAL。实际1ACCEPTED、1UNKNOWN、66NOT_RUN，与 archive 实读一致。540原JSON hash manifest保持 `df65cff45927bf2a01731b45f74e05ddd7f04a127dbad5ba72bff387cf05ade6`。原v1零付费失败也保留。

Accepted案例：完整必要组在Dense/Union/RRF中覆盖1/1，BM25完整组0/1；定义续行 Dense29、RRF41，top20后完整组0/1，BGE/Pack/context均0/1。RRF→pool retention0/1；后续没有完整 upstream 组时为N/A，不能解释成保留通过。物理citation1/1，与实际上下文不足并存。条件RRF witness Recall@20=0.5，MRR=0.5，nDCG≈0.386853，不能称为语义或语料总体检索率。

原 AI review 的 source-rule correctness3/3、actual context/cited support0/3、必要方面1/1作为 PROVISIONAL_AI_REVIEW 单独显示。Core 的6个原子 claim 单位与这些3个source-rule诊断单位不是同一分母；Formal correctness/support仍MISSING。保留事实、实际Context和cited spans三种材料角色，没有一个合并PASS。

UNKNOWN案例：实际 durable history 重建的请求 messages 与原 request相等，原响应hash匹配；current SHOULD/RECOMMENDED误标历史来源，原产品校验器稳定拒绝 `interpretation_incomplete_provenance`。没有Generation/Acceptance/head推进；retry=FORBIDDEN。三项标记为合成的 counterfactual 单独验证 current entity origins→CLARIFY、合法继承文档约束→USE_REWRITE、不完整来源→REJECTED；没有冒充新模型输出。

原3物理调用/3完成阶段、4604input/626output/6144reservedoutput均留在E2原收据，durable估算总0.00635536CNY；实际账单UNAVAILABLE。重评分不调用Provider、不复用预算、不释放UNKNOWNreservation。

`comparison-changed-rubric.json` 对新旧标准保留68完整计划，禁止质量delta；`comparison-same-version.json`只在唯一Accepted同口径项测量，差异0，不是产品优化实验。另实际执行同一Agent任务的缺步骤baseline与合法替代candidate，在同Gold/Rubric/metric口径得到task_success差异+1，保存在合成CLI控制；只有工程判别意义。

## 混合评分与操作记录

14条真实CLI操作使用显式合成声明：原Gold CLI双人批准、bind-reviewed-plan、human-import、分歧/仲裁、Judge import（合法/invalid/refused）、calibrate、calibration-batch、Gold投影、连续两次Human投影、实际sandbox版本compare。真实Human0/paid0。新版blind Judge request另外从真实E2材料导出，校验同版rubric/prompt并排除Human target labels。9项候选Gold包已生成，66未运行任务不能产生真实Human/Judge答案对。

Chromium断言：真实68/66分母，物理/语义MISSING分离，RRF_CUTOFF、精确版本Evidence、PROVISIONAL审核、评分版本、异rubric0配对、UNKNOWN拒绝、synthetic Agent权限失败、重新加载；JS errors0，除登录外POST0，后端externalHTTP禁止。图片已视觉检查，完整长表可展开计算口径；实际操作才是验收依据。

## 失败及恢复，不隐去

早期 provider-free run 保留协议输出后失败；后续诊断发现 EvidencePack元数据字段与实际prompt正文形状不同，修复按label解析并核对exact quote。另一失败是对模型tuple直接canonical，改为显式JSON序列化；没有修改评分预期。一次全门禁format FAIL随后修复，保留原日志。工作台启动烟测最初因过早连接/未覆盖timeout而失败，有限等待后实际请求和清理均验证，原失败日志保留。

**首轮浏览器fixture遗漏造成实际scope事故**：测试在配置业务DB插入3个synthetic metadata行，既有app启动自动把迁移0005升到0014，19表变32表。后续复核发现，未把第一次PASS作为隔离证据。已加UUID fixture和require_isolated_database强断言，修正后的集成02/03再次6PASS。

恢复前保存受影响DB完整custom dump；以原alembic_version行hash证明此前为0005，13新表全部空，识别且仅删除该时间窗口的精确fixture KB/document/version。依据独立自有0005数据库的列集合和本项目迁移定义，事务内撤销此次新增空schema对象/字段；提交前断言全部19原表hash相等。没有修改产品迁移文件的expand-only政策或删除任何原业务记录。最终新快照再次核对44DB、264集合配置/点数、19表hash、33容器/19卷；均恢复。失败、备份、范围清单和修复脚本只在忽略目录。**最终恢复相等，不声称从未触及原DB。**

Docker Desktop初始不可用。仅保留并更名已核实的旧零字节IPC运行目录/端点后恢复本机引擎，未reset/prune、不读旧RAGFlow数据。主机原IPC目录备份保留于Docker及docker-secrets-engine的E3-preserved同级目录；确切范围/守卫在ignored recovery receipts。只启动本项目PG/Qdrant，原33容器19卷保留，最终running0。API/CLI无需新的基础设施。

既有Starlette/httpx与anyio deprecation、Vite chunk>500KB、Playwright NO_COLOR警告如实保留，不将warning当成通过科学验证。无E3真实E5/BGE/LLM执行、broker/worker-loss新实验或完整Agent Runtime；E1B/E2实际组件历史保持其原证明范围。置信区间、代表性、Judge可信边界均未认证。

所有原始记录位于 `.runtime/evaluation/e3/`，不随Git公开。最终根：`gates-07/`、`integration-03.log`、`cli-verification-05/`、`server-verification-03/`、`resource-verification.json`、`browser-scope-restoration.json` 和冻结run；详细身份见冻结清单。
