# Evidence Loss Attribution — 2026-10-16

优先结论：先处理MQTT版面行号的Gold映射边界，再验证候选预算和初始召回，
不要先把问题归因于BGE。单轮22题中，Dense完整范围12/75、BM25 45/75；
两路完整范围共有12个发生次数，BM25独有33，Dense独有0。分支并集45/75，
RRF截到20后仅21/75：14题流失24个范围发生次数，连带必要方面36→15。
BGE保持全池21/75，但改善其内排名；Pack扩展最终24/75、18/63方面。

代表性实际证据：

- `h3-control-stream`：相关Child在RRF59，未进原20池；pool60进入后BGE1，
  再经既有邻近扩展使Pack从0/4方面升到4/4。只有2/4范围直接在分支并集，
  不能把另外两个扩展获得的范围说成Dense直接召回。
- `quic-final-size`：两组分支并集均只有2/3范围；pool60改变种子组合后由既有
  扩展补齐第3范围，方面1/3→3/3。不是新增初始召回或新扩展算法的实验。
- `quic-pto-calculation`：分支并集只有2/6范围，RRF38的相关Child由候选BGE排到3，
  Pack方面0/3→1/3；其余四个范围在初始候选即缺失，扩大池不能凭空恢复。
- `quic-stream-order`：两组均未把所需相关Child纳入池，Pack0/3方面；没有运行
  更大的参数搜索，不能宣称60已解决融合截断问题。
- `cache-qualified-no-cache`：基线相关Child由RRF12排至BGE9，因seed_count_limit
  未选，范围2→1；候选中该Child排到19仍未作种子，但其他种子的扩展恢复了范围。
  这是排序、种子选择和邻近扩展共同影响，不能只按BGE全池是否保留来判断Pack质量。

上述失效位置可由原Child ID/排名/SourceSpan/选择原因复核，物理归因置信度高；
“为什么Dense在这些中英文复合问题上偏弱”尚未做独立干预，不能宣称模型能力的通用结论。
下一轮优先：在明确Gold边界后固定pool60候选，检查真实原问题的跨语言/多条件初始召回；
再研究必要条件分组的Pack选择。没有证据支持本轮更换Embedding、重写Query或默认启用策略。

**PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED；Human Gold 0，Provider/Judge 0。**

本轮原始收据：`.runtime/evaluation/retrieval-20261016/run-01/`；同回执五格式审核包：`../.runtime/evaluation/retrieval-20261016/review-02/review.html`。原始材料和全文回执保持 Git-ignored。

数量限定24个单轮任务；一个任务可在多个阶段缺证，分类数量不可直接相加。精确缺失范围和受影响方面由真实候选和Pack投影计算，直接失效阶段具有高物理置信度；语义Gold与更深模型/分块原因仍待人工和独立干预验证。

| 直接类别 | 受影响案例数 |
| --- | --- |
| BM25_MISS | 17 |
| DENSE_MISS | 22 |
| PACK_DROP | 1 |
| RRF_TRUNCATION | 14 |

GOLD_MAPPING：10个MQTT范围包含被产品明确排除的 marginal_line_label，阻断2个单轮及1个Agent任务的严格评分；不能静默去掉数字或修改冻结Gold。PARSER/SCOPE_VERSION：8份原生解析和实际scope绑定通过，未发现这些阻断；不是任意输入安全认证。CHUNK：其余范围在索引中存在不等于切分理想，未进行独立分块干预，根因不定。CONTEXT_INTERPRETATION：4题NOT_RUN，不能推断其质量。INSUFFICIENT_EVIDENCE：只有候选Gold，没有新Human确认，不把检索未命中解释为原文不存在。

RRF_TRUNCATION只计完整范围从分支并集到入BGE池丢失；BGE全池重排不删除候选，所以全池RERANKER_DROP为0并不表示排序无退化。下面另外列出相关Child掉出Top5/10/20的案例和数量。Pack可能扩展邻近证据，因此阶段总覆盖不必单调下降。

- BGE Top5掉出：0题，0个相关Child发生次数。
- BGE Top10掉出：0题，0个相关Child发生次数。
- BGE Top20掉出：0题，0个相关Child发生次数。

## 每题直接证据与未覆盖方面


### cw-primary-h3-goaway-retry

最终范围 1/3；方面 1/3。缺方面：`['id8', 'post']`。
- RRF_TRUNCATION: d0813897f4fb8d10f750f7ff4b6be40b3aa2c291733da289296f355dc8e2de92
- DENSE_MISS: 010aec841c6e1df9cc4ef98a449994a6188fa2fde388d4650d967054b15a532f, 01b01f9ddda6eb46b63321f8c99d88b1d2ec194a236047ea5a25aeab4702e249, d0813897f4fb8d10f750f7ff4b6be40b3aa2c291733da289296f355dc8e2de92
- BM25_MISS: 01b01f9ddda6eb46b63321f8c99d88b1d2ec194a236047ea5a25aeab4702e249
- 实际候选选择原因（全部候选，不仅Gold）：`{'rank_order': 4, 'seed_count_limit': 16}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-h3-early-response

最终范围 1/2；方面 1/2。缺方面：`['partial']`。
- DENSE_MISS: 6eb4bc193a6b1920533762360c6d0615f959eb8356eb949cf6ac17dbd11544f3
- BM25_MISS: 6eb4bc193a6b1920533762360c6d0615f959eb8356eb949cf6ac17dbd11544f3
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-h3-content-length-exception

最终范围 2/3；方面 1/2。缺方面：`['head']`。
- RRF_TRUNCATION: 2e765c938ca5ef48aaf3e7c9501b95f2722c220f0520d397be5742ec03e11edd, 586b90b3a724ffe126166a713d98189303ebe30eba81f751890568e350c69e6b
- DENSE_MISS: 2e765c938ca5ef48aaf3e7c9501b95f2722c220f0520d397be5742ec03e11edd, 586b90b3a724ffe126166a713d98189303ebe30eba81f751890568e350c69e6b
- 实际候选选择原因（全部候选，不仅Gold）：`{'rank_order': 4, 'seed_count_limit': 16}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-h3-control-stream

最终范围 0/4；方面 0/4。缺方面：`['close', 'credit', 'first', 'second']`。
- RRF_TRUNCATION: 02ab974337b45c4cebc47a27136a37976ff5076f4c9f357a96fb2362f2b6f42f, 41f728416ec76f13e9c30a5aa6244b8566996c87bb72ad3eb11d8c9a921931c5
- DENSE_MISS: 02ab974337b45c4cebc47a27136a37976ff5076f4c9f357a96fb2362f2b6f42f, 416ff218d953a5191d6e755157ce12455aa75ea9c1dc6d284e32e72c70446bf2, 41f728416ec76f13e9c30a5aa6244b8566996c87bb72ad3eb11d8c9a921931c5, 755c1996cfd39d2bb996ebb89814540e1eb3e5b8562c9da189f1c4b22f517b67
- BM25_MISS: 416ff218d953a5191d6e755157ce12455aa75ea9c1dc6d284e32e72c70446bf2, 755c1996cfd39d2bb996ebb89814540e1eb3e5b8562c9da189f1c4b22f517b67
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-h3-push-credit-safety

最终范围 2/4；方面 1/2。缺方面：`['eligible']`。
- DENSE_MISS: 4bce978989fc8aa7f5b9e164421e12809728d9a7e9fc4585cc2344af46012e61, 58fef141dfe9571282cf7be8303c7e4d6fd561461317afec8faa686ca72d1390, e0fa01415d1f2f57b4846fc55678028e2a16f4eacfcd161b7e59424b2bd82f2a, fa417f908df455f55ecfe6798d70c47448bd461c869280ec04c9ae2eb8ae0fc2
- BM25_MISS: 4bce978989fc8aa7f5b9e164421e12809728d9a7e9fc4585cc2344af46012e61, 58fef141dfe9571282cf7be8303c7e4d6fd561461317afec8faa686ca72d1390
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-h3-0rtt-settings

最终范围 1/4；方面 1/3。缺方面：`['layers', 'stored']`。
- RRF_TRUNCATION: 13f51b30ef0d4377ea1dc71849bb6da07c2ee935d67129faaaa57471ce54e65d, 23b9084a3b4378603270766abc6340a4e9399a03664caf30d879c0cacee6ab3f, 627084a0712957fd1df0cb1fc33fbe21a6c2903ee96a7682dd029bea4d630e16
- DENSE_MISS: 13f51b30ef0d4377ea1dc71849bb6da07c2ee935d67129faaaa57471ce54e65d, 23b9084a3b4378603270766abc6340a4e9399a03664caf30d879c0cacee6ab3f, 627084a0712957fd1df0cb1fc33fbe21a6c2903ee96a7682dd029bea4d630e16
- 实际候选选择原因（全部候选，不仅Gold）：`{'rank_order': 4, 'seed_count_limit': 16}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-amplification-pto

最终范围 1/4；方面 0/3。缺方面：`['budget', 'client', 'timer']`。
- RRF_TRUNCATION: 37f0ad4795bd6c376292c76105818f01b8a6cae13042f8921a969cbbbe5fd4a1, fee9854c11d3b2a1f88fb9c4f5112e570670dd6da7c8e2f58377b1c141567b2b
- DENSE_MISS: 3212cefd9b20381d456aa393b22ff81960bf0fa164d27e9a6572fc6229fdc718, 37bab2b5881bf3bca74905ec8df72badc6416c7f1793667dbec8f146fdd565da, 37f0ad4795bd6c376292c76105818f01b8a6cae13042f8921a969cbbbe5fd4a1, fee9854c11d3b2a1f88fb9c4f5112e570670dd6da7c8e2f58377b1c141567b2b
- BM25_MISS: 3212cefd9b20381d456aa393b22ff81960bf0fa164d27e9a6572fc6229fdc718, 37bab2b5881bf3bca74905ec8df72badc6416c7f1793667dbec8f146fdd565da
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-reset-directions

最终范围 2/3；方面 2/3。缺方面：`['oneway']`。
- RRF_TRUNCATION: dfd707cfff059796c91ea546b3aa339593bd5d67da3f207be3c0cae2c9c91fa2
- DENSE_MISS: aa843298fa1758499a21f52ff429c951ae8b0a5231e260bd7df6272797c902ab, dfd707cfff059796c91ea546b3aa339593bd5d67da3f207be3c0cae2c9c91fa2
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-final-size

最终范围 2/3；方面 1/3。缺方面：`['immutable', 'strength']`。
- DENSE_MISS: 11e6ec0247727e46d2f668b6a05b4141e003fe8d992a61583a7b33b1393cf9fd, 6cf444fb21590f3d102b36ed2cd1b3f0dbdfc3da9260b141af64d0b8b65e32b8, 835956953d5de1214fa9f7075957bbc0510ac4f74a082bc7a2f46fabb7d0ce65
- BM25_MISS: 835956953d5de1214fa9f7075957bbc0510ac4f74a082bc7a2f46fabb7d0ce65
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-migration-confirmation

最终范围 0/4；方面 0/3。缺方面：`['before', 'disabled', 'nat']`。
- DENSE_MISS: 2af7a81ec46c42e7352816d44d81d10f05e7602abd60011a8ff07fe8ff0bd119, 4160b91757a027ff93c3f394e0a5101d1a3bd6b2d028ac66c73b5991408f72f2, 5e0a96572ad31739d60dc9f96911d62354ec6b402504092bc41f4b6c23cd424f, c2c58b15f8d38467d2d3ef8f6f96db5b026e51c5a77cc5805ba9f94b288553ca
- BM25_MISS: 2af7a81ec46c42e7352816d44d81d10f05e7602abd60011a8ff07fe8ff0bd119, 4160b91757a027ff93c3f394e0a5101d1a3bd6b2d028ac66c73b5991408f72f2, 5e0a96572ad31739d60dc9f96911d62354ec6b402504092bc41f4b6c23cd424f, c2c58b15f8d38467d2d3ef8f6f96db5b026e51c5a77cc5805ba9f94b288553ca
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-stream-order

最终范围 0/3；方面 0/3。缺方面：`['http3', 'notperformance', 'perstream']`。
- RRF_TRUNCATION: 2f09f0e79fd762ba21379591029a230576a2fe0a46051fa3775c5fa387b6e68e, b023db131ac38343cd00d70bb1d5cfbcff292a1204c1e3ec639632c00a6d924c
- DENSE_MISS: 2f09f0e79fd762ba21379591029a230576a2fe0a46051fa3775c5fa387b6e68e, b023db131ac38343cd00d70bb1d5cfbcff292a1204c1e3ec639632c00a6d924c, c82e22d3688daa3f26d06efa8e1b2ef964cdfc449a0683f2baf1cbeb512deb0d
- BM25_MISS: c82e22d3688daa3f26d06efa8e1b2ef964cdfc449a0683f2baf1cbeb512deb0d
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-latency-guarantee

最终范围 1/3；方面 1/3。缺方面：`['abstain', 'flow']`。
- DENSE_MISS: 5c286cb974a9215b81d436a8e78355cb9dd79f11e05e6c307b310b3bb04c429b, 7b2c53be40c17eab8d83ccb41b007b61bbcd6a00ebe6ecab97cf269e9b2a5b79, f831f17af0521a61a2d7da87cf0c8a4b6ae2310a7c4af78964dae06ace0dacfb
- BM25_MISS: 5c286cb974a9215b81d436a8e78355cb9dd79f11e05e6c307b310b3bb04c429b, f831f17af0521a61a2d7da87cf0c8a4b6ae2310a7c4af78964dae06ace0dacfb
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-rtt-sample

最终范围 0/4；方面 0/3。缺方面：`['cap', 'minimum', 'sample']`。
- RRF_TRUNCATION: 35ffb6f08d76d8e2ac33eed2b9d21cea5b55808091988ea8f0dd0c438bc727d1, c871465fdd3e9f8f4a6c162691db896b861899965e6a25f381c25674e5ef6a63, d16280fa9312c69ad8b7e8305564592b97bed47ffcc7f28b9759e2be5c506581
- DENSE_MISS: 35ffb6f08d76d8e2ac33eed2b9d21cea5b55808091988ea8f0dd0c438bc727d1, c871465fdd3e9f8f4a6c162691db896b861899965e6a25f381c25674e5ef6a63, d16280fa9312c69ad8b7e8305564592b97bed47ffcc7f28b9759e2be5c506581, ddab5706d65b5f4c7c8625f4641ce3a518a1058ab6d52c10e6272a06e8e70e25
- BM25_MISS: ddab5706d65b5f4c7c8625f4641ce3a518a1058ab6d52c10e6272a06e8e70e25
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-pto-calculation

最终范围 1/6；方面 0/3。缺方面：`['calculation', 'live-spaces', 'loss']`。
- RRF_TRUNCATION: 8c2d6edb2110ccd5d87a8460ce7593638ca77d567f977ddf78e45c93bea3142f
- DENSE_MISS: 6cd74c0ca3be6e82f02c45f0dbc9bbaa1997412b342c025810883cc81f38614b, 7ea91237b406c9de0a274288a12cf5cd0fe12d9bcfd6b5f13de7c7c08d8f31cf, 8c2d6edb2110ccd5d87a8460ce7593638ca77d567f977ddf78e45c93bea3142f, ad1b7356cd6d2eb7a18c2b19dc1f235988f413296480770ba107f2d37687b97e, f37deaa8048fe39bca1d9af177baececfebbfcaeab064b133242f5b5e0349e49
- BM25_MISS: 6cd74c0ca3be6e82f02c45f0dbc9bbaa1997412b342c025810883cc81f38614b, 7ea91237b406c9de0a274288a12cf5cd0fe12d9bcfd6b5f13de7c7c08d8f31cf, ad1b7356cd6d2eb7a18c2b19dc1f235988f413296480770ba107f2d37687b97e, f37deaa8048fe39bca1d9af177baececfebbfcaeab064b133242f5b5e0349e49
- 实际候选选择原因（全部候选，不仅Gold）：`{'rank_order': 4, 'seed_count_limit': 16}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-probe-window

最终范围 0/2；方面 0/3。缺方面：`['amplification', 'bytes', 'cwnd']`。
- RRF_TRUNCATION: fee9854c11d3b2a1f88fb9c4f5112e570670dd6da7c8e2f58377b1c141567b2b
- DENSE_MISS: 195c89b127290bce5f42b00ca8519eba4cdf26ffd1d35a2f789bafba00663c3d, fee9854c11d3b2a1f88fb9c4f5112e570670dd6da7c8e2f58377b1c141567b2b
- BM25_MISS: 195c89b127290bce5f42b00ca8519eba4cdf26ffd1d35a2f789bafba00663c3d
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-0rtt-replay-business

最终范围 0/4；方面 0/3。缺方面：`['post', 'profile', 'replay']`。
- RRF_TRUNCATION: a66bc73217ee3cffed240d9a22f5b13dfe060710194adac976ac96d1d0c39d49
- DENSE_MISS: 01b01f9ddda6eb46b63321f8c99d88b1d2ec194a236047ea5a25aeab4702e249, 681327cec0238603ee7a035211fc8213f5aeca2b485638e78c0dc9b6a47c3026, a66bc73217ee3cffed240d9a22f5b13dfe060710194adac976ac96d1d0c39d49, eab0a88a3eb2917f5b6bb7e75a67a5a38a5feec8932ca75c1e306229a9831296
- BM25_MISS: 01b01f9ddda6eb46b63321f8c99d88b1d2ec194a236047ea5a25aeab4702e249, 681327cec0238603ee7a035211fc8213f5aeca2b485638e78c0dc9b6a47c3026, eab0a88a3eb2917f5b6bb7e75a67a5a38a5feec8932ca75c1e306229a9831296
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-key-discard-recovery

最终范围 1/2；方面 1/2。缺方面：`['timing']`。
- RRF_TRUNCATION: ad1b7356cd6d2eb7a18c2b19dc1f235988f413296480770ba107f2d37687b97e
- DENSE_MISS: ad1b7356cd6d2eb7a18c2b19dc1f235988f413296480770ba107f2d37687b97e
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-quic-post-handshake-auth

最终范围 2/2；方面 3/3。缺方面：`[]`。
- RRF_TRUNCATION: 578343826375456c066e80f35a4e3232e1112c7188b77b9c429b4c14d0abcb6c, c13cbb43b2cfac351e9b87e6fc450ebf7c1e93f666433eacb7811f146e3d929b
- DENSE_MISS: 578343826375456c066e80f35a4e3232e1112c7188b77b9c429b4c14d0abcb6c, c13cbb43b2cfac351e9b87e6fc450ebf7c1e93f666433eacb7811f146e3d929b
- 实际候选选择原因（全部候选，不仅Gold）：`{'rank_order': 4, 'seed_count_limit': 16}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-tcp-simultaneous-open

最终范围 0/3；方面 0/3。缺方面：`['data', 'states', 'support']`。
- RRF_TRUNCATION: 3b83e302eb39933660504f6b199d1e1b1820f94497aee7d88b19ee6ff1a56058, 8bec079ae8f4e448b579a990cf07a9c697d5e9a2a3d9dcdbeaf2aa668d85f938
- DENSE_MISS: 3b83e302eb39933660504f6b199d1e1b1820f94497aee7d88b19ee6ff1a56058, 8bec079ae8f4e448b579a990cf07a9c697d5e9a2a3d9dcdbeaf2aa668d85f938, 96b94dc2ac28a4fa09ce9ea3afa33b75737299057975400806c5bda3f85321db
- BM25_MISS: 96b94dc2ac28a4fa09ce9ea3afa33b75737299057975400806c5bda3f85321db
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 16, 'rank_order': 4}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-tcp-effective-mss

最终范围 3/5；方面 2/3。缺方面：`['headers']`。
- DENSE_MISS: 1388159cfbf3a01c1f0e9f915ad3e40171de1756b239fde2a4935fabbb480e70, 7d4567d42a89e521267c3706f05c307a33dd44984944158dc5a5191365cb33a2, a305a3545e4f0c4b6764c560422918d8b2e8fe63eca79c1029d275ef3a4cc29b
- BM25_MISS: 7d4567d42a89e521267c3706f05c307a33dd44984944158dc5a5191365cb33a2, a305a3545e4f0c4b6764c560422918d8b2e8fe63eca79c1029d275ef3a4cc29b
- 实际候选选择原因（全部候选，不仅Gold）：`{'rank_order': 5, 'source_quota_top12': 1, 'seed_count_limit': 14}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-cache-auth-stale

最终范围 3/4；方面 2/3。缺方面：`['public']`。
- DENSE_MISS: 552ac4c19b2cb10603668a26bbe80b2c6ed68b6c0c448102f7b862bb8db751ad
- BM25_MISS: 552ac4c19b2cb10603668a26bbe80b2c6ed68b6c0c448102f7b862bb8db751ad
- 实际候选选择原因（全部候选，不仅Gold）：`{'source_quota_top12': 1, 'seed_count_limit': 14, 'rank_order': 5}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-cache-qualified-no-cache

最终范围 1/3；方面 1/3。缺方面：`['implementation', 'qualified']`。
- PACK_DROP: 318e820ff34b0676f672d71ba2437d59636ff3adda8a890e61135e67eaf29452
- DENSE_MISS: 318e820ff34b0676f672d71ba2437d59636ff3adda8a890e61135e67eaf29452, 956a7b70cc0f4831c09d19b65a66636e42e9220b820550fc9fb5200f77cbb2e6
- BM25_MISS: 956a7b70cc0f4831c09d19b65a66636e42e9220b820550fc9fb5200f77cbb2e6
- 实际候选选择原因（全部候选，不仅Gold）：`{'seed_count_limit': 14, 'source_quota_top12': 1, 'rank_order': 5}`。原始Pack decisions保存每个扩展/预算决定。

### cw-primary-mqtt-receive-quota

实际检索COMPLETED，评分NOT_SCORED；严格映射阻断范围：`['1219f951b1250ed5b8b86a223c7849766fad6617e720877136fc61944eb5297b', '35f48c296f43f86cb6340abfe16f5155b8f7deb177eb343ed79a09ecf4579aee', 'f3feab19daa1f72859aa2d05e57155c478cc92b28e48a27a7d31cd2760d12b8e']`。

### cw-primary-mqtt-expiry-separation

实际检索COMPLETED，评分NOT_SCORED；严格映射阻断范围：`['18e52023bb79de35d299feb8451d745e74298bc48d0e3fc9ae5d6acf2f0ec9a8', '54720f8fdf30f49b878d27a007489f2693d374183923e2ed5b32371d234dc291', 'd321e85665f52dab768c724c1b48ef90c060d04f74b1e404f2c6edde32647a8f', 'fd720f9ec289b46f3e66a8146fa5371b6eee34d61cee01a473580ca376771ce0']`。
