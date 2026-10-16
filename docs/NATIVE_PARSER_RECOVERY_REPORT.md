# Native Parser Recovery — 2026-10-16

**8/8 固定 PDF 原生解析通过；110/110 源侧精确范围可投影。**
这是物理文本与定位验证，Human Gold 仍未批准。实际持久版本与检索结果另见本轮真实检索报告。

| 固定来源 | 原失败页 | 原失败字形 | 修复后的精确范围 |
| --- | ---: | --- | ---: |
| RFC9000 | 151 | 作者栏两次 EDITOR，共12字形 | 21 |
| RFC9001 | 52 | 作者栏两次 EDITOR，共12字形 | 9 |
| RFC9002 | 42 | 作者栏两次 EDITOR，共12字形 | 16 |
| RFC9110 | 无 | 原来已支持 | 4 |
| RFC9111 | 无 | 原来已支持 | 10 |
| RFC9114 | 无 | 原来已支持 | 24 |
| RFC9293 | 无 | 原来已支持 | 16 |
| MQTT5 | 无 | 原来已支持 | 10 |

三份失败 PDF 的 Identity-H 字体 `NotoSerif-Bold2` 在 ToUnicode 中把 CID4–9
明确写成 U+FFFD，产品正确地拒绝。嵌入 TrueType 子集没有 Unicode cmap，不能
依靠普通编码回退推断。逐份核查原内容流、CIDToGIDMap、字体和 ToUnicode 字节，
并渲染末页确认六个小型大写字形为 `EDITOR`。这不是规范正文、公式或否定条款，
也没有用 Gold/参考答案推断正文。

新显式 Profile `telecom-protocol-pdf-v2` 使用
`glyph-structure-v3-rfc-editor-map-v1`。恢复要求原 PDF SHA、页数、嵌入字体 SHA、
ToUnicode SHA、Identity-H、Identity GID、唯一字体及六个原 U+FFFD 映射全部匹配。
只将这六个 CID 映射为 `EDITOR`，不删除字符、不替换页面、不更换原 PDF。
未列入的 PDF/字体或其他无法恢复的字形继续 fail-closed。

原 v1 Profile、原 Canonical 和原 Gold offset 不变。新 Profile 的 normalizer、
parser 和 profile hash 有独立身份；即使另外五份文档文本相同，也不声称其新
canonical hash 与旧版本相同。作用域 UUID 同样参与 canonical 身份。
没有 schema 迁移、默认参数切换或生产重新摄取。

实际逐字形差分：三份 PDF 各仅12字符变化，所有其他字符、字符顺序及几何字段精确
一致；另五份 PDF 的原生文本、block ID 与几何同旧解析器一致。八份文档各重复解析，
同作用域 canonical hash 一致。全部110条 Gold 使用既有显式空白/七种排印连字投影，
得到原生字面 offset/quote hash；否定、主体、数字、公式和标点没有模糊匹配。

原始异常链、依赖版本、失败字形坐标和渲染页保存在忽略目录
`.runtime/evaluation/retrieval-20261016/`：`primary-rfc*-original-failure.json`、
`parser-verification.json`、`glyph-diff-proof.json` 和相应 PNG/log。三份原 PDF
的 SHA 分别为 `24f411581702fea968f554264a629a80aa5a03a2a959733063391575256edcc7`、
`1cbf86bfbde67ed62f841af84edc8009a0bf9b7e5571babeee0b83d1a1211a15`、
`d01a2adb6a0221ac152d96e2bfe65dc817ef0ee7d2a50c62861414caa3bf8260`。

限制：这是有限来源与有限字体的明确恢复，不宣称支持任意损坏 CMap、任意多栏排版或
任意 PDF。pdfminer 的其他原生 CMap 警告仍原样保留。19项重点测试包含未知来源、
同名字体但身份不符、页数不符、替换字符拒绝、旧 Profile 文本/几何、重复解析与
AND/OR 范围控制。原始 PDF 全量验证为真实本地材料；小型回归夹具为原创合成材料。

架构与替代方案见 [ADR0056](adr/0056-source-bound-native-glyph-recovery-and-real-retrieval-baseline.md)。
