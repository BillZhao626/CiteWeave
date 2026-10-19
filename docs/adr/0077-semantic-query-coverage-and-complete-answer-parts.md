# ADR 0077: Explicit search coverage and complete answer parts

Status: Experimental, default off; real effectiveness not yet verified (2026-10-19).

Actual fixed-input BGE control14 ran all36 positions/101 query pairs using the
same previously verified eligible bodies. Both72 arms completed under the same
10-second BGE stage per position/arm. Replacing original+route queries with each
route alone for multi-route requests did not repair the recent four targets and
lost additional historical provisional reference ranges. These are post-terminal
rank/quota probes, not Packs or semantic scores. Do not install route-only BGE.
Node-first lane and interchangeable-anchor proposals also have no demonstrated
solution to the observed six-anchor exhaustion; neither is installed.

Keep original+route BGE, scope, ranking, grouping, all limits and the original
compound instruction. Add optional interpretation contract `relevance-v11` with
the identical closed v10 wire schema. Its prompt asks for search coverage of the
independently requested propositions, practical guidance and contrasts, preserves
conditions on their own objects, and uses natural English terms alongside useful
literal identifiers. Routes remain advisory, at most3 ASCII120-character phrases
under offered aliases. They do not become intent, source or answer authority.

Add optional `answer-semantic-closure-v2`. Keep all v1 evidence, refusal, role,
condition, exception, normative strength, conditional-input and citation rules.
Request short ordered answer parts with supported actions/procedures as well as
results and timing, and explicit scoped limitations for unsupported parts.
No Gold, protocol-specific answer, case ID or scoring aspect enters either prompt.

Evaluation profile `navigation-v8` is v7 plus both prompt versions. It is a bundle,
so a fresh v7/v8 comparison can establish only the observed combined effect;
it cannot attribute an answer difference to one prompt alone. All old profiles
and product defaults keep their previous prompts. No durable schema/API migration,
new model, tool, retry, decision, token/byte budget or deadline is introduced.
Authored wire tests prove guards, not natural-language effectiveness. Real fresh
outputs and a complete review delta are required before any quality conclusion.
