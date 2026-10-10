# E4-A Owner 非盲初步复核记录

治理状态：**OWNER_NONBLIND_PRELIMINARY_ACCEPTED**。
依据：Owner 在本轮对话中的明确意见，基于简化说明作出的非盲初步认可。
这不是逐条原文签署，也不是正式 Human Gold 批准；不作为 Gold approval、
ReviewImport、独立性声明或仲裁收据导入评测流程。本文不填充 Human Reviewer
身份、独立性声明或审核时间；Git 记录元数据不代表人类审核身份或审核时间。

Owner 认可全部 9 项候选的标准方向，无新增修改意见，原则上保留如下版本：

| Task | 原则上保留的 Gold 版本 | 记录性质 |
| --- | --- | --- |
| `e2-normative-must-followup` | `2-e4a-proposal` | E4-A 新版提案 |
| `e2-combine-partials` | `2-e4a-proposal` | E4-A 新版提案 |
| `e2-source-ownership` | `2-e4a-proposal` | E4-A 新版提案 |
| `e2-normative-must` | `1` | 原 Gold v1 |
| `e2-cloud-gpu-absence` | `1` | 原 Gold v1 |
| `e2-future-leap-absence` | `1` | 原 Gold v1 |
| `e2-version-invalidation-boundary` | `1` | 原 Gold v1 |
| `e2-cloud-counts` | `1` | 原 Gold v1 |
| `e2-usgs-provenance` | `1` | 原 Gold v1 |

版本与内容仍以现有 `review-03/<Task>/packet.json` 为准。三个新提案的
Gold ID 分别为上述 Task ID 加 `-gold`，版本均为 `2-e4a-proposal`；
本次意见不生成新版 Gold，不改变任何候选内容、哈希、PROVISIONAL 状态或
`review_receipt`。六项原 Gold 身份同样保留。

后续独立审核重点（先完成各自原文盲审笔记，再对照以下事项和候选提案）：

| 事项 | Task / 核验问题 |
| --- | --- |
| SHOULD 条件粒度 | `e2-normative-must-followup`：例外理由、特定情形、理解并仔细权衡后再选择不同做法的必要条件及 aspect 划分 |
| HTTP 外部规范范围 | `e2-combine-partials`：同一表示、条件性 MAY、强验证器及引用的客户端要求；外部 HTTP 规范能否及需要展开到何种范围，不能默默扩大当前来源 scope |
| 组织归属 | `e2-source-ownership`：组织与个人作者／机构署名的区别，IETF/NIST 归属依据，以及无 GPU 推荐证据时的部分拒答 |
| 缓存失效版本 | `e2-version-invalidation-boundary`：RFC2616 的 host 与 RFC9111 的 origin 边界、适用版本，以及允许失效与强制失效的区别 |
| USGS 测量属性 | `e2-usgs-provenance`：问题中的“测量属性”是否仅需标题所列主题，还是需要更具体的属性证据；标题／作者证据组是否足够 |

正式 Human Gold 仍缺：两位真实、独立审核者的原文审核、真实身份与托管／
独立性证明、实际审核时间、逐项决定及理由；如有分歧，须由真实第三人按
精确绑定作出仲裁。Owner 本次已曝光意见不能代替上述任何一项。
实际 Human Gold=0、答案评分=0、Judge 调用=0、eligible pairs=0，继续待审。

下一次从本地 `.runtime/evaluation/e3/e4a-20261010/review-03/owner-review.html`
开始，由组织者按[审核操作](EVALUATION_E4A_REVIEW_OPERATIONS.md)分别交付
`<Task>/blind.html` 和原文访问。独立原文笔记保存前，不分发本治理记录、
Owner 索引、候选建议或同伴结论；之后再比较提案并填写各自决定表。

本次仅记录治理意见和整理交接。E2/E3 原始实验、历史 Gold、ScoreRevision、
费用记录及现有审核材料不变；不启动开发、付费模型或新实验。
科学准备度及其来源独立性限制仍见[集中交接](EVALUATION_E4A_READINESS.md)。
