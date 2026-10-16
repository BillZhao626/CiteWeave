# Real Corpus & Index Manifest — 2026-10-16

**PROVISIONAL / EXPOSED_DEVELOPMENT / NOT_HUMAN_CERTIFIED；Human Gold 0，Provider/Judge 0。**

本轮原始收据：`.runtime/evaluation/retrieval-20261016/run-01/`；同回执五格式审核包：`../.runtime/evaluation/retrieval-20261016/review-03/review.html`。原始材料和全文回执保持 Git-ignored。

实际产品 catalog.upload → run_ingestion → PostgreSQL READY → 已发布结构化产物 → Qdrant count/payload 完整读回。Worker body 在隔离进程内实际执行，未另启 Celery/Redis；不是离线虚拟绑定。

每份源文件建立新的逻辑 Document 和不可变 DocumentVersion。以下是本轮曾真实在线的身份；清理后不得当作当前在线索引。持久行备份见 database.pgdump，完整 Canonical/Block/Span/Artifact/Qdrant 配置见 ingestion/*.json。

| 来源 | 状态 | Child / Qdrant | Parent / Span | 摄取秒 |
| --- | --- | --- | --- | --- |
| primary-mqtt5 | READY | 2166/2166 | 341/9076 | 905.06 |
| primary-rfc9000 | READY | 1197/1197 | 227/5545 | 523.96 |
| primary-rfc9001 | READY | 544/544 | 87/1872 | 228.48 |
| primary-rfc9002 | READY | 516/516 | 85/1435 | 215.30 |
| primary-rfc9110 | READY | 1657/1657 | 342/7125 | 711.72 |
| primary-rfc9111 | READY | 206/206 | 70/1230 | 99.77 |
| primary-rfc9114 | READY | 385/385 | 94/2081 | 125.75 |
| primary-rfc9293 | READY | 875/875 | 106/3469 | 344.20 |

## primary-mqtt5

- source_sha: `e8f8e9d2467618d5c5a6398bdf971cb90cdbe2c8e33242e028f442bee8e5de20`
- document: `e32fb4d3-4ef1-4478-ba81-746fa82302b4`
- version: `b01b224d-5d2b-4fff-a03e-7c34aa597843`
- canonical: `53c5f3c6f5b45d9e41b2edd352d45db7ad5cfe2a2403ab808ffc74d751207849`
- index: `cw3_vb01b224d5d2b4fffa03e7c34aa597843_j89d42dfcd74d44799af72ed5adaab7f7_f1`
- receipt_sha256: `2af020e41f2bac4f7605f948d24b23c98acb3d9dfafb8098f3cbe1d9db2b0d5b`

## primary-rfc9000

- source_sha: `24f411581702fea968f554264a629a80aa5a03a2a959733063391575256edcc7`
- document: `c7fefecd-8892-4714-8cde-103ebd16b271`
- version: `b73e3423-9f26-4f1a-bcc1-b0fa68c52e09`
- canonical: `61fa71795da0489ab0cfe9fee3267c051f7c8719dc16c9bd2bb8a40489f4ea37`
- index: `cw3_vb73e34239f264f1abcc1b0fa68c52e09_j365ea6c79bf44ec6ba0713f4eb0f8322_f1`
- receipt_sha256: `5ee117cee0464aeb0111a9ce125529d28acb78ac1a069ef4a31618306d8083bc`

## primary-rfc9001

- source_sha: `1cbf86bfbde67ed62f841af84edc8009a0bf9b7e5571babeee0b83d1a1211a15`
- document: `767aed2a-6087-4724-9cd6-8daabaa68bfa`
- version: `27c6a308-85be-4ea5-8e4b-075615439ae7`
- canonical: `949621edda5d483ece5375bae55fd7f1f245870af325f70710d536ae63e28b7d`
- index: `cw3_v27c6a30885be4ea58e4b075615439ae7_j296c28ed56804afeb951ff1835ff2fdb_f1`
- receipt_sha256: `0893c82a009d40f46d3111b08b26d8d668ee66795688dd76647dc80bf6ffce36`

## primary-rfc9002

- source_sha: `d01a2adb6a0221ac152d96e2bfe65dc817ef0ee7d2a50c62861414caa3bf8260`
- document: `38581803-0951-4bb9-af97-2d8f883b0f72`
- version: `24272d7a-4c07-4d7d-960a-16e795625908`
- canonical: `c2eaa3cf56b0bb18a0eef5edafd07b6c9688c0b4ee4bba35aae3487071dd8891`
- index: `cw3_v24272d7a4c074d7d960a16e795625908_j87a4cf5ae8b04c748b4660e890460a3a_f1`
- receipt_sha256: `f4326a1f3f34031c8e9a252a49dae85d0b052b40559cb15e2093f7ca2d711065`

## primary-rfc9110

- source_sha: `60b30efa1048900833d1758440247fe8ac85a3134f2327388dcb24e07d814c89`
- document: `0c76d8ee-2910-4e39-a149-e242399a11d3`
- version: `14e7edb4-dfae-4653-8f1f-2a936e56a859`
- canonical: `eb92acfdbed16d75b0d30c3a5c3218d1c2186e2246b56efd806bb3b4f8ca91a6`
- index: `cw3_v14e7edb4dfae46538f1f2a936e56a859_jada863180e88458fa4d7d23c11369094_f1`
- receipt_sha256: `4fa18b5f53d70d73a79544c37b82429c2e7fe5904c55c6318a31c21b91996fb5`

## primary-rfc9111

- source_sha: `2663227a94ec8a81892a02f5697fc15c578571cdee96407adb5c60a60236c76f`
- document: `db7b814b-5db9-484c-88c9-8f3fc2818aaa`
- version: `a7bc734a-abd7-4c79-8336-2b0dd6ae586a`
- canonical: `2064173195675a4200cf7f6f4fb4adb2db667664bf3bd5ceab61c58b84b66f2a`
- index: `cw3_va7bc734aabd74c7983362b0dd6ae586a_j86f65185c6a849799e782e2c69fb4dab_f1`
- receipt_sha256: `6a51274b37de1afa940a7db33363d7b441982d7f4d861a9fb5b9b30d9e8e926b`

## primary-rfc9114

- source_sha: `ecc538dc3d8e9cb3f8d73c3c10189f91bdc7b81f80c570ce658760e5d6f5db84`
- document: `2d3f231d-b091-4c73-83bc-275391346743`
- version: `b297aaf1-db50-43eb-8786-3e174077f2c3`
- canonical: `996688ccb5825b5b99d2eefd29cc198fc04d2f15fc60cdb70c38a920ae9fc6f7`
- index: `cw3_vb297aaf1db5043eb87863e174077f2c3_jf7de0c0e905c40cc858d20343422121d_f1`
- receipt_sha256: `6e3c04205078176f13e0d90e4fe15487a6bf42c9edf05aded3140b44faddda35`

## primary-rfc9293

- source_sha: `8a941db70b484c13f684c0814292a844305fb8355ac54538d397dbf0db0c7ffa`
- document: `43777746-b85d-49cb-a159-1278602f5e6d`
- version: `2d3d0a74-1ec2-40b3-8720-465c8198f1b3`
- canonical: `19a1851a84b92ac841ae8163ccb7138206302eb406ee004a7dd6ce0684b0d06a`
- index: `cw3_v2d3d0a741ec240b38720465c8198f1b3_ja81a5ba5e1e54f5c83c22e6424f9241c_f1`
- receipt_sha256: `2f99c4b8ef285e17b0566b424a5f9763146265cccb624ed50ec547351a348b2f`

## 固定配置

```json
{
  "profile": {
    "bm25_scope": "index_build",
    "branch_limit": 40,
    "child_policy": "structural-child-v1",
    "chunk_chars": 160,
    "dimension": 384,
    "document_profile": "telecom-protocol-pdf-v2",
    "embedding": "intfloat/multilingual-e5-small",
    "embedding_revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "evidence_limit": 6,
    "limits": {
      "atoms": 100000,
      "bge_body": 320,
      "bge_pair": 512,
      "bge_query": 128,
      "bytes": 33554432,
      "child_atoms": 24,
      "child_chars": 960,
      "children": 20000,
      "deadline_seconds": 7200,
      "e5_body": 192,
      "e5_heading": 32,
      "e5_input": 256,
      "pages": 600,
      "parent_children": 24,
      "parent_tokens": 4096
    },
    "parser_revision": "glyph-structure-v3-rfc-editor-map-v1",
    "pipeline": "pdf-structure-e5-child-v1",
    "rerank_limit": 20,
    "reranker": "BAAI/bge-reranker-v2-m3",
    "reranker_max_tokens": 512,
    "reranker_revision": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
    "rrf_k": 60,
    "unit_kind": "structural_child"
  },
  "runtime": {
    "bm25_analyzer": "jieba-0.42.1-precise-hmm-off+identifier-v1",
    "bm25_b": 0.75,
    "bm25_k1": 1.5,
    "bm25_scope": "index_build",
    "branch_limit": 40,
    "breaker_cooldown_seconds": 20,
    "breaker_threshold": 3,
    "chunk_chars": 960,
    "chunk_overlap": 0,
    "dimension": 384,
    "embedding": "intfloat/multilingual-e5-small",
    "embedding_revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "evidence_limit": 96,
    "max_active_queries": 1,
    "model": "deepseek-flash",
    "model_attempts": 2,
    "pipeline": "pdf-structure-e5-child-v1",
    "prompt_identity": "answer-telecom-v1",
    "prompt_sha256": "4229c840f98099dc4d084a5898f51f45846c644866c787e030925997ddf6a14d",
    "provider": "deepseek",
    "provider_attempts": 1,
    "query_deadline_seconds": 60,
    "query_profile": "telecom-structural-v1",
    "query_revision": {
      "answer_prompt": "answer-telecom-v1",
      "branch_limit": 40,
      "candidate_dedup": "evidence-range-v1",
      "context_token_proxy": "context-bge-token-proxy-v1",
      "pack_limits": {
        "chars": 6400,
        "spans": 96,
        "tokens": 2048
      },
      "rerank_limit": 20,
      "rrf_k": 60,
      "seed_limits": {
        "chars": 3200,
        "compare": 6,
        "single": 4,
        "spans": 64,
        "tokens": 1024
      },
      "unit_kind": "structural_child"
    },
    "rerank_limit": 20,
    "reranker": "BAAI/bge-reranker-v2-m3",
    "reranker_max_tokens": 512,
    "reranker_revision": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
    "retry_backoff_seconds": 0.5,
    "rrf_k": 60,
    "runtime_policy": "provider-phases-v1",
    "unit_kind": "structural_child"
  },
  "models": {
    "BAAI/bge-reranker-v2-m3": {
      "files": {
        "config.json": "13dcd6c31d9fec9d1d8e158702072f62d7fa7d312a64b9fe057bec9a08cfe41a",
        "model.safetensors": "d9e3e081faff1eefb84019509b2f5558fd74c1a05a2c7db22f74174fcedb5286",
        "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
        "special_tokens_map.json": "8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835",
        "tokenizer.json": "69564b696052886ed0ac63fa393e928384e0f8caada38c1f4864a9bfbf379c15",
        "tokenizer_config.json": "7e4c1cc848840aeccdd763458c18dd525eb0f795c992e00ebe9c28554e7db2d4"
      },
      "license": "apache-2.0",
      "revision": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
    },
    "intfloat/multilingual-e5-small": {
      "files": {
        "1_Pooling/config.json": "987f7a67a38fa564c849bb5d277c52ab9088a84368fc0be31a354125aebb12a0",
        "config.json": "69137736cab8b8903a07fe8afaafdda25aac55415a12a55d1bffa9f581abf959",
        "model.safetensors": "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477",
        "modules.json": "c6e29747481e8b5dd2b58401966aeac910de39092f90cda9a704b1545f902b04",
        "sentence_bert_config.json": "948201d8329907aae938fa62f9ceeed53f5694dacc2b87b9f3b78b37ee986529",
        "sentencepiece.bpe.model": "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865",
        "special_tokens_map.json": "d05497f1da52c5e09554c0cd874037a083e1dc1b9cfd48034d1c717f1afc07a7",
        "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        "tokenizer_config.json": "a1d6bc8734a6f635dc158508bef000f8e2e5a759c7d92f984b2c86e5ff53425b"
      },
      "license": "mit",
      "revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    }
  }
}
```

所有8份源 PDF 字节来自本项目已固定的公开来源，未摄取 Gold、审核包或参考答案。API 默认 profile、检索预算与生产行为未切换。原始取证记录包含 pdfminer 警告和心跳告警，不把最终 READY 解释为全程无异常。
