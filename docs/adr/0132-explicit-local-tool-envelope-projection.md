# ADR 0132: Explicit local tool-envelope projection

Status: Accepted for opt-in local Development; quality unqualified.

Actual 14B Polar Run 85278aec returned a complete Qwen `<tool_call>` envelope as
assistant content, together with duplicated reasoning. The server selected its
Hermes parser and supplied no native `tool_calls`. The application treated this
as an acquisition stop and then refused with zero observed body evidence. This
is the earliest observable integration failure; it is not evidence absence.

An explicit immutable local manifest may choose `qwen3-envelope-v1`. Only a
complete sequence of offered-name JSON object envelopes, optionally preceded by
one complete reasoning block, becomes the existing tool-call representation.
Original HTTP bytes and their SHA remain retained; decoded response and raw wire
have separate identities in the existing phase trace. Generated call IDs bind
the raw response hash and order and are labelled as application identities.

No prose extraction, partial JSON, argument completion, need translation or
schema relaxation is allowed. Existing arguments, source/locator authorization,
exact user-excerpt checks, tool/decision budgets and final validation still apply.
Final-phase content is never reinterpreted as a call. The default remains the
server's native response. Historical responses and scores are not backfilled.

Alternatives: reject this server/model combination, or update the whole server
binary. This narrow declared representation bridge permits testing the already
verified weights without an unrelated runtime upgrade. No database migration is
required; the opt-in changes the manifest identity and candidate configuration.
