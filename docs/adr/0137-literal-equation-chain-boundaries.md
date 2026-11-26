# ADR 0137 — Preserve operand boundaries in finite arithmetic validation

A retained native answer displayed a nested expression followed by `40 + 20 + 25 = 85 ms`. The checker consumed the first operand while skipping a preceding incomplete equality. It then matched `20 + 25 = 85 ms` and blocked publication.

Resume scanning at the first right-hand operand when it starts another arithmetic expression. Skip partial literal suffixes following an unsupported operand and operator. Whole literal equalities retain exact rational arithmetic and the existing rules for correction, citations and eligibility.

An alternative would extend the evaluator to arbitrary source expressions or delegate arithmetic to a model. Neither is needed to determine the value of this complete literal expression. The change requires no schema migration, historical reclassification or retry. The original no-Final Run remains immutable. The recorded comparison of 22 real drafts changed one eligibility decision; downstream publication and semantic quality require fresh Runs.
