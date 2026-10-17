# ADR0062 — Explicit bounded forward evidence windows

Date: 2026-10-17. Status: opt-in development candidate; fresh final effectiveness
not verified. No default activation or release approval.

C1's actual CONNECT Agent requested twelve forward children from an observed
immutable anchor. The existing tool returned agent_context_atom_bound, correctly
preserving its64-atom limit. Later search acquired RST clauses but omitted FIN;
the final answer declared that gap. A source-bound offline check of the same
anchor found96 atoms across the requested window; a two-child continuation has22
atoms and includes the missing FIN clause. This demonstrates an actionable read
window failure, not a final-answer improvement or a new semantic certification.

The opt-in BoundedClosureTools retains the same tools, argument validation,
observed-anchor requirement, authorized version/READY checks and exact quote
validators. A forward read admits a contiguous prefix of whole published children
while keeping the existing64-atom,6000-quote-byte,2048-E5-token and physical-page
bounds. Child quote bytes conservatively count overlaps again. It never clips an
atom, selects by Gold, skips an intervening child or enlarges a hard budget. An
unreadable first child still fails closed. Other scope, identity and ordering
errors retain their existing denial behavior.

The result separately records requested and returned forward children, actual
child IDs, window_limited, boundary_reason and page_filtered. Its schema description
explicitly states the prefix behavior and lack of section completeness. The actual
new tool schema and tool revision are bound into AgentService configuration;
historical/default tool profiles retain their schema and exact behavior. A bounded
partial read is not evidence of a whole source, successful research or a supported
final answer. Existing decisions/tools/request limits and observed-usage locks stay.

Alternatives: raising atom/token limits would increase context pressure; silently
clamping parameters would misstate the request; repeated model/tool retries would
consume decisions without necessity; a fixed two-child cap can unnecessarily omit
valid larger windows. The explicit prefix policy preserves actual requested size
and reports the boundary in one read. A finite real source replay and fresh Agent
execution must validate acquisition and final consumption separately.

Migration impact: no durable schema, business migration, new registry framework,
source offsets, quote modification or default setting. The change is selected by
an explicit tool factory in isolated development. Rollback selects the historical
factory; all prior failed requests, Run states and review rows remain unchanged.

Actual source replay01 restored the fixed eight READY sources and compared both
tool factories using the same scope/search/observed anchor/request. Old result:
ERROR atom_bound. New result: OK,56 full evidence rows, requested12/returned7,
window_limited=true, atom-bound reason, exact FIN clauses included. Unauthorized
version read remained DENIED; source hashes unchanged and owned DB/index cleanup
passed. This replay used pool20/no paragraph expansion for both search observations,
so it isolates the read behavior and does not claim an identical C1 retrieval
trajectory (C1 used pool60). Provider0 and real final consumption NOT_RUN.

The explicit driver agent-profile bounded-v1 selects the new factory; semantic-v1
retains the historical factory. Earlier release manifests named RecoveryClosureTools
while actually choosing its SemanticClosureTools subclass; acquisition and final
validators were identical and the active semantic prompt was correctly recorded.
New manifests name the actual factory, without rewriting earlier receipts.

Fresh develop-04 one-case Agent probe used three completed Provider requests,
two search tools and no read tool, then stopped acquisition early. Runtime was
COMPLETED but FIN/RST mapping remained absent; the new bounded read was NOT_EXERCISED
and final quality is AI_PROVISIONAL PARTIAL/HUMAN_PENDING. This does not validate
the tool's actual final consumption. A separate bounded-v2 factory adds a versioned
question-component acquisition checklist to the existing prompt, with the identical
tool schemas/validators/decision and request budgets. It directs feasible focused
acquisition before early stopping and keeps unavailable private operational facts
as legitimate gaps. No final repair effect is claimed before a fresh real run.
