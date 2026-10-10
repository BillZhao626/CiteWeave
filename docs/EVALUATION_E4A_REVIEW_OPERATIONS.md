# E4-A Human review operations

Current local batch: `.runtime/evaluation/e3/e4a-20261010/review-03/`.
Open `owner-review.html`. Raw source excerpts, original PDFs, actual answer and
review forms are local-only. Do not publish the batch or send it automatically.
Generation: `scripts/evaluation_e4a.py --output <fresh ignored E3 output>`; this
reuses frozen Core contracts and never connects to a provider or database.

Gold approval, answer assessment and Judge calibration are separate operations.
The nine Gold candidates have no Human approval. Only `e2-normative-must` has an
Accepted answer. The follow-up has an actual rejected Interpretation, not an answer.

Owner has since recorded **OWNER_NONBLIND_PRELIMINARY_ACCEPTED** for all nine
standard directions (three proposal versions, six original v1, no new edits).
This is not an approval receipt or an independent review. After saving source-first
notes, reviewers should explicitly check SHOULD condition granularity, external HTTP
scope, organization attribution, cache invalidation version boundaries and USGS measured
properties; details are in the [nonblind governance record](EVALUATION_E4A_OWNER_PRELIMINARY_REVIEW.md).
Keep that record and Owner opinions withheld during the initial blind stage.

1. Owner establishes two actual independent reviewers, custody/permission and truthful
   attestations. Give each only their `blind.html` files and original source access,
   not the Owner index, proposal, AI analysis or peer notes. Save independent source
   notes before exposing candidate proposals. Candidate-page inspection before that
   stage is exposure; do not mark `independent_blind=true`. An already exposed Owner
   may manage custody and resolve scope but cannot substitute for those blind humans.
2. After source-first notes are saved, each reviewer independently compares the
   `proposal.html`, including the per-case AI findings and alternatives. Confirm every
   necessary aspect, AND/OR relation, exact source/version/span and scoped refusal.
   Record discrepancies, absence uncertainty and real exposure in the rationale.
   Seeing the candidate at this second stage must be recorded; `independent_blind`
   requires independent source-first work and no exposure to peer outcomes or prior
   AI analysis before that work. It is not a claim of never seeing the candidate.
3. Fill `decision-form.html` or `decision-template.json`, separately for both people.
   Defaults intentionally fail approval admission: no identity/time/rationale/checks,
   and `independent_blind=false`. Combine the two downloaded objects into an array
   `decisions.json`; fill `reviewers-template.json` with real identity and attestation
   ArtifactRefs. Never use synthetic controls as declarations. Owner keeps the actual
   attestation documents and hashes them; a hash alone authenticates nobody.
4. Use existing CLI below. A REVISE/DISAGREE/UNCERTAIN blocks approval without an
   actual independent third reviewer. If semantics change, make a fresh candidate
   version and re-review; a third person cannot make an unchanged incorrect proposal
   valid merely by choosing APPROVE. Adjudication binds exactly `digest(decision1)`
   and `digest(decision2)` in `adjudicates`. Digest is Core canonical digest, not the
   pretty-printed file-byte hash. Real timestamps/identities are never inferred.

```powershell
$batch = '.runtime/evaluation/e3/e4a-20261010/review-03'
$case = 'e2-normative-must' # choose an exact listed Task ID
$human = '.runtime/evaluation/e3/e4a-human-01' # actual files; fresh outputs below
.venv/Scripts/python.exe scripts/evaluation_gold_review.py --packet "$batch/$case/packet.json" --decisions "$human/decisions.json" --reviewers "$human/reviewers.json" --independent-required --output "$human/approval-01"
```

Approval filename is `approval-<packet.id>.json`, printed by the Gold CLI. Packet ID
is in `packet.json`: unchanged MUST uses `e3-core-gold-review`; revised candidates
use `e4a-<Task ID>`. Add `--adjudication <third-decision.json>` only for a genuine
third review referencing the exact disputed decisions. Schema is available in the batch.

Gold-only approval uses `evaluation_core.py gold-workspace-refresh --workspace
"$batch/candidate-workspace.json" --packet <packet> --approval <receipt> --output <fresh directory>`.
It updates current Gold and preserves the old score-Gold identity and NOT_RUN state;
no output or answer score is invented. For several approvals, use each new workspace
as input to the next refresh. New Gold is incompatible with old score semantics until
a separate same-standard regrade; no old Human/Judge label is transferred.

For the sole Accepted answer, bind its reviewed Gold **before** filling answer labels:

```powershell
.venv/Scripts/python.exe scripts/evaluation_core.py bind-reviewed-plan --plan "$batch/review-plan-actual.json" --packet "$batch/e2-normative-must/packet.json" --approval "$human/approval-01/approval-e3-core-gold-review.json" --output "$human/bound-plan-01"
$plan = "$human/bound-plan-01/result-bind-reviewed-plan.json"
```

The E4-A proposal plan is version2: the AI answerability hint was withheld. Source,
output/context/citation/segmentation and rubric identities are unchanged. Binding an
actual approval creates another plan version/hash. Rebuild both answer forms from
`human-form-actual.json` with that **new** `digest(ReviewPlan)` before review/import.
Export correctly bound empty forms with:

```powershell
.venv/Scripts/python.exe scripts/evaluation_e4a.py --forms-plan $plan --output "$human/answer-forms-01"
```

Use real `ReviewImport.id/version/reviewer/timestamp`, keep exact metric/item membership,
and label each unit PASS/FAIL/UNCERTAIN/PENDING with an evidence reference and rationale.
PASS means no error; FAIL means an error even for error-rate metrics. Never paste the
AI provisional E2 diagnostics into these forms. The original six-claim segmentation
is itself pending Human scrutiny; changes require new segmentation/plan identities.

```powershell
.venv/Scripts/python.exe scripts/evaluation_core.py human-import --plan $plan --review "$human/answer-review1.json" --output "$human/import-01"
.venv/Scripts/python.exe scripts/evaluation_core.py human-agreement --plan $plan --review "$human/answer-review1.json" --second-review "$human/answer-review2.json" --output "$human/agreement-01"
# If needed: independent ReviewImport from third human, adjudicates=[ArtifactRef(r1),ArtifactRef(r2)]
.venv/Scripts/python.exe scripts/evaluation_core.py human-agreement --plan $plan --review "$human/answer-review1.json" --second-review "$human/answer-review2.json" --adjudication "$human/answer-adjudication.json" --output "$human/agreement-02"
.venv/Scripts/python.exe scripts/evaluation_core.py workspace-refresh --workspace "$batch/workspace.json" --input "$batch/input-e2-normative-must.json" --previous-score "$batch/score-e2-normative-must-2.json" --plan $plan --review "$human/answer-review1.json" --second-review "$human/answer-review2.json" --output "$human/workspace-01"
```

Add the genuine adjudication to `workspace-refresh` when required. Unresolved
disagreement keeps semantic results UNCERTAIN. A subsequent refresh uses the newly
written `workspace.json`, `input-current.json` and new score file. All outputs must be
fresh directories under `.runtime/evaluation/e3`; this existing CLI restriction is
retained instead of expanding Core. None of these file operations starts PostgreSQL.

After actual Gold binding regenerate Judge requests with `judge-request --plan $plan
--rubric "$batch/rubric-core.json" --output <fresh directory>`. Give a future authorized
transport only `result-judge-request.json`, never ReviewPlan/approval/Human labels or
this report. The candidate request is a schema/input readiness artifact, not a
dispatched call. Actual Judge result import, agreement and calibration use the existing
[E4 CLI](EVALUATION_E4_GOLD_JUDGE_READINESS.md). Judge transport requires a separate
precise budget/identity/deadline contract; old E2 authorization is not reused.

Workspace browsing, if later needed, must use the already validated owned launcher
and explicit local admin configuration. This E4-A delivery uses files and static
browser materials only; no PG or ordinary business-app startup is needed.
