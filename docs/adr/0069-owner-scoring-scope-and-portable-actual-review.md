# ADR 0069 — Owner scoring scope and portable actual review

Status: accepted for nonblind Development review, 2026-10-18.

The confirmed D3 decision identifies a received/sent mismatch between an original
question and one proposed Gold aspect. Scoring that aspect against the original
question would invent a requirement. Silently removing it would conceal a missing
assessment and reduce the original denominator.

Keep the original question, full Gold, actual output and actual model context.
Show the excluded aspect as UNSCORABLE_GOLD_QUESTION_MISMATCH with its reason.
Bind the Owner decision source hash, original question/Gold hashes and complete
original/excluded aspect membership in a versioned review plan identity. Keep the
existing Evaluation Core segmentation hash over claims/aspects unchanged; Owner
policy must not be inserted into actual generation evidence. Original plans remain
valid. Reject missing or mismatched scope on a scoped plan.

A genuine Human submission may establish failure through a valid aspect, critical
claim, refusal/history error or severe error. It cannot establish whole-task PASS
while a required original aspect remains unscorable. Retain the original task and
aspect denominators; report the unscorable count and pending metrics separately.
Blank forms and AI suggestions never create Human submissions or Gold approval.

Extend the existing HUMAN_REVIEW_DELTA_PACK with both actual frozen cohorts,
source-bound current-output Judge requests/results and terminal/interruption
receipts. Every historical and failed result stays separate. Match Judge rows by
actual row hash, not just question ID. First-partition Judge structural validity
does not certify complete answer quality or substitute for Human calibration.

Serialize/hash the full review JSON incrementally with exactly the existing
canonical bytes. Verify that full file against all split records and shared
receipt; no large-file verification may be skipped. HTML, full Markdown, full
JSON, editable CSV, hashes and portable ZIP retain the same review identity.

Alternatives rejected: editing frozen Gold/outputs; scoring sender Gold against a
receiver question; reducing the task denominator; treating all-valid remaining
aspects as full success; adding policy to model context; relaxing Core identity;
omitting large raw material or verifying only an index.

No business schema, API migration, product default or release activation changes.
Contract tests use synthetic declarations only. Actual original and extracted
packages require identity/hash/link verification and browser checks before
delivery. Human and protected independent Test remain separate pending gates.
