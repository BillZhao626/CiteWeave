# ADR 0143: Close interrupted fallback PDF sentences within the existing Pack budget

Status is a default-off development candidate.

Saved transfer requests exposed two physical interruptions. A single Astropy
line lost both its opening definition and the end of the sentence after a
lower-priority group used part of the continuation budget. A jq rule ended
inside a retrieval child. Its readable next line began in the adjacent child,
but the full paragraph group exceeded the finite limit.

Enable `structural_fallback_open_boundary_completion` alongside physical
paragraph completion and its density order. Accept original contiguous atoms
within the same immutable fallback parent, artifact, version and page. Check
line geometry and sentence boundaries. Add at most eight atoms, with at most
24 atoms in the resulting group. A singleton mid-sentence seed may recover its
opening lines. It also needs a physically valid end. When this seed ranks
first, it can use the continuation budget before other optional groups. Other
seeds try this mechanism only when whole-group completion is unavailable.
Existing seed intervals, token and character budgets, authorization and quote
offsets continue to apply. PostgreSQL re-derives the complete ordered member
list from the same published source before accepting a new result.

An earlier alternative gave all detectable fragments priority. It removed a
citation in a previously successful replay. The selected version replayed
18 original Packs exactly with the feature disabled and preserved all 120
historically cited evidence occurrences with it enabled. Six inputs changed.
The Astropy input exchanged four uncited atoms for three relevant source atoms.
The jq correction gained three source atoms. Owned PostgreSQL verified both
affected Packs and rejected reordered completion members. Four real fixed-input
Generation calls recovered three fully answered necessary aspects, from one of
four to four of four, under autonomous development review. No business Final
was created in these Generation comparisons. A real product-family control
with fresh interpretation and retrieval is still due.

Disabling the setting restores the old selection. No migration, new storage,
ranking revision, API change or historical result replacement is required.

## Broader protection check

The 48-round transfer composition exposed a first-ranked singleton whose
complete physical paragraph already fit under the original density order.
Taking the sentence in its place dropped an original citation. When both
closures exist, apply the original density order with the existing capacity
checks first. Keep that selection if it already contains the whole paragraph.
Only retry the bounded sentence path if the paragraph was absent. Reuse the
same ranked seeds and loaded atoms in both calculations. The extra calculation
is limited to this ambiguous first-seed case.
