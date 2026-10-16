# Judge diagnostic and calibration boundary

实际Judge分母：`{"NOT_RUN": 16, "SCORED": 10, "BLOCKED": 11, "INVALID": 4}`；预算上限30请求，Owner上限44。沿用版本化predicate-v4与当前Core Rubric，原输入、raw输出、schema/plan绑定及INVALID均保存。

Human标签0，实际配对0；AGREEMENT_NOT_MEASURED / CALIBRATION_INSUFFICIENT。Precision/Recall/F1、漏判率和正式准确率均不可计算。模型别名不能当作不可变模型快照。

原始12项输入BLOCKED均未发送；独立v2只从实际excerpts省略boxes坐标，保留全部原文/版本/偏移及prompt_json，逐项可恢复等式验证。沿用原grant、账本、费用和截止时间，未重置任何额度。首个v2评分输出4096 Token触顶，INVALID且传输UNKNOWN；立即停止，其他11项仍BLOCKED。原始3个INVALID未重跑。

有效评分集中在固定证据不足回答，不能据此评价其余实质答案。Judge有将source_reference和actual context混用的诊断风险；人审需逐项核对context_support/refusal_correctness，不能把Gold页面当作模型已见内容。

每个必要方面、条件、角色、规范强度须逐项人审。特别检查上下文不足时遗漏条件却被Judge判PASS的历史风险。Judge分段为完整非空输出行，可能一行含多个事实；这是开发诊断局限，不能称完全原子主张标注。

人工导入须绑定相同输出/证据/segmentation/rubric和实际reviewer声明，复用Core现有import_human与paired_calibration/calibration_statistics。空表不构成真实标签。
