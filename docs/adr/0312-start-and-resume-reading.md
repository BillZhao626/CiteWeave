# 0312 Start a local reading without a pre-existing library

A new workspace used to present a question box that could not proceed without an existing library. The local comparison example was accessible only inside an existing reading. A generic “research records” link also opened model conversations, which have different storage and authorization.

## Decision

Provide an explicit local library action, a cancelable sample preview and a resume link scoped to the selected library. Keep the model conversation form separate. Transfer new conversation drafts through navigation state for the matching library. Continue accepting old question links. A browser can persist history state, so this is a reduction in URL disclosure, not a secrecy boundary.

Opening the preview fetches the two project-authored fictional examples and checks their digests in memory. Only confirmation calls the existing workspace-scoped idempotent create command with a fixed key and payload. Look up the returned library by ID, never by display name. Reuse an existing local version by filename and digest; otherwise the normal upload command uses a deterministic profile-and-digest key within that library. Only the two selected READY versions are offered for the new trial. Refreshes resolve saved readings from the server. Neither navigation state nor example text can submit a reading.

## Alternatives and recovery

Preloading an example on login would write data without an explicit choice. Uploading to the first library would mix sample data with personal files. A separate demo server would skip ingestion, permissions, readiness and citation checks. The regular paths keep those controls. An acknowledged library may survive a failed transfer. Confirming again resolves the same library and can resume missing uploads. Terminal failures remain visible and require manual recovery through document management. An ambiguous create response for a personal library keeps the original key for an unchanged name in the same form.

No schema migration, new credential, automatic model use or permission change. The classic workspace and direct reading links remain valid. Removing the home entry leaves user imports and recorded readings intact.
