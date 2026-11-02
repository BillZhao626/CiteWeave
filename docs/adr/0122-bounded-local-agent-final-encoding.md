# Bounded local Agent final encoding

The saved real Agent acquired native formulas but exhausted2048 output tokens
while writing a long answer and redundant arrays; no valid Final was delivered.
This does not establish full rule coverage or semantic correctness.

An explicit local manifest may select `agent_final_schema=closure-v1`. The local
decoder uses the existing ClosureFinal representation: answer only for normal
paraphrases; answer plus mandatory exact quote declarations when requested.
Inline citations, quote identity, finite candidate checks and Publisher remain
unchanged. No output repair, substring truncation, semantic PASS or review retry
is introduced. Existing manifests default to legacy encoding.

The local output ceiling is3072 tokens, using the already existing a13-3072
profile. Request count, expiry, phase/Run deadlines and context token limits are
still separately enforced. No paid Provider authority changes. We prefer this
bounded declaration to unbounded output increases or post-hoc JSON salvage.

Apply the request adapter before Working Set fitting, so actual wire size and
visibility receipts include the decoder schema and local model identity. The
final durable phase and Native Candidate use that exact same request. Forward
response_format through the tokenizer's template preparation as well. Existing
Core replay recognizes only the exact local declared schema, not arbitrary
schema-shaped responses.

Rollback selects legacy in a new explicit manifest and the prior output profile;
do not rewrite old manifests, phases or Run results. No migration is required.
Offline schema/citation/quote/budget controls prove encoding boundaries only;
new real local Runs and source-based evaluation must establish final quality.
