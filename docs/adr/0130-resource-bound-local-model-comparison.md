# ADR 0130 — A distinct resource-bound local model comparison

Status: Accepted for bounded local qualification; model quality unqualified.

## Evidence and decision

Actual Run e2b91f54 delivered a wrong RAN1 report identity despite the correct
literal body title and BODY/HEADER mapping. Fixed42-quote diagnostics with8B and
the already retained4B Instruct2507 also failed. A second4B diagnostic additionally
bound complete opening `Title:` and `Source:` fields to their actual citations,
without extracting meeting answers; it still misread the report identity. Do not
integrate that failed prototype or continue small-model prompt/schema/seed tuning.

The Owner's2026-11-05 instruction allows a bounded local capability comparison
and resource-backed model changes, with160 new local requests as a joint ceiling.
The official Apache2 Qwen3-14B Q4_K_M artifact is pinned to revision
`530227a7d994db8eca5ab5ced2fb692b614357fd`, SHA256
`500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0`.
Acquisition is into a new ignored directory; old caches and licensed sources stay.

Resource feasibility is measured before acquisition. Official architecture is40
layers,8 KV heads,128 head dimension. After stopping only verified idle owned
model/retrieval processes, approximately5.35GB RAM and33.6GB disk were available;
GPU baseline was1338MiB of8188MiB. A proposed24-layer GPU offload,12,288 context,
q8 KV and one slot has a conservative feasibility envelope. Loading, actual memory,
latency and quality remain unverified until observed. A prior48-layer sketch was
not admitted and is preserved as a failed preflight, not qualification evidence.

Use a distinct `cw-local-qwen3-14b-q4km` identity through the existing verified
llama.cpp adapter. The exact weight, executable, process, sampler, input/output
and expiry checks remain. No generic local alias or external fallback is added.
One fixed full-input comparison cannot certify a domain. Subsequent product
qualification must freeze its own complete code/model/source/rubric identity.

## Alternatives and migration

External3GPP inference is outside source permission. The two already present
models have direct counterexamples. A large download without resource evidence,
unbounded small-model retries and suppressing valid citation/source checks are
rejected. This decision does not choose an external paid model or change RFC scores.

Alembic0023 only extends the existing local provider check to the distinct alias;
it preserves zero provider fee, single send, explicit run binding and immutable
receipt ownership. No historical rows, registered versions or outputs are renamed.
Populated14B receipts prevent a lossy downgrade; use fix-forward. Empty downgrade
returns the exact prior4B/8B constraint. Paid phases retain their positive cost
rule and unchanged existing rate card.

## Validation and limits

Owned PG tests cover populated upgrade identity, repeat admission, UNKNOWN fencing,
refused lossy downgrade and the paid zero-cost rejection for each local alias.
File/process/template checks and full request accounting apply before actual sends.
Model loading and actual answer tests are separate from these authored controls.
Formal support, Human, independentTest, browser and Owner Release gates remain.
