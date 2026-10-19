# v0.3.0 release quality decision

2026-10-19 当前续进：发布仍为 NO_GO。最新实验性 v7 保持默认关闭；真实
36 位置对照两臂各完成 35/36，34 对完整包及候选状态一致，运行可靠性仍未
闭合。本轮没有新生成答案，原两遍 33 题 Gate A FAIL、Human=0 / HUMAN_PENDING、
独立 Test=NOT_RUN 保留。没有授权的 Test 入口不阻断 Development。
详见 [完整 JSON 绑定对照](V030_COMPLETE_ATOM_JSON_CONTROL_REPORT.md) 与当前 HANDOFF。

## 历史 Pilot 判定（原文保留）

建议：NO-GO_FOR_FORMAL_QUALITY_RELEASE。已有真实调用与答案证据，但缺少新版实际Human评分、充分校准Judge和独立Test，不能证明预冻结80%完整任务、85%方面、90%支持/边界目标。

基线实际状态 `{"UNKNOWN": 8, "ACCEPTED": 20, "FAILED": 4, "BLOCKED": 1}`。具体错误与缺失逐题保留，不能剔除难例后计算成功率。正式Release/Tag/Push/Merge均未授权、未执行。

执行必要条件给出的完整成功上限：20/32=62.5%。未接受最终结果的主质量任务不能记完整成功；该上限已低于80%目标，且尚未扣除已接受答案中的语义错误/遗漏。这是上限证明，不是Human质量评分。

最多可继续本地Development诊断或受限演示，明确标示质量待审；pool60、Agent及未开放运行能力继续default-off。不得称独立质量认证或RELEASE_READY。

下一轮前三类优先事项：实际Interpreter格式/意图契约拒绝；检索Pack缺必要条件与正文跨度；Agent/最终回答协议与语义完成。按真实Bad Case进行有限修复，保持原失败冻结。

正式发布最少缺证：Owner源文与必要方面批准；实际答案逐项Human评价与高严重性裁定；未曝光来源的独立Test保管/执行；修复后的有限新任务验证及完整工程/资源门禁。

下一轮不开展普遍BM25/Dense失衡调参：当前已观察到RRF截断及初始union缺失两类不同问题。只对冻结Bad Case做有限归因，先确认语义Gold，再验证初始召回缺失的准确条件。独立Test由独立保管者从完整曝光清单之外选择新的协议子主题/来源家族和固定版本，覆盖角色、强度、跨章依赖、纠正、拒答及Agent收敛；先核查授权/曝光身份，不读取或重用当前受保护Test内容。
