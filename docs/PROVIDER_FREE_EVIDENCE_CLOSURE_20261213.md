# CiteWeave：当前审计与一次无付费证据组装修复

2026-12-13。Goal继续 **PARTIAL**。新增模型请求0、费用0；不晋级默认、不覆盖历史。

## 工作树与授权

原目录`D:/Projects/CiteWeave-RAG_个人开源重建`仍在`codex/r1-quality-20261126`、
HEAD `306ba3f`，保留10个tracked修改和1个既有untracked报告。实际最新延续位于
`C:/Users/35369/.codex/worktrees/memory-retrieval-20261211/CiteWeave`，分支
`codex/cw01-context-20261213`，开始时干净，HEAD `399b7cd`。本轮在此继续，未重建、
创建新worktree、reset、提交、push、merge或release。主要近期提交：`fa8949c`完整
实际结果、`4e457a7`待验证输入组织、`a973fd1`阅读流程、`4a94a07`历史索引读取。

编辑前记录原目录11个dirty文件哈希、55个既有grant/journal/authorization/closure
文件哈希，以及158份实际Acceptance聚合哈希；产品176 Turns、176 Runs、219
provider phases。原模型设置及实际请求仍为`deepseek-flash`。

旧累计277/300次、安全费用CNY3.974916/10不是本轮授权或账单；旧candidate58/58
已耗尽，reference6及其他旧槽位封存。CW-01新48额度因277+48=325超过300而在发放
grant前被拒绝。本轮独立要求禁止新付费请求；不改累计限制、不使用旧剩余、不创建
grant、不重发UNKNOWN。运行服务继续只读，调用适配器及预算代码未改。

## 审计分类

| 领域 | 真实产品证据 | 离线证据、失败和未完成 | 决定 |
|---|---|---|---|
| lexical Memory | 历史主确认Strict8/16→10/16，但7对至少一侧缺失；新串行探针2条实际内容改善 | 找到历史不等于使用历史；首写、纠正和长链另验 | 保留opt-in |
| 纠正生命周期 | S05原项写入/替换/继承成功；新双语exclusive-v1与普通保护合计4/4发布、8/8方面 | 旧MR02失败不变；自然撤回/返回和长链未完整收敛 | 保留独立已证机制 |
| 组合产品 | 最后5父案Strict3/5→3/5，发布5/10→9/10；普通3父案7/7方面 | 更早11父案6/11→4/11退步仍保留；最新20轮父案失败，16/20发布、19/26方面，18–20未运行 | 不晋级组合 |
| source corridor | 自主3父案Strict0/3→2/3、必要1/9→6/9；发布3/3→2/3 | ASY01缺另一partition且Writer耗尽；固定实际Interpreter的ASY05仍2/3 | 独立保留opt-in |
| CW-01 | 同一已发布答案和不可变原文阅读在真实产品验证 | decision-first只有输入/accounting证据；6个冻结确认父案全部未执行 | PARTIAL，禁止宣称回答收益 |

以上复核了当前结果、实际原话、Pack、ADR和运行回执，并非新跑的同期实验。
资料入口：[CW01](CW01_RESULT.md)、[最后产品结果](PRODUCT_FINAL_RESULT_20261212.md)、
[Memory](ADR_GROUNDED_STATE_REPLACEMENT.md)、[Evidence](EVIDENCE_SOURCE_CORRIDOR_RESULT.md)。

Memory最早失败在L01/16：合法退休False、原键及来源已提供，原生Interpreter仍选
shift、无历史、无恢复；Writer随后不能正确应用该设置。L01/17无来源return被正确
拒绝。本轮不以规则猜测用户意图、不放宽Guard、不复活撤回值，也不混改Memory。
CW-01输入排序的收益仍待真实模型证明。

## 选定修复与代码

选ASY05已确认的证据截断。实际旧区间止于
“Improved handling of simultaneous internal and external cancellations”，下一行
“and correct preservation of cancellation counts.”未进入Writer。旧回答没完整说明
3.13同时改善计数保留，原2/3及Strict失败保留。阅读窗口可见不等于Writer已看见。

[ADR0162](adr/0162-bounded-source-corridor-sentence-completion.md)比较扩大窗口、
物理句尾补全、加强Writer提示。选择复用已有`open_boundary_completion`：先完整
保留所有旧corridor，再在原预算内追加同父块/同版本/同页、物理连续且有完整句止的
尾部。证明或预算不足，保留原Pack；不改查询、ranking、seed、prompt或模型。

生产修改：

- `source_corridor_sentence.py`：有界补全提案和不可变来源复验。
- `evidence_selection.py`：旧corridor全部准入后进行第二遍补全，不挤占旧内容。
- `conversation_evidence_pg.py`：发布前检查开关、唯一性和来源证明。
- `settings.py`：新增默认关闭的`structural_source_corridor_sentence_completion`。

新增`benchmarks/source_corridor_sentence_probe.py`复用原实际排名及真实只读源库，
没有Provider对象、Run创建或答案生成。定向测试覆盖几何/范围、无完整句止、保留原
证据、容量不足回退和伪造发布回执。无迁移、API、前端或稳定默认变更。

## 修复前后与证据边界

8个已曝光实际输入：ASY03/01/04/05、F02/R05/F05及PC01第二轮。原配置完整Pack
JSON精确重现8/8，查询/完整排名/seed固定。新选项仅改变ASY05：13→14片段，
618→652 BGE tokens，补回上述原行；原有源身份和物理引用全部保留。其余7个Pack
字节一致。冻结证据组出现2/3→3/3仅是输入完整性诊断，不能改算旧回答正确率。

新Pack按既有源顺序序列化，2个旧标签在新请求内顺延；历史答案/引用不改。首次
诊断错误要求新旧标签前缀完全相等，因此拒绝该比较，原失败保存在`initial/`。
改正后的诊断分开列出标签移动，按evidence ID验证源/版本/offset/quote/boxes；
没有修改冻结评分标准，也没有把旧答案绑定到新标签。

真实产品链路段：生产`select_evidence`、`StructuralRepository`、`citation_for`、
来源复验及`validate_evidence`，使用当前真实产品PostgreSQL只读事务和既有固定
BGE tokenizer。前后16份材料均通过。局部运行均在原2s内，新增读操作也有开销；
一次温运行不是模型延迟、费用优势或SLO证明。

**新Writer输出、回答正确性/发布、模型成本/延迟、独立语义支持均未执行/未测。**
ASY01缺失、其他历史失败和CW-01全部6个未执行父案继续保留原分母。本轮证据修复
不能代替真实端到端回答质量提升。

最终工程检查：后端 **3105通过、145跳过、565集成未选**；定向真实隔离PG **6通过**
（3个新发布/拒绝门控及3个既有状态生命周期控制）。Ruff lint/format、配置范围的
14文件mypy、生成API契约、前端lint/typecheck/build通过，前端 **108通过**。既有
依赖弃用和Vite大chunk警告保留；未选择的完整集成集和跳过项不能计通过。

第一次全检查为3104通过/1失败：复用原目录venv让dataset CLI子进程加载了原目录
源码。实际打印两个import ROOT确认后，显式绑定当前worktree的PYTHONPATH；同一
测试1/1通过，完整检查随后干净通过3105。首败日志和定向复验保留，不改该测试。

实时18756正常API：页面200、旧实际结果完整JSON精确一致、Context为
VERIFIED_LOCAL_RECEIPT，补回的原行可从授权原文读取。错版本404、未登录401、
新提问403；此处没有新推理。最终158份实际Acceptance聚合哈希精确不变，176
Turns/176 Runs/219 provider phases不变，55份既有封存文件和原目录11个dirty
文件哈希不变。没有观察到默认/保护样本回归；新选项的模型回答回归仍未测。

完整本地对照包括逐字旧结果、完整实际组装Context/物理引用、JSON、Markdown、
字节hash及校验ZIP，位于ignored
`.runtime/evidence-sentence-20261213/controlled-replay`；`final-custody.json`和
`live-api.json`记录独立的保全/API复核。不导出私有配置和checkpoint。

可用于面试的实际案例：先用模型输入和不可变源文定位“排名已含、组装截断”，排除
扩大召回和加强Writer提示；复用已有物理证明，在原预算内追加完整句尾并在提交前
重新证明来源。讲述时保留关键限制：这是可证实的输入修复，最终回答尚无新模型
验证；没有用2/3→3/3的证据组指标冒充答案正确性提升。

## 复现与下一项

```powershell
$env:PYTHONPATH = 'src'
python -m benchmarks.source_corridor_sentence_probe `
  --configuration <existing-private-local-config.json> `
  --service <existing-owned-service.json> `
  --traces <one-to-eight-original-retrieval-receipts.json> `
  --out .runtime/<new-output-directory>
```

命令拒绝覆盖既有输出，不实例化Provider、不修改活动数据库。当前真实阅读入口
`http://localhost:18756/`保留；新的推理仍被授权边界阻止。

下一项仍优先L01/16对已提供有效状态的正确选择及撤回后的具体解释；本次Retrieval
选项也待独立真实回答确认。两项分别验证，继续DeepSeek Flash，保留全部失败/缺失
与费用控制。没有自动发起下一轮实验；稳定默认和既有成功选项不晋级、不替换。

## 后续无付费发布链路补验

上一轮正向PG用例只有单片段，未实际触发句尾补全；不能据它声称新增尾部已通过
完整发布。继续Goal时补齐这一缺口，**仅扩展既有集成测试，生产代码没有再次修改**。
使用原创七行源文、真实不可变PG原子、生产检索/组装、正常HTTP Conversation API
和提交校验。检索分支/评分和生成器均为明确标注的本地控制；生成器逐字引用新增
尾行，不是DeepSeek输出，语义支持仍为`NOT_ASSESSED`。

| 发布控制 | 首次HTTP | 新应用实例重放原key | 持久结果 |
|---|---:|---:|---|
| 新增句尾通过提交 | 200 | 200 | 同一Run/Acceptance/head/尾行引用，生成1次 |
| 提交成功、响应回执丢失 | 503 | 200 | 恢复同一已提交结果，未重生成，1份Acceptance |
| 提交前篡改尾部endpoint证明 | 503 | 202 | 无Acceptance、head为空、未重生成 |
| 提交前关闭句尾选项 | 503 | 202 | 精确not_enabled拒绝，无Acceptance、未重生成 |

拒绝控制均核对真实提交异常码，避免用无关失败制造门控通过。成功控制关闭连接池、
新建无推理Runtime的应用后，再读取Run、result、trace、head和授权原文；身份一致。
所有控制ProviderPhase数为0。新增四场景及三个原门控合计 **7/7通过**；本次Ruff
lint/format与diff检查通过，既有依赖弃用警告保留。未重跑无改动前端；不将局部检查
替代上一轮完整检查，更不把这些控制计入真实回答质量成绩。

完整请求、生成输入/Pack、原始源身份、控制输出、HTTP结果、提交拒绝和持久回读
保存于ignored`.runtime/evidence-sentence-publication-20261213/verified-controls`，
与真实问答包分开。原CW-01六父案仍未执行，ASY05旧回答仍2/3、Strict失败。
新增付费请求/grant/费用均为0；独立真实回答确认和L01/16状态选择仍未解决。
