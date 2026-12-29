# 0399 · 把一张结果表和提到它的原文一起带回研究议题

状态为可选试验。沿用[研究议题](0395-investigation-workspace.md)和[进度记录](0396-research-progress.md)。不调整默认配置、普通 RAG、Agent、首次答复或模型访问。

## 什么时候值得用

研究者问某种新算法是否更快、效果也更好。原表区分学习时间和评价指标，几页外的作者分析还提到另一项指标。单看“更快”容易误解成实际传输耗时下降。需要对照三件事，分别是比较对象、数值所在行列和解释这些数值的那段原话。修改判断时还要能回到这次核对的原件。

已有方案能按原问查正文、匹配表格，或为计算单独选表。它们仍然适用于找一句原话、核对邻段和比较指定的两行。困难在于跨位置的两处信息很难一起保存。关键词不足时，按英文表号再搜一遍能救回不少段落，代价是需要先找到正确的题注，重新输入、切换和比对。正文里的表号与文件中第几张表也可能不同。

- [Zotero 的公开讨论](https://forums.zotero.org/discussion/108343/feature-request-opening-figures-on-side)里有人希望同时看正文和图，担心浮窗遮挡或字号太小。[另一处讨论](https://forums.zotero.org/discussion/114576/feature-idea-split-view-floating-window-in-pdf-reader-for-simultaneous-viewing-of-text-and-figures)也提到手动分屏。这些帖子有交叉，不能按帖数推算需求。此处选择能独立滚动的原文与表格，窄屏纵向排列，保留全宽展开和具体位置回跳。
- [TableTale](https://arxiv.org/html/2602.22908v1)探索从提及位置定位表内区域。借鉴其并置思路。当前只提供同一份材料内的原文定位，拒绝在没有可靠依据时推断某格对应哪句话。
- [GROBID 对表格引用的处理](https://github.com/grobidOrg/grobid/blob/0e51cf77c4ef4829843a988756d71548ad1a757f/grobid-core/src/main/java/org/grobid/core/document/TEIFormatter.java#L2755-L2917)及[测试](https://github.com/grobidOrg/grobid/blob/0e51cf77c4ef4829843a988756d71548ad1a757f/grobid-core/src/test/java/org/grobid/core/document/TEIFormatterTest.java#L296-L426)给出了标签匹配与宽松回退的参考。在涉及不同方案、版本和多级表号的核对中，我们优先保留空结果。没有移植代码或引入服务。

## 最小方案

1. 在已开启研究工作台的 API 进程上另外设置 `CW_READING_TABLE_DISCUSSION_ENABLED=true`。需要 `CW_READING_RESEARCH_ENABLED`、`CW_READING_TOPIC_EVOLUTION_ENABLED`、`CW_READING_SOURCE_CHECKS_ENABLED` 同时开启。能力来自认证后的 `/v1/runtime-capabilities`。限定已授权且仅有一个选定版本的 Word 导读。没有后台预读表格。点击「找原表」直达目录。也可以从「只查本文」进「原表与条件」。
2. `sources.project` 校验授权版本和原件，按版本、范围、索引戳和投影种类隔离缓存。`research_tables.build_index` 保存旧的严格布局和另一个可选视图。只有新视图允许复用既有的 Word 文本换行还原。原有表格位置和旧命中列表保持独立。目录总量以既有可查表为上界，条目预算 240000 UTF-8 字节，缺项显示总数。编号取自已验证的表前题注，显示物理顺序供对照。
3. `GET …/readings/{turn_id}/research/tables/{number}` 以文件中的物理表序重建一张表。`table_discussion.discussion` 检查同一版本中完整可读的 Word 普通段落，定位有明确边界、写法一致的编号。一个段落最多计一次，起点用 Unicode 码点。遇到另一个可疑同号题注，不给出自动对照。标题、公式、自动列表和不完整存储片段不用于解释段。保留 160 个位置、5400 个字符、最多 6 段的原限制。按原文顺序逐段试装，装不下跳过整段，并提示匹配总数。没有截断后充作完整引文。
4. `discussion-v1` 和 `context-v1` 有不同的证据键和摘要。收录时只上传阅读标识、表序、视图及选择摘要等控制信息。服务端在授权范围内重建并比对。单元格和提及段均保留可逐处回查的原文标识。客户端再次检查同一来源、顺序、位置、文本哈希、网格占位与跨片段边界。后续搜索沿用 `research_findings.quoted`，只有实际格内原文可以作为表格搜索的依据，题注、提及段和个人判断不会偷偷扩展下一问。
5. 使用者自己决定哪个指标可比、是否确认、何时重查或撤回。个人判断与原文分开，未经确认的判断不进小结。保存、进度和重开复用 PostgreSQL 中的修订、乐观锁和幂等操作。客户端不另存一份可变正文。

## 边界和回退

没有新表、迁移或重建索引。先部署兼容的新读端再启用。关闭开关后隐藏新入口，停止新选择，已提交操作的重试和旧记录仍可按原布局读取。写入过新视图的库需要保留能理解该布局的读端。直接换成旧二进制不能保证重开新记录。旧记录不迁写。

相同表号只是检索线索。段落可能是图注、别篇文章的引用或并列讨论。遗漏未能识别的重号、简称、范围和图像时，需查原件。单个项目选择、图中读数、常识或用户判断都不能替代作者原文，也不能把提案写成正式结论。此流程没有判断指标的好坏方向或进行条件归一化。

复核时分别记录原问首次可答、另搜次数、表格可见范围、解释段、可一起收录、原件回跳、修订重开和撤回。比较时保留旧的题注检索和手选表格作为强对照。测试入口为 `tests/test_reading_source_tables.py`、`test_table_discussion_is_a_checked_choice_and_survives_switch_off`、`source-grid.test.ts` 和 `research-brief.test.tsx`。不能将测试或作者操作时间用作外部用户效果。
