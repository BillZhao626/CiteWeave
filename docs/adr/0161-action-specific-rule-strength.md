# ADR 0161 — Action-specific rule strength in evidence-first answers

Status: opt-in development, 2026-11-29.

Two actual fixed Generation responses isolated a quality regression after
ranked evidence was appended. Both quoted a recommendation against updating
an estimate but used the prerequisites of sample generation to give a
categorical opening conclusion about updating. The prior product answer
preserved the recommendation strength. The stronger appendix still helped
the separate HTTP/3 control-stream answer identify both applicable rules.

Add `answer-evidence-first-v2` as a selectable documentary prompt. Keep the
ranked evidence, user message and all model options fixed. Three sentences
require action-specific rule strength in the opening and explanation and
preserve recommendations when a different action has a strict prerequisite.
The same-evidence two-position Provider check restored the distinction for
RTT and preserved all four required HTTP/3 control-stream aspects. The RTT
answer still omits the independent local-time premise. These evaluations
belong to exposed development, with no new product Final or formal score.

Considered retaining the broader append policy, which changed all 17 fixed
RFC contexts and regressed the RTT rule in the output. The shorter appendix
did not resolve the modality regression on its own. Product defaults,
persisted answer identities, validators and API contracts continue as before.
No migration is needed.
