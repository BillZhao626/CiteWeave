# Retrieval research that changed this batch

Read on 2026-12-11 (Asia/Shanghai). These sources inform design and evaluation;
their benchmark gains are not CiteWeave measurements. No new external service,
index enrichment pipeline or model training was introduced merely to match a paper.

| Source actually consulted | Consequence for CiteWeave | Boundary |
| --- | --- | --- |
| [OpenAI: Optimizing LLM Accuracy](https://developers.openai.com/api/docs/guides/optimizing-llm-accuracy), RAG evaluation section | Separate wrong/missing context from failure to use correct context. Follow I02 from intent to current source, ranked candidates, actual Pack, Writer and Acceptance. | A provider guide is a diagnostic model, not evidence of this product's quality. |
| [OpenAI Retrieval](https://developers.openai.com/api/docs/guides/retrieval), ranking/hybrid search | Compare lexical and semantic branches before changing fusion weights. Preserve scope and current immutable source versions. | The existing local PG/Qdrant implementation was retained; no cloud vector store migration. |
| [OpenAI RAG evaluation recipe](https://developers.openai.com/cookbook/examples/evaluation/evaluate_rag_with_llamaindex), retrieval and response evaluation | Report retrieval rank metrics separately from answer and citation quality. | The page explicitly marks this recipe archived. Its old APIs/models are not implementation recommendations. |
| [Anthropic Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval), context loss, BM25 and reranking | Contextual indexing is a plausible competitor for missing document identity; do not reindex when the necessary clause is already in the full ranked pool. | No transfer of Anthropic's published percentages. Generated indexing context would remain separate from exact source quotes. |
| [Anthropic Effective Context Engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents), context budget and curation | Treat seed admission and expansion as a finite allocation problem. Keep actual wire bytes and input/output usage distinct. | More context is not assumed to improve a real answer. |
| [Robertson and Zaragoza, BM25 and Beyond](https://doi.org/10.1561/1500000019); [Elastic authoritative BM25 settings](https://www.elastic.co/docs/reference/elasticsearch/index-settings/similarity) | Inspect saturation, length normalization and tokenization in the actual implementation. CiteWeave uses k1=1.5, b=.75, identifier-aware English tokenization and jieba; Elastic's documented k1 default is 1.2. | The BM25 bibliographic record and authoritative implementation documentation were read; this batch does not claim a full rereading of the 57-page monograph. |
| [Cormack et al., RRF, SIGIR 2009](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf), formula and validation discussion | Reuse rank fusion with k=60; raw BM25 and dense scores are not directly comparable. | No claim that the paper establishes an optimal k for these manuals. |
| [Karpukhin et al., DPR](https://arxiv.org/pdf/2004.04906), sections 2–3 | Understand dual-encoder candidate retrieval and why passage retrieval is an intermediate outcome. | The running encoder is multilingual E5-small, not a newly trained DPR model. |
| [Sentence Transformers: Retrieve & Re-Rank](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) | A Cross-Encoder can reorder only offered candidates. Keep BGE input/output and actual pair-token limits visible. | A good BGE rank does not imply admission to the Writer. |
| [ALCE](https://arxiv.org/pdf/2305.14627), section 3.3 and retrieval analysis | Distinguish correctness, citation coverage and irrelevant citations. Inspect whether cited text entails the claim including exceptions. | No uncalibrated automatic NLI/Judge score is presented as human semantic support. |
| [HiChunk, ACL 2026](https://aclanthology.org/2026.acl-long.1372.pdf), evidence-dense benchmark and Auto-Merge ablations | Include multiple necessary evidence groups and measure full answer outcomes. A merge heuristic must be separated from hierarchical structure quality. | No new LLM parsing/fine-tuning stack; no wholesale chunk rebuild. |
| [TechDocRAG, 2026](https://www.mdpi.com/2673-2688/7/5/161), relations, raw evidence, limitations | Preserve identifiers, raw passages and physical relationships; source relations may matter more than retrieving extra text. | Parsing and cross-version limitations remain. Its reported scores are not reproduced here. |
| [Systematic chunking investigation, 2026](https://arxiv.org/abs/2603.06976), abstract/method summary | Keep domain and embedding-model dependence explicit; do not extrapolate three short manuals to all technical PDFs. | Only the available abstract/method summary was consulted, not an independent replication. |

The first implementation reused the existing five-seed option under the old
budget. Actual I02 then showed that Interpreter selection could move the same
qualifier to BGE32. The final bounded iteration reused immutable source
membership and geometry to prioritize the indexed continuation of a top-ranked
passage ending mid-sentence. The code, real outputs and adoption limitations
are in [the system report](SYSTEM_QUALITY_REPORT.md) and [ADR 0144](adr/0144-system-quality-lifecycle-and-seed-budget.md).

## Job and interview sample ledger

This is a selected, deduplicated sample, not a frequency survey. Counts are
**five JD entities, three attributed first-person reports, one secondary
roundup and one practice list**. Three JD entities use original employer text
(one employer leaflet hosted by a university, two indexed original-site
excerpts); two are third-party job transcriptions. Dynamic-page access limits
are explicit. A public post's interview attribution is not independently
verified employment or company interview policy.

| ID / category | Actual source / scope | Used for interview preparation |
| --- | --- | --- |
| J1 · employer leaflet, university hosted, full PDF read | [熵基律动 2026 校园招聘, p4/p6](https://career.cuhk.edu.cn/attachment/careercuhk/ueditor/file/20260515/2071_%E7%86%B5%E5%9F%BA%E5%BE%8B%E5%8A%A8%20-%202026%E6%A0%A1%E5%9B%AD%E6%8B%9B%E8%81%98.pdf), Position01, students/new graduates | Explain the whole embedding/retrieval/rerank route, context budgets, async service boundaries, FastAPI/Pydantic and PG/Redis with working code. One position counted, not every page or skill. |
| J2 · original employer-site indexed excerpt | [浩鲸科技 J18264, 2027 campus](https://iwhalecloud1.zhiye.com/campus/jobs?LocId=%5B%7B%22id%22%3A%223201%22%2C%22label%22%3A%22%E5%8D%97%E4%BA%AC%E5%B8%82%22%7D%5D) | Lifecycle storage/retrieval/update, scoped state and debugging. The dynamic body returned no readable lines; the search-index excerpt was available. Do not claim a complete live JD verification. |
| J3 · original employer-site indexed excerpt | [零一万物, AI 应用与平台研发校招](https://01ai.jobs.feishu.cn/index/position/list?current=1&limit=10&location=CT_11) | Hybrid retrieval, rerank, citations, evaluation and backend/workflow reliability. Dynamic body unavailable; indexed employer excerpt only. |
| J4 · secondary JD transcription | [阿里巴巴 多模态检索/RAG 校招](https://jobs.ultraai.site/jobs/alibaba_campus/campus%3A199907820052) | Distinguish recall/ranking practice from multimodal training requirements. This is an algorithm role and is not treated as a generic undergraduate application-engineer bar. |
| J5 · secondary JD transcription | [蚂蚁 搜索推荐广告校招](https://jobs.ultraai.site/jobs/ant_campus/260721011004510) | Experimental design, recall/coarse/fine/rerank and effect attribution. Not an original employer-page verification. |
| E1 · attributed first-person report | [N0va: 字节大模型应用开发二面/日常实习](https://www.nowcoder.com/feed/main/detail/30b6f37830414df5a32d851f2004df7a) | Chunk boundaries, overlap, dense/sparse, too-large K, rerank, incremental indexing and conflicting manuals. Page gives month/day; year not independently established. |
| E2 · attributed first-person report | [Zxsoul: 浪潮智能体开发](https://www.nowcoder.com/feed/main/detail/a8854ce3fa4b45cb8d73ec92c798a63b) | Describe actual PDF handling, parent/child splitting, deployment maturity and rerank degradation, rather than naming frameworks. |
| E3 · attributed first-person report | [Robin橘: 腾讯 AI 全栈一面](https://www.nowcoder.com/feed/main/detail/5f08a2b54559471aac95ea8009d38403) | Explain the baseline behind claimed gains, model-selection alternatives, a concrete evaluation example and Memory costs. These questions reinforce honest measurement; they are not evidence of company-wide frequency. |
| S1 · secondary compilation | [腾讯面经整理](https://www.nowcoder.com/discuss/878945851924627456) | Use its original-post links as leads. Do not count its many entries as independently read interviews or double-count E1–E3. |
| P1 · practice/unspecified compilation | [AI 应用开发问题汇总](https://api-cdn.nowcoder.com/feed/main/detail/ceab06839f214947aef734be9087b9c8?sourceSSR=users) | Self-testing only; no verified employer/date/event attribution. Not counted as a real first-person interview. |

Other search hits were excluded when they were senior roles, mere questions
about interviewing, inaccessible bodies without useful provenance, or duplicate
transcriptions. No application, contact or message was sent to anyone.

## 2026-12-13 R1: sources that changed the bounded decision

The following primary material was checked in this round. It informed the
implementation and stopping decision, rather than a separate literature survey.

| Source | Applied decision | Limit retained |
|---|---|---|
| [OpenAI Optimizing LLM Accuracy](https://developers.openai.com/api/docs/guides/optimizing-llm-accuracy) | Separate unavailable context from wrong use of available context. Trace actual input before changing a model or prompt. | Additional context can add noise; no provider comparison or Writer rewrite. |
| [OpenAI Evaluation Best Practices](https://developers.openai.com/api/docs/guides/evaluation-best-practices) | Freeze task-specific criteria, compare real complete responses, retain publication failures and model variability. | The implementation assistant is not an independent human evaluator. |
| [Cormack et al. RRF](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf) | Keep rank fusion unchanged when the needed clause is already in full ranks. | No claim that k=60 is optimal here, or that rank success proves answer success. |
| [LlamaIndex sentence-window example](https://developers.llamaindex.ai/python/examples/node_postprocessor/metadatareplacementdemo/) | Retrieve small units and assemble original surrounding prose for generation; retain separate immutable source identities. | Independently implemented using existing CiteWeave atoms; no framework installation, source rewriting or transfer of the example's scores. |
| [FlagEmbedding reranker implementation guide](https://github.com/FlagOpen/FlagEmbedding/blob/master/examples/inference/reranker/README.md) | Check actual joint query/passage scoring and token bounds before blaming the embedding. | Reused the pinned existing BGE; no new weights, tuning or performance claim. |
| [Lost in the Middle](https://aclanthology.org/2024.tacl-1.9/) | Treat context budget and relevance as allocation questions; measure the resulting answer and stop when gains plateau. | Its model/benchmark results are not measurements of DeepSeek Flash or CiteWeave. |

Actual implementation and alternatives: [ADR0164](adr/0164-bounded-ranked-closed-paragraph-context.md),
[ADR0165](adr/0165-spare-capacity-ranked-context-refinement.md). The first eight
frozen parents and separate three-parent reserve produced zero net Strict gain;
this evidence supports HOLD, despite a real sentence-completion development win.
