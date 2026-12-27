# 0352　用 Word 小节核对建议的适用主题

状态为可选实验。默认关闭，读者仍可打开曾在开启时保存的结果。

## 需求和失误

选择两份署名材料后，一方在建议正文里提到主题，另一方只在段落标题里交代主题。过去后一方显示没有明确建议。页上出现术语也可能只是观察、示例或另一节内容，不能用距离推定适用范围。

## 决定

保留原来对签名、主句、编号和从属条件的筛选。只对正文没有命中的一方、明确询问或沿用的单一原词，尝试确认该词是否出现在所属小节标题里。自动猜出的共同主题、同义扩展、多个条件和未核对署名的材料不进入此路径。

`word_scope.section_owners` 从已授权的同版本原件查找内部样式关系。`w:pStyle` 指向段落样式 ID，标题等级来自直接或继承的 `w:outlineLvl`，不靠字号、文字外观或样式名字。表格不能充当正文标题。层级无法确认、样式循环、标题不在可引原段、不同小节的条款和多条候选都不补。所属关系不代表建议已被接受，标题也不赋予建议新的谓词。

`submissions.heading_proposal` 只接受一条完整建议。原有引用先生成，再追加标题与建议，正文匹配列表仍只计正文命中。工作台分别打开标题、主句与从属条件。继续问原句时，`revisit.Review.verify` 重查上一轮已提交的归属、层级与样式摘要。重开、新读、查词和列表都要重新核对文件身份。没有把标题拼进原句。

## 替代、范围和回滚

扩大相邻窗口会跨入观察段，改变规范文本或在入库时重写样式会使旧引用失去可比性。选择只在阅读路径解析小节。仅支持可精确定位的 Word 主体段落，不能代表全文语义覆盖率。长标题、无有效样式表、复杂的多层主题和冲突候选保持原结果。

配置 `CW_READING_PROPOSAL_HEADINGS_ENABLED` 与署名提案功能配合使用。关闭恢复旧的写入策略。已有记录必须用支持该证据字段的版本打开。兼容未含 `proposal_heading` 的旧记录，字段为空时继续省略。无数据库迁移、索引替换或规范位置变更。不调用生成模型。

## 验证依据

- [Word 的段落样式关联](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.paragraphstyleid?view=openxml-3.0.1) 与 [大纲层级](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.outlinelevel?view=openxml-3.0.1)。
- [python-docx 的类型及 ID 查找](https://github.com/python-openxml/python-docx/blob/e45454602b53e8e572b179ccf1c91093ec9f4ed7/src/docx/styles/styles.py#L107-L117) 对未知 ID 有显示回退。用于引用时宁可中止归属。
- 原创 Word 样本覆盖编号、样式继承、错位、相邻材料及复查。集成测试需实际存取 PostgreSQL 和原件。物理定位与语义支持分别判断。
