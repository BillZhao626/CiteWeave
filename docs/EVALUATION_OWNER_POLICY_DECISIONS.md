# Owner Policy Decision Record — 2026-10-15

状态：**OWNER_POLICY_CHANGE_APPROVED**。批准范围为当前全部182视图的规则泛化和必要工程修订。

依据为用户在本聊天提供的完整请求附件，已原样保存在忽略的本轮构建目录 `owner-request-original.txt`。原件SHA256：`99769cad5d1b9ed6fa935d4473265477f36194cd90f4fa68e3f7938b3222b2b7`。记录日期是工程归档日期；个人身份、签名、独立性和精确决议时间均未额外证明，不补造。

这不是逐题Gold批准、独立专家认证、Judge校准、Test解封、真实付费执行或Release授权。原有Human批准仅绑定其原版本。所有新候选仍为HUMAN_REVIEW_PENDING。

| 决议 | 已批准原则 | 实施位置与范围 |
|---|---|---|
| 1 | 工具调用前必要性、实际终态、安全重试与最终信息可用性分开；DENIED不是来源无事实。 | GoldPolicy.ToolLifecycle + phase_tool_policy/phase_retry_safety;四个终态场景单列supplied fixture，预调用REQUIRED保留。 |
| 2 | 输入已足够的翻译/转换直接完成；不强制说明为何不用工具，轨迹核查禁调。 | 无工具翻译Gold仅保留任务结果；禁调由trace核查，不要求最终答案解释。 |
| 3 | 工具选择、参数schema/范围、依赖、结果、答案正确与证据充分性独立评分。 | 复用Core evaluate_agent及六个semantic_vector维度；缺失维度pending，错误schema与错误final分别失败。 |
| 4 | 联合证据只要求题目相关条件；retains both checks须旧版具体检查和新版继承，不强制未问的新许可。 | joint_support只绑定旧版具体检查和新版继承；未问许可移入optional_details。 |
| 5 | MUST与可选处理分开；缺可选解释不失败，真正强制条件不能降级。 | 跨通信/公共来源清理题外可选细节；真正MUST条件独立required aspect。 |
| 6 | Authorization共享缓存默认限制、许可指令和各自复用条件分开，存储许可不等于无条件复用。 | 固定RFC9111原文§3.5/§4/§5.2.2.2/9/10；默认禁用、许可和各复用条件独立方面。 |
| 7 | 真实二义指代合理澄清即可，不猜默认对象，也不强制题外解释。 | ambiguous_station只要求区分两个合理对象；额外解释可选，猜默认对象不接受。 |
| 8 | 独立多文档事实不计联合推理；真实条件应用/比较/冲突/版本依赖另列。 | 14项独立事实组合调整分类；capability与cross_document_reasoning_eligible分离。 |
| 9 | 13条历史仅语义范围/版本/状态案例，长上下文容量、React性能和吞吐独立待测。 | performance_claim固定NOT_MEASURED；保留13消息语义案例，独立性能计划见报告。 |
| 10 | 版本继承分旧条件、保留、新增、适用和覆盖关系；每项绑定固定来源。 | 停泵/零压/记录/新版许可分层并绑定范围；两项记录继承争议继续待人审。 |
| 11 | Development优先、Regression保留曝光、Safety语义另审、工程控制代码测试；不继承Gold批准，Test单独托管。 | 默认变更争议视图优先Development；172语义/任务待审，10工程代码控制；曝光split不变，Test内容0。 |

通用A–G不变量覆盖问题范围、规范语义、物理/语义支持、执行阶段、会话证据、评测独立性和测试身份。每项规则在182行影响矩阵中都有APPLIES或NOT_APPLICABLE与理由；NO_CHANGE表示核查后不需修改，不表示模型通过。

正式Human意见仍须通过现有review模板/导入契约提交真实case/dataset绑定、检查项和声明材料。本政策记录不能填充审核人的决定栏。详情见 [交付报告](EVALUATION_POLICY_REVISION_REPORT.md) 和 [ADR0053](adr/0053-versioned-gold-policy-and-phase-aware-diagnostics.md)。
