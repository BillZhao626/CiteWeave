# ADR 0149: Exclude an explicitly withdrawn topic from flat-document search

Status is a default-off development candidate.

The saved pytest correction retained the full new question and withdrew the
prior topic explicitly. The immutable source has no offered published outline.
Rebuilding the exact production source tree and BM25 statistics showed that the
withdrawn name was the only lexical match. Dense and the rerank input contained
both registered rule groups. They fell below rerank Top10 and were absent from
the original Pack. Substituting an English retrieval prompt raised those groups
in the ranking, but it still lost them in the Pack and displaced historical
citations for other tasks.

For an independent current question with a completely empty published outline,
the candidate can use a search copy that omits a single explicitly withdrawn
bare topic. The recognized form contains an opening correction and a positive
focus clause, followed by the competing topic at a clause boundary. A repeated
topic elsewhere in the question or a multiline rewrite keeps the original
query. Ordinary prohibitions, comparisons and published navigation keep their
existing lookup. The full user question is retained in the generation request.
The changed query enters the existing tokenizer, Dense/BM25 retrieval, fusion,
reranking and Pack path, with the same scope, caps and evidence identities.

The Pack records the original and projected strings and exact removed
code-point range. Documentary acceptance recomputes the transformation,
requires an independent decision and the same captured workspace, source
versions and empty outline, and rejects conflicting routing receipts. The
record is search metadata. It does not introduce new intent, a document fact,
semantic support, or a history mutation.

Replacing the query with an open-ended translation was tested and rejected
for this mechanism. A model-selected drop list could cover more phrases, with
additional ambiguity and answer-loss risks. The bounded deterministic form
requires no extra provider phase. The default is unchanged, no migration is
required and accepted historical Packs remain readable.
