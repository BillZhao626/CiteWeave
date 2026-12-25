# 0311 · Inspecting a near miss separately from answer evidence

## Problem

A unit and an object are insufficient to identify a value. For example, a
reader asking about compensation can get the deposit on the same item. Both
the document and its physical location may be correct.

## Decision

For explicit questions about a recognized charge in ordinary Chinese prose,
reuse the installed tokenizer and keep the requested role separate from the
search topic. Look for the named charge and a monetary figure or an explicit
status in one clause. Preserve the original paragraph, including conditions.
Reject ambiguous cross-charge associations. Mark the matching clause using
half-open Unicode code point offsets relative to the resolved quotation.
Recompute the ranges before returning the receipt. These display ranges do
not modify canonical block or PDF character offsets. An exemption or pending
amount is useful even when no number is justified.

If the source has no selected point and a directly relevant paragraph mentions
another amount, retain one separate diagnostic locator for that version. It
cannot enter the answer references, claim labels, operands or excerpts.
The client has to request it explicitly. Reuse authorization, membership,
version, offset and original-file checks. Before displaying the passage check
that it is still excluded and verify the returned text. Label this view and
disable copying it as evidence. A missing or altered record fails closed.

## Tradeoffs

Blindly choosing the nearest number can cross a clause boundary. An extra
model call would add latency and send unnecessary content. This policy favors
precision on explicit roles. It cannot resolve arbitrary paraphrases,
cross-paragraph definitions or conflicting terms. It does not establish a
legal obligation. Cold tokenization is a separate latency cost. The features
add optional receipt metadata only. To roll back, stop producing new typed
amount queries while keeping the old verifiers and the separate diagnostic
view. No index, migration or duplicated body is required.
