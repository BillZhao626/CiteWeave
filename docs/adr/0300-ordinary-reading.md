# ADR 0300 · Match the reader's question to the author's structure

Local reading candidate following ADR 0299. This is separate from the answer Writer and business memory.

## Observations

A reader compared two sets of minutes. Our extracts about a service and a proposed event were correctly cited but unrelated to the requested operating hours. A body-only character overlap control chose the introduction. Adding heading words improved the section choice and still returned an entry cutoff in the second version. A follow-up about a day can refer to the opening schedule or a proposed event. A question about participants should not carry the old time constraint.

## Decision

- For ordinary Chinese text, first bind the selected immutable versions. Find a unique matching heading or a contiguous literal in the text, excluding interface phrases. Mark a derived heading as such. Explicit quotes, protected requests and the established technical-document route take precedence. Titles supplied by a user as metadata are not facts.
- Carry an authored topic separately from a temporary day or type of measurement. A return requires the earlier version scope, a number in a different section is not evidence of the active rule, and a missing subject with multiple possible quantities should lead to a clarification. Widen a broad question about remaining issues separately from a narrow follow-up. A negative vote, an unresolved question and a conditional clause need distinct treatment.
- Sample informative paragraphs under separate headings. For a study, keep methods, outcomes and limitations together when the document supports them. Always display the actual quoted language. Highlight printed values without changing the text. Keep the author, scope, section and exact version-bound references attached. A lexical match, a source label or a distance score is not proof of entailment.
- Keep the checked lead visible. Expand the evidence below it on request to avoid printing the entire lead twice. Show unresolved interpretation and missing sections honestly. Reject silently reusing the last upload queue when a file selection is invalid.
- A broader model rewrite would require additional data rights and another correctness check. A single embedding search does not guarantee evidence on each side. The initial extractive option leaves complex paraphrases, poorly structured documents, units across blocks, conflicting rows and joint numerical inferences unresolved.

## Compatibility

The optional reading target, derived topic origin and unapproved category extend OpenAPI. Re-export and regenerate frontend types from the Python models. Existing records remain readable and keep their original digest. No SQL migration, reindex or change to span identity here. To roll back, keep a reader capable of opening the recorded response vocabulary. Never delete history, rewrite a receipt, or route the document to an external model on fallback.
