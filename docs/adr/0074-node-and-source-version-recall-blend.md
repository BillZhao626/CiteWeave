# ADR 0074 — Opt-in node and same-version recall blend

Status: experimental Development candidate, 2026-10-19. Defaults off. Actual
BGE/Pack controls expose incomplete reliability and quality tradeoffs; NOT_READY
for paid validation. Fresh answer effectiveness remains unverified.

Actual develop12 RTT queryQ2 asks about ACK-delay subtraction after handshake
confirmation but selects section4.6 rather than5.3. A four-question original-text
global fallback diagnostic did not recover complete additional reference ranges.
Do not install that fallback. Preserve its negative results and failed private
UUID exporter attempt.

A subsequent controlled study holds101 actual English queries/vectors and their
source-version/index/scope predicates fixed, varying only the child-ID filter.
All202 arms over36 real navigation turns complete. Across27 scorable historical
targets, raw exact provisional reference ranges rise62/93 to81/93. Pure broader
RRF first20 drops to72/93. A derived node-first rank-interleaved20-child proposal
retains81/93 in aggregate, but loses one old RTT cap range; it is not regression
free or a semantic score. Four recent targets improve13/14 to14/14 in the derived
proposal. All historical node hit sets reproduce;95/101 ordered hit lists match.
The remaining six have reordered hits with identical vectors and sets; the exact
cause is not established. Current paired arms share the exact same vector and
collection. Prefixes and the Owner-confirmed D3 Gold-direction mismatch remain in
actual records and are excluded explicitly from target reference counting.

Add explicit `version_blend` retrieval, requiring the existing unit profile.
Keep node identity validation and its two actual40-hit Dense/BM25 branches. With
the identical query vectors, also query the same immutable source version/index
without the node child-ID filter. All other authorization/build predicates remain
unchanged. Do not search other bindings merely because they are in the snapshot.
Validate every hit against PostgreSQL, including exact source version, artifact,
index payload and membership. Reject duplicate/nonfinite/over40 results before
reranking. No Gold, protocol-specific map or case identifier enters selection.

Fuse each scope's branches independently with existing RRF. Interleave the two
rank orders, node first, remove duplicate child IDs and retain at most20 children
per actual query. Existing physical/conjunct unit derivation still offers at most
20 complete units per query and60 BGE pairs total. Original+focused query BGE,
query-local score orders, six actual anchors, twelve derived-unit limit and all
seed/final byte/atom/token budgets remain unchanged. The existing25-second total,
8-second branch and10-second BGE deadlines remain finite; do not hide failures or
raise them to make the new profile pass.

Actual first BGE/Pack controls exposed two additional issues. Full parent geometry
must be read only for the admitted at-most60 pooled children, not every raw hit;
retain raw candidates separately and preserve the existing2000-atom read guard.
Never select a partial parent to fit that guard. The initial diagnostic observer
also incorrectly received all8 source bindings instead of the precise snapshot;
correct its resolver scope, retain all failed attempts and persist raw retrieval
before observation. This observer setup error is separate from product retrieval.

The next control found18 strict unit-identity observation failures: an immutable
parent/span unit was found through different real children on separate routes,
but the old global unit dictionary silently kept the last route's anchor. The
explicit blend now chooses the first eligible actual route/recall occurrence as
its canonical selection anchor. Each route retains its own actual discovery
anchor and records the canonical anchor separately. Validate equal parent/span/
text membership, both intersections and first-occurrence identity; do not invent
a common anchor or change unit IDs. Earlier profiles keep their prior behavior.
Raw control09 Packs remain actual historical outputs, not corrected executions.

Keep node and broader branches separate in actual observations. Retain node
membership as an advisory locator membership, never label broad hits as having
passed that filter. Record both RRF orders, their scope interleave and final pool.
Use evaluation-navigation-components-v3 to verify identical query vectors and
same-version hits; interleaved candidates have ranks without fabricated scalar
scores. Existing actual Pack/context/quote verifiers remain authoritative. Keep
new raw stages in the existing HUMAN_REVIEW_DELTA_PACK rather than a new platform.

The explicit navigation-v5 profile binds unchanged route-only v10, conjunct
groups, unique-anchor selection and this blend. Prior profiles retain their old
behavior; all new settings default false. No schema/API/default/publication
change. Actual whole-matrix local BGE/Pack controls must precede paid validation.
One raw candidate improvement does not authorize a successful-answer or GO claim.

Alternatives: removing the node filter entirely loses useful first20 candidates;
using only original Chinese text has negative diagnostic evidence; stuffing all
retrieved paragraphs violates context limits; widening60 BGE pairs or six durable
anchors hides the selection problem. Gold-directed query/section repair would
invalidate the evaluation. Preserving both rank streams within the existing20
pool is a bounded experiment whose regressions must remain visible.

Synthetic tests cover true same-version outside-node evidence, unchanged query
vectors, separate trace identity, false scope/vector/rank/interleave rejection,
foreign-version denial, branch bounds and explicit enablement. Test setup failures
remain retained. No paid authority is created or reset; actual Human and isolated
Test gates remain pending independently of continued Development engineering.

Final corrected control10 retains36 baseline completions and28 candidate
completions/eight timeouts. Same-source control11 with exact scoped physical
binding hydration and timing retains36 baseline completions and31 candidate
completions/five timeouts. Both keep all72 planned positions. No unit-identity
observation failure remains, but the candidate still fails the unchanged binding/
selection deadline and can exchange one necessary aspect for another. Separate
matched denominators and failures are reported in
`docs/V030_NODE_VERSION_BLEND_CONTROL_REPORT.md`; neither experiment replaces the
other. No Generator, paid Provider, Judge or Human grade is produced. A private
exact-token batching proposal has boundary/real-tokenizer controls but remains
uninstalled; no batching performance or answer-quality claim follows yet.
