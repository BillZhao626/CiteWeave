# ADR0051 — Local bounded prerelease, exact critical CI and opt-in baseline

2026-10-12. Accepted for authorized local engineering. PRODUCT_SCOPE_APPROVED;
RELEASE_NOT_AUTHORIZED. Owner explicitly accepts Candidate B; no Human answer
labels, new paid grant, default activation or production migration follows.

Use Python PEP440 `0.3.0rc1` and equivalent SemVer/API/UI `0.3.0-rc.1`.
`release.py` provides backend/display identities; the frontend reads package.json.
Version guards accept only these exact mappings and retain rejection of active
final/obsolete-alpha claims. Last published version remains0.2.0; historical
reports and packages are immutable. Alternative: keep all packages0.2.0 with
an external manifest, rejected because local candidate binary identity is ambiguous.

Freeze the492 integration nodes from338fa40, explicitly select392 critical nodes
in a pytest plugin and fail on missing/extra/skipped critical tests. Preserve97
historical NOT_RUN and3 noncritical PASS. New UUID-labelled disposable PG/Qdrant/
Redis and explicit loopback admin configure owned UUID/OID/marker tests. Never
derive a business DSN. Use generated ignored credentials, unique receipt roots,
exact service ownership and inventory restoration. CI is explicit local/manual
GPU-host execution; remote results remainREMOTE_NOT_VERIFIED. Existing ordinary
offline CI continues. Tests use synthetic Provider; socket guard denies external
network during actual tests. Logs/JUnit and source/environment identities persist.

Performance instrumentation is off by default via ContextVar, enabled only by a
local evaluation context referencing the existing in-memory Trace sink. Atom read,
fetch/JSON/ORM decode, Pydantic geometry and exact-span validation are separately
timed; checkout/SQL events are attached and detached within that context. No
second ledger/schema/exporter. All original validation, ranking, offsets and
deadlines remain intact. Fixed warmup/serial/concurrency2 workload stores every
attempt including failures; original paid USGS cause remains unproved. Alternative:
full OTel rollout or speculative timeout increase is deferred to measured needs.

Migration impact: none; head0015 and its downgrade refusal unchanged. Recovery
uses proven owned backups/fix-forward, not deletion of Agent audit data. Observed
hotspots do not authorize semantic changes or implementation optimization before
a fixed, falsifiable candidate comparison. Review Lite includes exact six slots
and actual texts/contexts/Trace, omitting bulky ancillary diagnostics with hashes
to the original full package; it cannot replace missing Human/Judge assessment.
