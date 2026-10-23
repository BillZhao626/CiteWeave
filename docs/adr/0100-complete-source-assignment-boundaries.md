# ADR 0100: Recognize complete arithmetic assignment boundaries

Status: Development candidate; final answer benefit not yet established.

In quality42, two real MSS retrieval routes recalled the exact complete effective
MSS equation. Both recorded `physical_unit_unfinished_boundary` before BGE because
the equation ended in a variable rather than sentence punctuation. Its absence
from final model context was not simply failed recall or final capacity pressure.
The source identity and original physical unit are retained in the local witness.

Keep physical grouping, original text, Evidence IDs, source/version checks, pool
size, ranking and all token/byte/anchor limits. For a unit otherwise rejected only
for missing terminal punctuation, recognize a bounded complete arithmetic
assignment with a strict AST allowlist. Accept one named assignment, numeric
literals, arithmetic operators and bounded min/max calls. Never execute it or
interpret its symbols. Prose, comparisons, incomplete syntax, unsupported calls,
multiple assignments and nonfinite/boolean literals stay ineligible. An unjoined
following operator line prevents acceptance as a complete boundary. Mark newly
eligible units with the versioned syntactic-boundary annotation.

This recognizes syntax, not applicability, semantic completeness or correctness.
The original rule's conditions and definitions still require actual retrieval
and a correct final answer. A changed eligible pool can displace other units;
fixed-route replay and actual protective final answers are mandatory. No task,
protocol keyword, Gold, desired result or model answer enters the recognizer.

Rejected alternatives: discard every unpunctuated formula; raise retrieval or
context limits; select the target by case identity; synthesize an equation from
Gold; or execute source expressions. No new adapter, framework, public API,
database schema or migration. Historical Runs and the Champion are unchanged.
Promotion requires actual final-answer gains with existing correct behavior
protected; otherwise retain this evidence and reject the candidate.
