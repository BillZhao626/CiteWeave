# ADR 0115: Literal equation and definition units

Status: Experimental opt-in; real final-answer improvement is not yet measured.

## Observed problem

An actual MSS Development answer lacked the complete effective-MSS formula.
The frozen trace proves the complete formula was already recalled and ranked;
final selection rejected it for evidence budget. The selected seeds occupied
3,728 of3,750 allowed characters. Adding its58-character formula would exceed
that unchanged bound, although990+32tokens would fit the1,024-token bound.
This is a final selection/representation failure, not missing source recall.

The original physical grouping split an introductory normative paragraph, its
display equation, a literal where-marker, and the equation's four definitions
into independent units. A single combined block has338BGEtokens and cannot be
admitted under the existing318-token pair bound. It must not be truncated or
admitted by raising that bound.

## Decision

Add a default-off source-expression profile to the existing published-node
retriever. Only verified published parents qualify. Preserve every original
atom in order. Recognize a complete bounded arithmetic assignment immediately
after a colon-ended introducer and immediately before a literal where-marker.
Its contiguous bullet definitions must bind every literal expression variable
exactly once. Missing, duplicate, extra or ambiguous definitions do not gain
the grouping. No question, case identity, Gold, answer, normative keyword or
filename determines grouping.

Create two source units: introducer plus complete equation, and where-marker
plus the entire definition list. They retain exact source spans and child
anchors. Existing atom, character, BGE, per-route pool, seed, final context and
deadline limits still apply to each complete unit and selection. Oversized
units remain unavailable; no partial definition list is represented as complete.
The actual source's two parts are5atoms/364characters/115tokens and
12atoms/865characters/223tokens. This is source context, not a semantic proof,
an arithmetic answer or a model correction.

An explicit experimental setting/CLI option selects this profile with the
existing whole-rules, conjunct-unit and version-blend settings. It cannot be
mixed silently with the separate source-layout-list profile. Query strings,
prompts, models, ranking algorithm, index, source offsets and source scope do
not change. Derived unit memberships and therefore their BGE inputs/selection
can change; receipts use a distinct revision. Generation context can change
because the chosen units change. Default-off execution retains old grouping.

## Evidence and limits

Actual SQL restoration and pinned local BGE reproduced the old routes, unit
texts, scores and full Pack identity. The private new grouping retained the
normative smaller-of condition, formula and all variable definitions with
48atoms/987seedtokens/5,645serializedcharacters under the old bounds, versus
46atoms in the old Pack. It retained33old atoms and replaced13; this is not a
strict superset or an unchanged-context claim. The replaced context included
an option-size paragraph and PMTUD background; the new literal definitions
explicitly retain header/option meanings. Required coverage and protected
answers still require proper regression assessment.

The final production-path replay used real owned SQL, the pinned local models,
and recorded original Qdrant hits revalidated against the same immutable SQL
identities. It did not issue a new Qdrant search. Query vectors matched exactly.
MSS's complete source block survived the production selector and pure evidence
validator. GOAWAY and authentication retained exact original generation context
and BGE scores, including authentication's pre-existing dependency reads. An
earlier replay omitted that dependency flag and failed the authentication context
comparison; its failure is retained separately. Authenticated loopback HTTP was
also checked against three saved actual outcomes, preserving the missing result
as409. Browser UI remains unverified while local browser control is disabled;
HTTP readback is not substituted for interactive browser acceptance.

Local replay is not a new Provider run, answer-quality gain, Human assessment,
independent Test or release certificate. The prior automatic-review candidate
was rejected and remains off. This source representation does not repair its
misreading of current task premises. Real E2E qualification needs separate
explicit paid authority; historical requests and grades remain untouched.

## Alternatives and migration

Raising budgets, forcing a formula by task-specific keywords, injecting Gold,
changing queries or dropping arbitrary source text were rejected. Combining all
material into one338-token unit violates the old BGE bound. A separate source
read envelope is unnecessary for this observed case: the material was already
read and the two complete source units fit existing bounds.

No durable schema, source parser, published artifact or index changes. The
new revision is a query-time derivation receipt and additive typed enum. There
is no Alembic migration or historical row rewrite. Full source identity and
scope validation continue through the existing repository/citation workflow.
