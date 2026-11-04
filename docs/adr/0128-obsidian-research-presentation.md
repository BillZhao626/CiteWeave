# ADR 0128 — Obsidian Research presentation boundary

Status: accepted for the independent frontend candidate; integration and release remain separate.

The existing frontend combines several generations of forest palette overrides, exposes implementation navigation alongside research actions, and renders saved answer Markdown as literal text. This makes long technical answers and their evidence harder to read.

Use one semantic Dark/Light token system and a research navigation hierarchy. `/` becomes the research entry; the existing library remains at `/library`, and existing knowledge-base, run, source and evaluation URLs remain valid. Developer functions move into an expandable navigation group. No API request or workflow semantics change.

Saved accepted answers use a lazy Markdown/GFM/math renderer. Raw HTML is disabled, math trust is disabled and expansion is bounded. Images become explicit links instead of automatic external requests. The exact original answer remains available on demand. Only uniquely bound existing citation labels become controls; code and formula syntax remain distinct. Stable renderer identities preserve citation focus when evidence opens and closes. Evidence is a non-modal complementary reader with Escape and trigger-focus restoration, including on narrow screens.

Quality summaries consume existing API data. Main RFC task identity and original archive denominators remain distinct, missing assessment values never become zero, partial experiments remain partial, and citation legality does not become formal Claim Support. The last comparison supplied by the archive is the initial comparison selection, with its baseline selected for the initial scorecard; this is not an assertion of a new current-model score. Actual saved tool events are presented as recorded activity, with full input/result disclosure.

Alternatives considered: a palette-only overlay would leave the reading and navigation problems; replacing the application framework or adopting a complete chat UI stack would add unnecessary dependencies and integration risk; implementing a custom math parser would create scientific rendering risk. The selected renderer dependencies are lazy and retain their upstream notices. Existing React Router, Query, controls, immutable source readers and domain adapters remain in place.

Migration impact: no schema migration, durable state change, provider authorization, source-permission change or backend contract change. Theme preference is local browser storage (`cw-theme`), with a safe in-memory fallback. The UI branch is reviewed and integrated by mainline A. Real saved-data browser inspection does not certify model quality, Human assessment, independent Test or release readiness.
