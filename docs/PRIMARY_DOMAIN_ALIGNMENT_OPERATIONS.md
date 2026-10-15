# Primary dataset and Human Review Pack vNext

The final ignored root is `.runtime/evaluation/recovery-20261015/corpus-alignment-20261015/final-candidate-v5-r3/`.
`PRIMARY_DOMAIN_DATASET_VNEXT/dataset.json` is the 33-case primary-only Preparation, with
admission, Core dataset/Gold, policy and model-input whitelist exports. Root `dataset.json`
is the 215-view combined archival preparation. `scope-manifest.json` defines report roles.
The primary-only directory also contains its own dataset-bound `scope-manifest.json` and
`scope-inventory.json`; use these with that directory's 33-task Core export. The combined
215-view role manifest cannot be substituted for a different dataset identity.
The final Owner entry is
`.runtime/evaluation/recovery-20261015/corpus-alignment-20261015/final-candidate-v5-r3/HUMAN_REVIEW_PACK_VNEXT/owner-review.html`.
Earlier candidates/renderings, including the mobile-overflow failure, are retained. The last
candidate uses Core's existing `fixed_pdf` material class so all 19 real parser/material records
are counted by the existing validator; the raw PDFs, page spans and technical Gold did not change.

The review's priority is: two final decision diffs; 33 new primary cases; previously changed
telecom Gold; key multi-turn/Agent cases; other exposed regressions. The prior 99 NO_CHANGE
records are retained for traceability, not a request for another complete audit. Families stay
together. Each item contains original question, proposed reference answer, necessary aspects,
exact source page/text spans, alternatives, refusal boundary, AI pre-review, old/new identity and
actual execution/assessment fields. NOT_RUN actual fields remain null; Gold is never an actual answer.

HTML, full readable Markdown, structured JSON, hash manifest and portable ZIP are generated
from one receipt. The exact Owner attachment is in the package with its SHA. All source text
allowed in this package retains its notice/attribution. No raw PDF, restricted ETSI/ITU body,
private credentials, protected Test or old paid raw trace is included.

Open the index, inspect the candidate, edit/download only reviewed JSON objects, and use the
existing `scripts/evaluation_dataset_recovery.py import` command with that **combined review
dataset**. Review templates are bound to the combined SHA, not the primary-only SHA. Put the
actual reviewed declaration and downloaded JSON inside the authorized recovery runtime. APPROVE
requires the actual declaration's SHA, Human identity declaration, zoned timestamp and existing
required checks. A request to revise is not an approval. Imports are append-only, idempotent and
conflict-preserving. Do not invent absent identity/time or have the Agent prefill other approvals.

Example (replace placeholders with actual files; this does not create a decision):

```powershell
.venv\Scripts\python.exe scripts/evaluation_dataset_recovery.py import `
  --dataset .runtime/evaluation/recovery-20261015/corpus-alignment-20261015/final-candidate-v5-r3/dataset.json `
  --decisions <actual-reviewed-json> --output <fresh-review-event-directory>
```

The complete two-case semantic decisions are already recorded; the blank generic forms do not
invalidate or reopen them. Further formal import must not pretend that the Owner attachment
contains external signatures, precise review time or all importer check attestations.

Rebuild with `primary_domain_alignment.py --request <exact-original> --parsed <parse-02>
--output <fresh-owned-directory> --commit <exact-baseline>`. Acquire/parse helpers are finite and
separate; ordinary rebuilds do not download, open Test, start services or dispatch models.
`evaluation_dataset_verify.py --review-name HUMAN_REVIEW_PACK_VNEXT` reuses the existing
source/Core/package verifier. `evaluation_dataset_browser.cjs` verifies original and extracted
portable views, editable download and local links. None of those actions constitutes Human approval.

The existing Core CLI adds `scope-report --preparation <bound-dataset> --scope-manifest
<role-sidecar> --experiment <original-experiment> --receipts <original-receipts-array>
--scores <actual-scores-array> --output <fresh-ignored-directory>`. It retains original
receipt and experiment identity and validates full inputs before displaying scope slices.
