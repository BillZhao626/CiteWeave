# ADR 0116: account for each runtime review edit

Status: accepted for local verification; optional review remains disabled by default.

## Problem and actual observation

The rejected four-task runtime-review qualification exposed a correct native
GOAWAY boundary answer followed by an incorrect reviewer-added proof condition.
The existing binder checked that findings quoted the current request, draft and
visible evidence. It did not establish that those findings described every edit.
The saved real response also deleted a retry permission in an unreported body
sentence. Exact source quotes alone did not justify that semantic change.

The persistent-congestion native draft calculated a correct duration in its body
but contradicted it in its opening and treated an explicit loss premise as absent.
Its reviewer repeated the premise error and returned an invalid extra field.
MSS had a malformed KEEP response; authentication retained an unsupported optional
link. None of these observations is repaired by accepting additional fields or
normalizing malformed responses.

## Decision

Version the existing opt-in reviewer as `grounded-answer-review-v2`. Each REVISE
finding must identify one unique, nonoverlapping draft region, separated from
other regions by unchanged text. Match the protected prefix, suffix and intervening
anchors exactly. Reject unreported edits, ambiguous anchors, unchanged findings
and answers over the existing 20,000-character bound. Store actual before/after
regions, Python string offsets, bound evidence and diagnostic changes to numbers,
negation, conditions, actors/directions and normative words. These signals are
explicitly unverified; they are not a semantic entailment decision.

The new prompt requires a minimal KEEP object, preserves explicit hypothetical
premises and specific exceptions, and requests consistency across the whole answer.
REVISE must account for every changed byte. Do not repair the old malformed KEEP,
strip an extra field, fall back to a known wrong native draft or make another call.
The native generator, tool budgets, sources, ranking and authorization remain as
before. KEEP is still an exact draft retention decision, never task PASS.

Read stored Agent v1 traces using their recorded revision and prompt digest.
Do not apply new v2 edit rules to an already completed v1 record or rewrite its
proof. The old prompt is retained. No durable schema or API change is needed.

The saved real Agent replay also exposed an existing closure-verifier omission:
its native proof comparison omitted `required_evidence_coverage`. Extract the
existing requirement identity transition for use by both execution and read-only
replay. Rebuild need bindings from recorded tool arguments and previously observed
source identities, compare the exact receipt metadata and request/working-set
coverage, then reproduce that final proof field. Do not drop the field or treat
read retention as semantic support. This repairs audit replay, not the wrong answer.

## Alternatives and limits

Automatically preserving the native draft on any reviewer error would publish
known wrong drafts, including the persistent-congestion example. Accepting damaged
JSON would not fix the demonstrated semantic errors. A second reviewer would add
unapproved cost and another unvalidated model decision. A general claim-planning
platform is unnecessary for this concrete edit-accountability defect.

The edit guard can reject the saved hidden GOAWAY edit. It cannot prove that a
fully reported change is correct, nor detect every wrong KEEP. The saved MSS and
Agent responses remain invalid, authentication's optional claim remains uncorrected,
and no new model answer is created by replay. This is not complete semantic closure
or a quality gain. A separately authorized, frozen actual E2E comparison must test
all four failure clusters and protection cases before promotion. The previous
source-only pending request does not authorize a reviewer or an Agent call.

## Validation and migration impact

Use original synthetic controls for protected text, ambiguity, disjoint edits,
citations and legacy proof compatibility, plus zero-Provider differential replay
of the four saved real RFC drafts/responses. Preserve failures and unchanged
answers explicitly. Existing formal Human, independent Test and release gates
remain untouched. There is no database migration, no data backfill and no
reassessment of historical scores.
