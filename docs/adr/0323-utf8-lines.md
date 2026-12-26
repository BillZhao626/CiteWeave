# ADR 0323 · 文本保留物理行号与原始字节

问题来自真实的阅读入口。把 Markdown 转写到 Word 既增加副本，又会遗失空行、缩进含义和可复查的原始位置。

## 采用

两条显式本地配置 `text-lines-v1` 和 `markdown-lines-v1` 共用原有上传、任务、封闭索引、发布、检索和原件存储。它们禁止外部模型，不能从缺少策略字段推导出外发许可。只接受 UTF-8，单个 4 MiB，至多 10 万物理行和 2 万规范块。按现有每块 960 码点分段，保留原本的检索容量检查。无法组成一个完整段落的输入在建任务前报告。上限是本地实现的保护，不代表通用文本的最大可行大小。

[原文适配器](../../src/citeweave/text_lines.py)在原始字节上识别 LF、CRLF 和 CR，首个 BOM 不进正文，空行计入行号。行号从 1 开始，整行字节区间从 0 开始，前闭后开。沿用现有原生块和证据协议，片段偏移仍为段内 Unicode 码点，不伪造物理页。对 Markdown 仅识别有限的显式标题，围栏、缩进、引用、部分标记与分段长行只在原始视图核对，避免从示意代码中建立决定。无法证明完整的议题保留标题并说明限制。复杂嵌套 Markdown、跨行语义、公式和表格不保证识别。

[导读](../../src/citeweave/briefing/sources.py)检查原件、定位和分段内容。重开时以原始字节重核引用行。[原文件行](../../apps/web/src/reader/literal-file.tsx)按需检查原件 SHA-256、行身份和行文本 SHA-256，渲染纯文本窗口。分组或版本变化清除旧视图。不解释 HTML，不追踪资源地址。

## 考虑过的实现

[markdown-it-py](https://github.com/executablebooks/markdown-it-py/blob/c62983f1554124391b47170180e6c62df4d476ca/markdown_it/rules_block/state_block.py)在解析器保留行首、行尾和缩进。[换行处理](https://github.com/executablebooks/markdown-it-py/blob/c62983f1554124391b47170180e6c62df4d476ca/markdown_it/rules_core/normalize.py)适合生成规范化文本。我们更需要跨处理链可验证的原始行，选择独立的受限扫描器，不引入 HTML 渲染和二次转录。没有复制上游实现，也不宣称完整支持 CommonMark。

## 迁移

只增添配置、适配器和 API 的格式枚举，沿用版本元数据及已有 Alembic 结构。旧文档无需重建，索引重建复用已发布原生结构。停用时可在上传入口限制新配置，保留可读已有版本的后端与前端。
