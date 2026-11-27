# ADR 0144: Record stage losses and recoveries over immutable evidence ranges

Status is adopted for development diagnostics.

Evaluation Core already projects document atoms into exact source ranges and
supports complete alternative evidence groups. Use those same groups to
measure successive observed stage outputs. An observed empty stage represents
zero coverage. An unavailable stage has no measurement. A loss between two
observed stages is an interval when an intervening stage is unavailable. A
recovery requires a preceding measured absence. Partial overlap is recorded
separately from a complete supporting group.

Reports keep the stage cutoff, projection identity, planned and observed
denominators, and whether the data came from an actual archived run or a
fixed-route component experiment. Duplicate and overlapping spans receive
credit through their union. A complete alternative range set is sufficient.
An absent registered group may motivate a new alternative source review.
Stage observations carry no semantic entailment, publication or acceptance
authority. Standard graded ranking metrics require appropriate relevance
judgments, so the first analysis labels existing group-completion rank
metrics separately.

Reusing the current Evaluation Core and archived request data avoids a second
runtime evaluation ledger or a new answer sample simply for measurement. Core
quality detail traces can carry the bound observations alongside actual inputs.
Existing contracts, scores, calibration requirements and release gates remain
versioned independently. No data migration is required.
