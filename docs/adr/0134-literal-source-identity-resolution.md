# ADR 0134: Typed literal source-identity resolution

Status: Accepted for opt-in Development; real product quality pending.

The actual RAN1 generation inputs contain the correct body Title, registered
metadata and BODY/HEADER mapping, yet8B/4B/14B controls confuse those namespaces.
The failure is not truncation. More prompting or a larger output cap does not
make authoritative document identity a suitable free-text guessing task.

An explicit RuntimePolicy may enable a finite literal lookup. It applies only to
one registered MEETING_RECORD, a unique complete `Title:` paragraph among the
first16 direct Word body paragraphs, and a title in the declared report/meeting/
version form. Typed facts carry the actual immutable version/evidence ID, BODY
part, quote SHA and exact literal offsets. Header/footer, filenames, clipped
paragraphs, ambiguous sources/titles, missing registration and unsupported title
formats do not supply inferred values. No meeting number/version/case/Gold value
is stored in the implementation.

The query recognizer admits only explicit body-identity requests and an optional
question about whether registration alone proves technical adoption. Mixed
calculations, mechanism requests, header comparisons and unrecognized clauses
remain on the existing generative route. Registration is presented as captured
metadata; its label/status does not become the body report version or evidence
of technical consensus. The answer does not decide a proposal's actual adoption.

Facts enter the actual measured generation wire before dispatch. A completed
model proposal is retained unchanged as Native Candidate. Existing Candidate
Validation may render the admitted identity lookup as a separate auditable
correction, including the full typed fact/registration proof and before/after
hashes. It validates the rendered citations, and save/read both reconstruct the
correction from actual bound citations and current immutable PG registration,
not from the caller's proof copy. Publisher, owner fencing, source revalidation
and READY checks remain in force. This is an application fact lookup, not model
reasoning improvement or general Claim Support certification.

Default policies/manifests remain off. Historical assessments without this
correction replay their old checks and text exactly; there is no backfill. No
durable columns change: the existing immutable correction/check payload stores
the proof. Alternatives: model-only identity guessing (repeatedly disproven),
arbitrary prose replacement (rejected), or a separate answer platform (rejected).

For the existing thinking local server, an explicit `text_non_thinking` manifest
option compiles `chat_template_kwargs={enable_thinking:false}` into Normal text
requests before measurement/hash/admission. The actual local apply-template probe
verified this closes the thinking prefix; the full kwargs are included in the
tokenizer template input. Agent requests keep their separately declared mode.
This prevents local streamed reasoning from being treated as Normal answer text;
it is a transport contract correction, not a new semantic model comparison.

Actual first product Run f388d028 completed its14B interpretation with
topic_relation=return despite empty accepted history, so no generation occurred.
For the already recognized identity lookup only, a first/headless request scoped
to one READY native meeting record now uses the existing server-declared
InterpretationDraft/use-original seam. It performs no model routing call and
preserves the exact question/scope. Deictic, mixed and accepted-history requests
stay on the existing route. This removes an unnecessary guessing dependency;
it does not repair or reauthorize the completed bad interpretation.
