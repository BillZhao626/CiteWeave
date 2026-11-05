# ADR 0133: Explicit text-only thinking generation

Status: Accepted for Development; release and independent Test unqualified.

Two fresh public-RFC fixed-source diagnostics retained the prior non-thinking
semantic failures despite correct visible rules: an extra POST retry condition
and failure to apply confirmed-handshake key/state disposal. Thinking-high with
4096 combined output tokens actually truncated without an answer. A bounded8192
comparison completed in34/48 seconds, used5921/8043 output tokens, and corrected
these two errors in AI developer review. These are component diagnostics, not
product Finals or full-cohort scores.

The server may explicitly bind generation_reasoning_effort to low/high/max in
RuntimePolicy. The generation request carries enabled thinking before measurement,
wire hashing and phase admission. Interpretation and default policies retain their
existing non-thinking wires. This profile is text-only: tools, assistant history,
JSON extensions and unsupported fields remain denied. Local backends cannot
silently acquire this remote profile.

The explicit conservative accounting identity reserves the complete actual UTF-8
wire plus2048, checks its full output reservation against the model context, and
does not claim exact thinking tokenization. Reported completion usage includes
reasoning and answer and remains checked against the phase grant. Stream parsing
exposes content only; raw HTTP capture privately preserves reasoning provenance.
Each PhasePlan may declare1..600 seconds (default35), always bounded by the Run
deadline and grant expiry. The initial generation phase uses120 seconds because
the actual48-second result cannot fit35. Single sends/UNKNOWN protection remain.

Alternatives: keep the disproven non-thinking route, silently toggle the provider,
or add another prompting/review loop. The explicit existing RuntimePolicy/provider
seam avoids those ambiguities. No durable schema/data migration is required;
default behavior and historical request bytes/scores are unchanged. Real product
same-task and regression assessment must precede a frozen full cohort.

Protocol reference: https://api-docs.deepseek.com/guides/thinking_mode/
and https://api-docs.deepseek.com/quick_start/pricing/ (verified2026-11-05).
