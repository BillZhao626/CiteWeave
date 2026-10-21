# 现有官方原件的产品导入与引用定位

2026-10-21。没有新增下载，没有发送3GPP正文给外部模型，也没有启动跨领域
付费问答。原件、解析产物及完整 LocalBlobStore 均保留在本地忽略目录；审核包
只允许包含此次元数据、状态、身份、哈希和限制，不包含正文、公式或表格。

固定 d30a4fd，通过实际 FastAPI 上传、持久 Version/Job 和真实 ingestion worker
检验一份 TS 与一份 RAN1 文件。worker 同步调用，不把 Celery/Redis 投递说成
已测试；没有创建 QueryRun 或 Provider Phase。全部工作只使用 UUID/OID/marker
栅栏的自有数据库、精确登记的自有索引和已验证的 loopback 模型进程。

|实际文件|实际产品状态|定位结论|
|---|---|---|
|TS 38.212 v19.4.0 官方 PDF|FAILED_FINAL：unsupported_glyph_to_codepoint_mapping|Type3 字体没有可信字符映射；0 Chunk、0索引、没有暴露 READY|
|R1-2606915 的 metric clarification PDF 附件|READY / PUBLISHED|1页、40 Chunk、22 Child；40条精确引用均可经产品结构接口定位|

RAN1 文件只是技术附件，不是完整主报告、会议共识或正式规范。它与另一已获
文件内的相同成员是同一 SHA256，不计为第二份独立证据。原 PDF 字节经授权
内容接口取回，哈希与官方原件相等；全部40条 span 的原文、版本、偏移和几何
逐项相等。每条 span 的 quote、offset、geometry、scope、version、source hash
篡改均被拒绝；其他 workspace 的原件与结构请求均为404。

同版本 TS Word 原件作为能力边界检查得到415，未创建 Version；现有 API 仅
接收 PDF。本地读过 Word 或公式结构不等于产品已经支持 Office 导入。不能
以转换 PDF、猜字符、丢失公式或伪造页码掩盖 TS 的真实失败。

实际7次本地模型 HTTP（5 tokenize、2 embed）均为200、各一次 attempt；
0 Provider、0 Judge、0 Agent、0付费逻辑任务。未测量答案语义质量。源文件和
460项产品/迁移输入在核验前后一致。成功发布、接口取回和引用检查后，精确
清理本次索引并移除自有测试数据库；LocalBlobStore 与权威记录仍保留。
因此 READY 是此次真实核验中观察到的状态，不代表留下了常驻业务知识库。

首个核验脚本误把合法失败状态期望为 FAILED，断言终止；原脚本、计划、失败
及清理记录保留，0模型请求。唯一一次准备恢复只改为 FAILED_FINAL，并在断言
前记录真实状态，未修改产品。恢复执行的两份结果如上，不拼接不同尝试。

执行后新鲜环境证明：自有数据库0、自有索引0；原39个容器保持停止，总41个
容器与27个卷身份不变。C盘可用9,889,468,416字节，D盘68,770,373,632字节；
这些是时点读数，不是新增存储清理收益。没有全局 prune、卷或历史数据清理。

最小阻断仍是 TS 的可信字符映射与主 RAN1 Office 原件导入能力，归属解析适配
与格式契约。当前只完成了一个技术附件的导入与引用工程验证；未通过3GPP
领域泛化验收，12题 Development Transfer 仍 NOT_RUN。先处理可验证的格式
支持问题，不扩大语料或开展跨领域付费 E2E，不修改原 RFC Gold 或发布门槛。

权威记录为忽略目录 `import-probe-preparation-01/product-import-draft-03/`，
其中 verification-summary.json 关联全部保留文件与哈希。Human 与 Independent
Test 状态保持 HUMAN_PENDING / NOT_RUN，发布仍 NO_GO。
