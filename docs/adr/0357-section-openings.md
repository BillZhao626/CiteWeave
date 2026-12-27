# 0357　从同名标题回到原文，分开判断引用是否支持结论

## 观察

提案首段可能省略标题中的对象。只查正文会漏掉这一段。把同一标题下的建议都列入回答则有相反的问题。例如标题写着某款设备，首段可能介绍另一型号。即使署名、字节位置和段落样式全部正确，首段也不能支持关于前者的结论。

[Docling 的 HybridChunker](https://github.com/docling-project/docling-core/blob/main/docling_core/transforms/chunker/hybrid_chunker.py#L427-L503) 在相容的标题与长度条件下合并文本。[LlamaIndex 的 SentenceWindowNodeParser](https://github.com/run-llama/llama_index/blob/main/llama-index-core/llama_index/core/node_parser/text/sentence_window.py#L103-L139) 将原句和用于补读的窗口分开。[ALCE 的 compute_autoais](https://github.com/princeton-nlp/ALCE/blob/main/eval.py#L327-L376) 分别考察引用的共同支持以及单条引用的必要性。这里借鉴的是范围和判据的分离。没有引入这些依赖或运行自动蕴含评分。

## 决定

1. 新的提案回答保留同一建议及其条件的匹配。可选的[单条小节建议](0352-proposal-sections.md)仍独立受控。恢复曾经保存的 `word-opening-v1` 时，按原有证明重新检查。新回答不会把一段邻文按这个标记加入结论。
2. 只对本轮已核对的多份署名材料、明确询问的单一原词提供入口。`FindSection` 从已提交的问题读取主题。只承认有唯一同名标题、紧跟可定位提案的 Word 小节。`word_scope.opening_owner` 检查原始 XML 的相邻关系、标题层级、所属与连续条件。表格、空段和不明结构会中止证明。检索排名或解析后段号连续都不能替代这一步。
3. `search_scope` 先检查工作区、资料库、本轮有效版本和已确认的文件信息。小节查找保留确认过的署名和编号，事务结束前仍比较持久版本的原始绑定。只把标题命中返回给页面。不向客户端返回相邻段落或全文。
4. 前端在符合范围的回答上查询未摘录的同名标题。有匹配才显示「查同名小节」。查询不阻塞已核验的回答。TanStack Query 在本轮页面内复用定位信息，无订阅后即回收。点开位置时 `OpenSection` 另行核对范围、版本、标题坐标和原文指纹，使用原有连续阅读窗口。用户改为键入普通词时退出小节模式。

## 成本与限制

定位需要一次额外的只读请求，服务端会访问原件做结构校验。标题可能过宽、重复、仅用视觉样式表示，也可能与提案讨论的主体不同。读者可以继续做字面查找。没有匹配不表示某方反对。打开相邻内容不会增加发言、引用和记忆，也不会自动补全回答。

## 测试、部署与回退

`test_reading_section_opening.py` 覆盖重复、打断与样式边界。`test_reading_integration.py` 通过真实存储测试署名、错误坐标、其他工作区、过期证明、重复提交及旧答重开。前端测试核对主题、版本、字符与原段哈希。

沿用 `/find` 和 `/find/open`。新增独立的请求类型，既有字面与同段请求不变。先升级服务再部署前端。需要停用入口时回退前端，保留识别既有回执的服务。没有 PostgreSQL 迁移，也无需重建索引。
