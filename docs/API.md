# 当前 API

FastAPI/Pydantic 定义请求、响应及错误，[生成 OpenAPI](../contracts/openapi.json)和前端[生成类型](../apps/web/src/generated/api.ts)是接口来源；本机 `/docs` 提供交互文档。该研发分支的接口标记为 `0.3.0-rc.1`，最近正式版为 `0.2.0`。

使用本机 workspace Bearer token 或同源 HttpOnly session cookie。写请求使用 cookie 时必须同源；提供商凭据始终保留在服务器。所有业务读取按 workspace 和固定来源版本授权。

## 本机导读

研究工作台用下列路径保存读者的研究记录和预览两张表。见[试读](RESEARCH_WORKSPACE.md)和[数据边界](adr/0395-investigation-workspace.md)。

- `GET /v1/reading-examples?collection=briefing` 与 `?collection=field` 分别预览四份原稿和两份场测记录。
- 在 `/v1/knowledge-bases/{kb_id}/readings` 下，`GET /{turn_id}/research` 及 `GET /{turn_id}/research/tables` 列出该轮可选材料或可核对表格。`POST /{turn_id}/research/excerpts` 在该轮来源内查找原文。
- 同前缀的 `POST /study-matches` 仅接受两侧记录定位 `subject`、`baseline`。结果包含候选表头、两侧位置和原值。响应禁缓存，不生成新导读。选择计算时用 `StudyChoice` 的 `aligned=matched-v1` 和关注侧字段位置，不回传候选值。提交导读时重新鉴权并从表格计算。
- `GET /v1/research-topics` 返回当前工作区议题列表。对 `/v1/research-topics/{topic_id}` 用 GET 读取，用 PUT 提交 `UpdateTopic`。新建时议题 ID 等于操作 ID。改动带上预期修订。相同操作的完全重试返回当前状态，遇到冲突先重读再决定。原文通过 `GET /v1/research-topics/{topic_id}/sources/{pin_id}/{label}` 并带上 `revision_id` 核对。

- 开启研究小结时，议题详情含可选 `brief`，逐项关联到 `findings` 的 `origin`，标注与上次记录的净变化和当前不能复用的原因。`PUT /v1/research-topics/{topic_id}/progress` 只接受 `revision_id`，返回最新议题详情。当前工作区的同一议题、同一修订共用一个记录。提交遇到 409 或回执不明时，重新 GET 议题核实最新进度。详见[行为与权限](adr/0396-research-progress.md)。

登录后的 `GET /v1/runtime-capabilities` 通过 `reader_only` 表明当前是否为 CPU 导读模式，默认值为 `false`。启用时会话生成与 Agent 状态为 `UNAVAILABLE`。导读与原文核对仍可用。禁止执行的生成、Agent 和新建评测请求会返回 503 和不可重试的原因。请确认运行模式，避免盲目重发。

登录后可用 `GET /v1/reading-examples` 预览两份原创纪要。可选 `?collection=project` 返回两份报告和两份提案，`?collection=forum` 返回三份署名提案。`?collection=reports` 和 `?collection=positions` 分别返回风港无线的两份报告、两份提案。只预览不会创建资料库或示例文档。`reading_headers` 表示当前是否可从原件开头核对分组。示例归类与普通文件走同一流程。

`reading_scoped_guides` 是可选的运行能力，要求关联追问、章节、问题和范围四项已启用。跟读入口还要能核对原件开头。缺失按未开启处理。阅读请求不包含跟读步骤。已保存回答的 `guide_revision` 可能包含 `relations-v2`、`questions-v3`、`scopes-v4` 或 `scopes-v5`。新读法和旧记录恢复的区别见 [0372](adr/0372-guided-review.md)。

可选[来源核对](adr/0373-source-roles.md)增加 `sources-v6` 和 `topic-return-v1`。后者配合 `focus.origin=returned`。`focus.turn_id` 是早先问题的阅读标识。`expected_head` 仍须指向真实会话的最新提交。请求字段、版本范围和幂等语义不变。重开按保存时的方式复原。

`POST /v1/knowledge-bases/{kb_id}/document-versions/{version_id}/retry` 用失败的原版本 ID 作为恢复身份。由用户明确发起，无文件正文。仅适用于未额外登记来源且终态失败的本机摄取版本。202 返回 `UploadResult`，检查任务与版本的实际状态，两个状态均为 READY 才能阅读。针对同一次失败重复操作只取回同一个后续版本。首次请求遇到更新版本或原件校验失败返回 409。详见[恢复协议](adr/0337-local-recovery.md)。

工作区的 `GET /v1/reading-resume` 仅返回最近保存的对话末轮 `id`、`kb_id`、`library` 和 `created_at`。没有记录时返回 `null`。此链接只用于导航，打开回答和引用时重新核验工作区与原件。详见[首页回返](adr/0342-reading-resume.md)。

下表中的相对路径位于 `/v1/knowledge-bases/{kb_id}/readings`。

| 方法 | 相对路径 | 用途 |
| --- | --- | --- |
| POST | `/search` | 用 `{"text":"隐私"}` 搜索当前资料库已提交的原问。每页最多 12 条，`more` 为真时传入上一页最后一条的 ID 作为 `before`。如有上一问，`previous` 为其原文。无可用版本时 `sources` 为 null，澄清未采用原件时为空数组。仅供导航，打开回答时重新核验。 |
| GET | `/{turn_id}/topics` | 从当前末轮的署名材料寻找同一条建议及其条件共同支持的议题，保留对应来源次序和命中位置数。旧轮不能作为新追问入口。 |
| GET | `/{turn_id}/proposals/{version_id}` | 仅限本轮提案任务的有效文件。按 `offset` 读取匹配的提案与从属条件。 |
| GET | `/{turn_id}/proposals/{version_id}/{ordinal}` | 按原文位置打开提案窗口。可用 `center` 查看上下文。补充原文不追加到原回答。 |
| POST | `/coverage` | 预览已选版本的可读范围。忙时可返回冲突，不会推进线程。 |
| POST | `/headings` | 显式选中文件后，以有序 `version_ids` 检查标题、署名和原文位置。只读预览。确认的版本与指纹按顺序随本轮 `header_checks` 发送。 |
| GET | `/{thread_id}/group` | 按根记录读取已存分组。空列表表示未存或已清空，`checks=null` 表示现有分组不可用。 |
| PUT | `/{thread_id}/group` | 提供 `expected_head`、`expected_revision`（首次为 `null`）和有序 `checks`。空列表清除。重复提交相同内容复用修订。旧头或并发替换冲突返回 409。 |
| POST | `/receipt` | 带提交时的原请求体和相同 `Idempotency-Key` 核对提交。未查到时 `result` 为空，在途写入仍可能成功。不会重发写请求。 |
| POST | 根路径 | 提交导读，需要 `Idempotency-Key`。首轮指定有序的 `version_ids` 和 `question`。后续一并发送 `thread_id` 和当前 `expected_head`。 |
| GET | 根路径 | 默认列出最新轮，带 `thread_id` 则列出该线程的历史，支持分页。 |
| GET | `/{turn_id}` | 恢复已存结果，并验证对应原文。 |
| GET | `/{turn_id}/references/{label}` | 在当前版本检查所选引用和上下文。可用 `center` 查看其他位置。 |
| POST | `/{turn_id}/find` | 只读逐字查找。正文含 `query`，可选 `version_id`、`match_case`、`ignore_spaces`、`not_excerpted`、`offset`。每页至多 12 个可读块，按 `next_offset` 翻页。 |
| POST | `/{turn_id}/find/open` | 携带查找结果原有的 `location` 对象、同一原词及对应匹配选项，可选 `center`。验证位置后返回连续原文。 |

分组操作要求 `reading_headers` 开启。分组与提交问题各自独立。可选的 `originals` 目标复核同一组已提交引文。若 `choice.state` 为 `missing_reference`，本轮没有证据，已选定的单份文件仍可用于新问题。不能以此填充上一个回答。

启用 `reading_explicit_replies` 后，可选传 `reply_to` 指向本线程中更早的、带有可核对证据的答案。必须同时传最新的 `expected_head`。两者不能相同。一般续问省略 `reply_to`。切换文件顺序或版本、撤销相关主题、引用跨线程回答或已失效的分组会阻止复用。刷新时核验当时采用的证据，关闭新增写入仍须使用兼容的读取服务。

`reading.condition_check` 保存可核验的条件比较，`reading.scope_notice` 用于说明证据角色或适用范围。两者均可缺省。展示时请保留条件单位、提示、原句和引用来源。仅定位到相邻标题不能证明适用条件。详见[指定追问对象](adr/0360-reading-replies.md)、[条件比较](adr/0361-source-condition.md)与[依据角色](adr/0362-reading-evidence.md)。

署名提案回复的 `reading.revision` 可为 `document-brief-1` 或 `signed-brief-2`。后者用于明确比较多份提案或沿用比较对象追问具体条件，至少有一份需包含多条直接建议。按来源次序读取 `documents[].points`，再读每项的 `claims[].labels` 与 `quotes`。不要假定来源数量与原句组数相同。回查上一答原句时，`focus.target` 为 `originals`，`focus.turn_id` 必须是请求中的 `expected_head`。一条主句和它的从属条件按同一组处理。核对整组原句后，下一问仍须提交核对回执的编号作为 `expected_head`，不能直接提交前一个比较轮的编号。[格式、兼容和回退](adr/0359-signed-positions.md)

除逐字查找，`/find` 也支持已保存建议的[同段条件](adr/0355-read-same-paragraph.md)与[同名小节](adr/0357-section-openings.md)。前者发送 `all_facets: true` 与本轮的 `version_id`，后者发送 `section_opening: true`。两者均从已提交问题取条件，不允许另传主题。打开位置时，前者将原结果的 `location` 和 `spans` 一并传回，后者传回 `location` 及 `section_opening: true`。

查找接口不写入线程，词放在请求体中，响应禁止缓存。`matched` 是过滤前的匹配块数，`excerpted` 是其中已直接摘录的块数，`total` 是过滤后的结果数。`F` 开头的查找位置不能用作回答的引用编号。超出本轮范围的请求返回 404，位置校验冲突返回 409。

同键重提原请求沿用原结果，换问题或使用过期的末轮会产生冲突。客户端应先加载最新一轮。当前文件的选择与勾选集合分开。只有返回的正文引用可用于核查答案，单独的排除位置不参与计算。阅读范围不会替用户修改会话设置。见[数据类型](../src/citeweave/briefing/contract.py)与[试读指南](LOCAL_READER.md)。

## Evaluation Workspace

`GET /v1/evaluation-workspace` 返回 Pydantic/OpenAPI 定义的 `WorkspaceSnapshot`，使用相同认证与 workspace scope。它只读取显式配置的 `CW_EVALUATION_WORKSPACE_ROOT/workspace.json`，展示冻结任务、分层指标、比较、审核、校准、Trace/Evidence元数据及版本；不暴露原忽略目录、全文、Provider请求或凭据。未配置/无效投影503，scope不符404，未认证401。评测审核没有写API；使用版本绑定CLI追加新投影。安全的自有UUID数据库启动器及操作流程见 [Evaluation Platform](EVALUATION_CORE_V1_PLATFORM.md)。

## Conversation / Turn / Run

| 操作 | 路由与语义 |
| --- | --- |
| 创建会话 | `POST /v1/conversations`；需要 `Idempotency-Key`，相同 key 恢复同一会话 |
| 读取会话 | `GET /v1/conversations/{conversation_id}`；已发布 head 与活动 Turn/Run 身份 |
| 提交 Turn | `POST /v1/conversations/{conversation_id}/turns`；需要稳定 `Idempotency-Key` 和准确 `expected_head` |
| 读取 Run | `GET /v1/conversations/{conversation_id}/runs/{run_id}`；持久状态、期限及可用的已接受结果 |
| 读取结果 | `GET /v1/conversations/{conversation_id}/runs/{run_id}/result`；无 Acceptance 时返回 409 |
| 读取 Trace | `GET /v1/conversations/{conversation_id}/runs/{run_id}/trace`；已记录的查询、使用来源、证据身份与安全阶段诊断 |
| 取消 Run | `POST /v1/conversations/{conversation_id}/runs/{run_id}/cancel`；通过持久状态和 fencing 阻止失效发布 |
| 事件快照 | `GET /v1/conversations/{conversation_id}/runs/{run_id}/events`；一次有限 SSE 快照，不是生成 token 流 |

Turn 请求包含 `question`、`scope: {kb_id, version_ids}` 和 `expected_head`；首次为 null，后续使用上次读到的 Acceptance head。选定的文档版本必须授权且可用，不能用文件名替代不可变版本身份。完整字段、约束与响应类型见 OpenAPI。

重复 key 不开启新执行。HTTP 202 表示持久 ADMITTED，尚未接受；成功提交后仍应读回 Run/result。结果为 `documentary_answer`、`clarification` 或 `evidence_insufficient`。已接受的澄清或证据不足同样有 Acceptance，但不是有文献支持的事实回答。

默认 runtime 返回 `conversation_runtime_unavailable`；仅有提供商 Key 不开放会话。需服务器端精确请求 policy、有限 calls/token/CNY/期限授权与校验过的 tokenizer，配置边界见[快速开始](QUICKSTART.md)。结果不确定时不从客户端异常推断失败或自动换 key 重派；保留身份并读取持久状态。

## 只读检查

| 页面数据 | 路由 |
| --- | --- |
| Run 列表 | `GET /v1/runtime/conversation-runs?limit=25&offset=0` |
| 发布与可靠性 | `GET /v1/conversations/{conversation_id}/runs/{run_id}/inspection` |
| 上下文与解析观察 | `GET /v1/conversations/{conversation_id}/runs/{run_id}/context` |
| 本地服务观察 | `GET /v1/runtime/operations` |

Run 列表有界且按时间排序；不是跨会话的一笔事务快照。Publication 显示实际 Acceptance、State 摘要、当前 head 和它与该 Acceptance 的关系，后续 head 前进不会修改旧结果。

Context 的持久查询、使用来源及 Current Evidence 与可选输入观察分开。细节在本地观察记录与持久 provider phase 的请求／响应哈希、当前请求／scope／head、各源 Acceptance 和解释指纹一致时返回。三种可用性为：

- `VERIFIED_LOCAL_RECEIPT`：本地观察已通过身份与哈希核对。
- `NOT_RECORDED`：没有该观察，相关集合为 null。
- `UNVERIFIABLE`：观察存在但不能核对，相关集合为 null。

未记录不等于空输入，也不重构全部 Recent History 为 Relevant History。候选分支与近期归属是本地观察，并非独立的持久证明。Working State 只返回实际投影。该接口不返回原始 provider body、prompt、旧答案、秘密或虚构数值权重；结构一致性不证明模型相关性判断正确。

Operations 读取 PostgreSQL 状态，并执行有限 Redis/Celery/Qdrant/本地模型健康观察；不提交任务、不推理、不调用 LLM provider。配置了 Key 只表示配置存在，不能作为提供商健康证明。以上接口均不授予运行、恢复或重派权限。

## A0 只读 Agent（受控开发入口）

`POST /v1/agent-runs` 接受 `{goal, scope: {kb_id, version_ids}}` 与必填
`Idempotency-Key`，返回 202 的持久准入结果；同键同请求读取原 Run，同键不同
请求返回 409。`GET /v1/agent-runs/{run_id}` 返回真实状态、工具 Trace、已验证最终
回答和引用；`POST /v1/agent-runs/{run_id}/terminate` 仅安全终止已过期限的执行。
认证、workspace、READY 不可变版本与 scope 检查沿用现有 API。

默认服务未注入 AgentService，返回 503。当前 AgentService 只接受 UUID/OID/marker
已证明归属的隔离开发数据库，并要求有限 CampaignGrant、源码身份守卫和环境 Key；
不接受业务 DSN 回退。迁移 0015 只在本轮隔离实例验证。React 知识库的
“Agent · 只读工具问答”模式（`?ask=agent`）提供用户入口，不能自行获得执行授权。

运行上限为四次模型决策、六次工具执行、90 秒、每次 32000 保守输入预算和
1024 输出 token、每任务保守费用 0.35 CNY，并受共享 campaign 总上限约束。
已认领的 Run 不重新执行；不确定派发保留 UNKNOWN，稳定键和 GET 只恢复读取。
只读工具为 search_evidence、get_document_metadata、read_evidence_span，参数与
返回类型由 Pydantic/OpenAPI 生成。Trace 含受控开发的真实请求和原始文档观察，
应按授权工作空间访问。引用物理有效不等于语义正确。

本轮 6 个真实任务为 1 COMPLETED / 5 FAILED；原生提议已发生，索引字段兼容性
修复通过原始响应回放和真实工具验证，但没有重跑这些任务取得最终答案。
详见 [E5-B/A0 报告](EVALUATION_E5B_A0_REPORT.md)。

## 文档、证据与兼容接口

摄取和结构化查询示例见[快速开始](QUICKSTART.md#公开技术语料)。`POST /v1/queries` 的兼容单轮 SSE delta 是草稿，只有校验后的 final 是最终结果；HTTP 200 流也可能以 error 结束。

Citation 解析的是该 Run 已授权的不可变来源版本与精确原文 span，Evidence 与 PDF 读取不能绕过 workspace/版本检查。旧查询／评测接口保留原 profile 身份，其示例与历史默认值见[兼容查询与评测 API](M3_API_USAGE.md)；这些接口存在不代表新评测运行已有授权。

## 生成与核对类型

修改 Pydantic schema 后，在仓库根目录运行：

```powershell
uv run --frozen python scripts/export_openapi.py
pnpm --dir apps/web generate:api
uv run --frozen python scripts/check_contracts.py
```

导出工具更新两份 OpenAPI；生成工具更新 frontend TypeScript。check 会与当前 schema 核对并在临时目录重新生成，不静默修复过期文件。
