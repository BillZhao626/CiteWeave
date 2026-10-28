# ADR 0117: explicit local PDF policy and saved citation interaction

Status: integrated locally; saved RFC Run browser interactions verified.

## Context and decision

Local-only Office import already has an immutable processing policy. Reusing a
PDF profile that allows external source bodies would misrepresent permission.
Add `local-review-pdf-v1`, with the existing general structural PDF parser and
all its existing bounds, an explicit PDF MIME type, `provider_outbound=false`
and a frozen local source policy. License text or a filename cannot authorize
export. Query, conversation and Agent source guards remain mandatory.

Use the already verified private upload/citation candidates rather than rebuild
the interface. A local-review-only PDF upload explicitly selects that profile;
other PDF and native Office profiles keep their existing behavior. Changing the
license resets the selected profile. Generate OpenAPI/types from the API schema.
No schema migration is needed, and existing immutable versions are unchanged.

Within the existing Evaluation Workspace, positive ASCII citation labels open
only the unique evidence saved in the selected Run. Preserve answer text, exact
quotes, immutable version/offset/hash identity and missing outcomes. Missing or
duplicate labels have no guessed target. Changing Run clears the old selection;
opening and returning restore keyboard focus. Put debug identities under a
disclosure. The saved-quote panel does not claim to open an archived full source
document or establish semantic support. Existing live product document viewers
remain the path for authorized original-source access.

## Alternatives, validation and limitations

Changing all PDF profiles would alter existing contracts. Relabeling sources as
licensed or editing a stored version policy would invent permission. Reimporting
already READY sources is unnecessary. Expanding the Evaluation Core or building
a second dashboard is unnecessary.

Private candidates had authored component controls, actual local synthetic
HTTP/SQL/index checks, and an earlier real browser check of saved citation
interaction. Those receipts remain historical. Recheck the merged source with
backend/frontend/contract gates and current service checks; do not use those
checks as answer-quality results. Browser access became available during the
merged acceptance. A real authenticated browser verified saved four-task version
comparison, current-Run E9/E71 quotes, keyboard return focus, clearing an old
selection on Run change, missing finals, expanded actual Agent draft and Human
MISSING. The first 360px run exposed a task-list grid minimum-width overflow;
bounded grid tracks/item minima fixed it. Actual 360px quote/long-identity view
then had equal 350px client/scroll widths; desktop had equal 1270px widths and
zero console errors. Seven final-build screenshots are private receipts. This
is not a new model E2E, local-PDF upload or complete original-source viewer test.

This profile does not fix unsupported glyph mappings. The three actual failed
TS 38.212 PDFs remain UNSUPPORTED/KNOWN_LIMITATION; the same-version official
Word has a separate READY receipt. No new external transmission permission,
3GPP final answer, Human Gold or release approval is implied.
