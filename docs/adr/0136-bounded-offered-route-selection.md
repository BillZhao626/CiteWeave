# ADR 0136 — Bounded application selection from offered navigation routes

Status is experimental and disabled by default.

In the R1 development pilot a four-route Interpreter response exceeded the three-route wire contract. In the saved GOAWAY run two of the rejected routes pointed to HTTP semantics. Fallback retrieval brought only the HTTP/3 document into the final pack. A component control that reserved a second document's top general-retrieval hit instead selected the history of HTTP, missing the retry rule.

The opt-in application decision runs after validation of all proposed routes and the existing independent-turn constraints. It retains the first explicit locator for each proposed source, then adds distinct offered locators in proposal order up to the existing three-route execution ceiling. More than three proposed sources keeps the original-question fallback. Exact input, rejected wire and chosen application routes remain available to review. Scope and publication checks continue to use the existing immutable bindings. The model's original wire remains invalid.

The experiment compares this selection against the existing empty-route fallback. Raising the schema limit would change tool capacity. Increasing source diversity in rank order supplied irrelevant history in the observed control. Retention can still select irrelevant titles and lose alternate lexical queries at the same locator. Pre-register semantic coverage, supported complete answers and previously correct cases before promotion.

No migration or data rewrite is required. Disabling the setting restores the original selection policy. Historical results retain their previous identities.
