# E4-A — Gold candidate quality report

2026-10-10. **9 SOURCE_CHECKED_AI_CANDIDATE / 3 REVISED_PROPOSAL /
9 AWAITING_HUMAN_REVIEW**. Human Gold=0, actual Human answer assessments=0,
Judge calls=0. No candidate is HUMAN_APPROVED. E3 was separately closed by the
[Owner restricted freeze decision](EVALUATION_CORE_V1_OWNER_FREEZE_DECISION.md).

Batch: `.runtime/evaluation/e3/e4a-20261010/review-03/owner-review.html`.
The batch contains nine exact Task/Source/Gold/Rubric identities, original and current
Gold references, local full scoped text, precise excerpts, physical pages and offsets,
blind/source-first notes, proposal views, decision forms, schemas and CLI instructions.
[Review operations](EVALUATION_E4A_REVIEW_OPERATIONS.md) explains actual import and
exposure requirements. [Machine-readable semantic findings](EVALUATION_E4A_CANDIDATE_CHECKS.json)
contains per-case intent, fact conditions, partial/refusal rules, counterexamples and
genuine Human ambiguities, without redistributing the raw corpus.

Quality standard: exact question intent and source scope; source-limited answerability;
atomic necessary aspects with complete conditions; resolvable immutable evidence;
AND jointly required ranges and OR genuine alternatives; entity/version/time identity;
partial-answer and refusal boundaries; adversarial counterexamples; applicability and
uncertainty; immutable old/new identity. Topic relevance and valid offsets are not
semantic support. No model common knowledge was added as evidence.

| Exact Task ID | Physical evidence / necessary aspects | AI check and candidate disposition |
| --- | --- | --- |
| `e2-normative-must` | RFC2119 p1, definition lines21–22; 1 aspect | Both lines are AND. First line lacks the predicate. Keep Gold v1; no revision to favor the one observed answer |
| `e2-normative-must-followup` | RFC2119 p1, SHOULD lines25–28; 2 aspects | Require **valid reasons** in particular circumstances, full implications understood **and carefully weighed before** choosing another course. New `2-e4a-proposal`; old ranges retained |
| `e2-combine-partials` | RFC9111 p9, section3.4 prose lines26–31; 3 aspects | Add same-representation/conditional MAY boundary; retain strong-validator AND client-compliance conditions. Remove heading from required range group. New `2-e4a-proposal` |
| `e2-cloud-gpu-absence` | Entire seven-page NIST scope; 0 positive aspects | Definition/taxonomy does not supply vendor/LLM instance-size advice. Keep unanswerable Gold v1; scoped absence needs full-source review, not keyword-only proof |
| `e2-future-leap-absence` | Entire 17-physical-page RFC3339 scope; 0 positive aspects | General announcement guidance and historical table do not supply an exact post-2026 event/date-specific deadline. Keep Gold v1 |
| `e2-version-invalidation-boundary` | RFC2616 p98 + RFC9111 p19; 3 aspects | Distinguish host matching from origin matching; denial-of-service rationale requires both edition groups. Same origin permits, does not compel, other-URI invalidation. Keep Gold v1 |
| `e2-source-ownership` | RFC2119 p1 + NIST title/organization p1; 2 positive aspects plus mandatory task-level partial refusal | Replace irrelevant counts dependency with exact title/organization support. Explicitly answer the absent GPU subrequest. Preserve PARTIAL/null `answerable`; new `2-e4a-proposal` |
| `e2-cloud-counts` | NIST p6, lines4–5; 3 aspects | Keep category/count mapping and two-line AND support; an omitted or swapped category cannot count complete. Keep Gold v1 |
| `e2-usgs-provenance` | Circular1301 p3 title/byline OR p7 title/byline; 5 aspects | Each complete occurrence independently supports the same facts; title-only/byline-only fails the full group. Two locations are not independent sources. Keep Gold v1 |

All pages above are **physical PDF pages**. Printed page numbers can differ or even
occur twice on one physical RFC3339 page. Ranges retain the exact original block
offsets; no fuzzy offset rewrite. Only the NIST title/organization ranges are newly
authored; all prior candidate ranges remain recoverable. The 64 verified unique ranges
include old and revised candidates; they are not 64 independent semantic cases.

Source identity and rights were rechecked against the frozen E2 source manifest:

| Source/version | Original PDF SHA256 | Candidate usage |
| --- | --- | ---: |
| RFC2119, March1997 | `375f9ece2d3df5cf0d6c730cb41af57368b5d0c6739dd0888499477b3b8f2e77` | 3 tasks |
| RFC3339, July2002 | `89d2542be9677124de381e083452aa407343cb0d781a0e963cb4543eb0c4d88e` | 1 |
| NIST SP800-145, September2011 | `7b0c1a9fdfc67218b8ba2098f448c100c27070db91736b3c87fed63bfa21d418` | 3 |
| RFC2616, June1999 | `cc3c00b9605ff8603ab71aab5e985b956970af7d2d8b9c3e33f54d7bb1e75f05` | 1 |
| RFC9111, June2022 | `2663227a94ec8a81892a02f5697fc15c578571cdee96407adb5c60a60236c76f` | 2 |
| USGS Circular1301,2006 | `242b797eea8769dec90308815d454133f038d6de84119ec81fcd40c766572bd1` | 1 |

NIST's frozen representation contains an April2012 editorial page-number erratum;
the original publication label alone is therefore insufficient identity. The exact
PDF SHA remains authoritative. Source checks verify original PDF bytes, canonical
blob bytes/hash against archived blocks, parser version, scoped DV/index/Span binding,
literal quote SHA and declared physical page. Existing `EvidenceResolver` replays
historical PostgreSQL READY readbacks; this is not a fresh live DB/index check.
Independent PDF extraction confirms all64 ranges on their stated physical pages.
NFKC/whitespace normalization is used only for the auxiliary PDF-text occurrence
comparison, never to alter canonical strings, offsets or quote hashes.

Eleven focused PDF page renders and full-scope NIST/RFC3339 contact sheets were
visually inspected. Absence review also uses complete scoped parsed text, purpose,
definitions, footnotes, historical table and announcement discussion; keyword absence
alone is insufficient. The two absent-evidence proposals remain explicitly subject
to Human review. IETF notices, NIST attribution and USGS attribution/third-party
exceptions are retained. Photographs/maps and adjacent scientific columns do not
become support. Full corpus and page images remain ignored/local-only.

Human ambiguities needing actual decisions: exception-aspect granularity in SHOULD;
whether section3.4's external HTTP reference must be elaborated (outside current scope);
organization versus individual author affiliation; and whether the USGS question's
“measured properties” requires more than naming title subjects. If Human interpretation
changes the task, use a distinct Task/Dataset identity; do not alter historical E2.

The existing positive Aspect contract requires support groups. The absent GPU
subrequest is therefore an explicit mandatory task-level refusal requirement, checked
through `scope_answerability` in Gold approval and `refusal_correctness` in a future
answer plan. It is not represented as a fictitious positive evidence group. The two
positive aspect labels alone cannot establish completeness of this mixed request.
No current answer plan or result exists for this Gold-only case.

Nine original Task bytes/questions/source scopes remain exact E2 identities. Their
`necessary_evidence_count` fields describe original authoring groups (e.g. combine7,
ownership15), while revised candidate groups have6 and13 first-alternative ranges.
These old Task metadata fields are preserved, not used as new active Gold denominators.
Before future execution, freeze a new dataset/task metadata identity if that descriptor
is used; this batch's import/review uses the exact new Gold group/aspect membership.
Task applicability to the unchanged question/scope was checked; no historical Run
or ScoreRevision was changed.

Revisions preserve `previous_gold` and a concrete reason. Six unchanged candidates
retain exactly their Gold hash/version. The current `candidate-workspace.json` displays
the three proposed new Gold refs separately from unchanged historical `score_gold`,
scores and execution states; original `workspace.json` remains available. New Gold
cannot reuse old score semantics or labels. No retrospective improvement is reported.

Provider-free verification: all nine actual packets pass the existing Gold CLI and
Gold-only Workspace refresh with clearly separated synthetic declarations; the
NOT_RUN/UNKNOWN state, output availability, score-Gold and score vectors remain
unchanged. Gold disagreement is rejected until exact third-person adjudication.
Actual Accepted plan binding and new-hash blank-form generation also execute. The
additional material run has22 commands (21 success and1 expected rejection), alongside
14 existing synthetic full-workflow commands. All are engineering controls, actual
Human0/Judge0. Source AND/OR truncation/alternative controls and blind leakage checks
pass. Static Chromium verifies9 rows,35 local links, source-note and decision downloads,
proposal access and target-free answer material; it starts no application/DB and makes
zero external requests.

Failed material runs are retained: `review-01` stopped on nested ArtifactRef JSON
serialization; `review-02` rejected a new quote range using canonical object digest
instead of literal UTF-8 SHA. Fixes are local E4-A tooling; a resolvable literal-quote
regression prevents recurrence. Neither failure touched historical receipts/Core.
`review-03` is the usable final batch. Source checking, synthetic declarations and
browser operation establish readiness to review, not semantic/scientific certification.
