# ADR0052 — Exposed Dataset preparation and receipt-bound Human review

Date: 2026-10-15. Status: implemented for offline preparation, pending actual Human Gold.

The recovery task needs to combine several visible legacy formats, author new cases,
check evidence and deliver editable review batches. Core Task/Gold, historical experiments,
protected datasets and product execution semantics remain authoritative and unchanged.

We add a file preparation contract in the existing evaluation foundation. A PreparedCase
wraps Core Task/Gold with full prefix input, source locators, required-aspect reasons,
alternatives, refusal boundaries, fixture/tool expectations, exposure and lineage. Every
new projection has its own dataset/case version and hash. Original IDs are retained as
lineage; original bytes, scores and split assignments are preserved. Source materials
bind fixed raw hashes, literal text snapshots and declared archived canonical identities.
FILE_ONLY and historical binding replay never establish current PostgreSQL READY authority.

The preparation adapter produces the existing Core Dataset, Gold and NOT_RUN
EvaluationInput contracts. It neither dispatches a provider nor extends the product's
allowlisted evaluation endpoint. New real execution still requires explicit READY scope
bindings and the existing runner/runtime admission. Engineering and synthetic cases are
reported separately from real-document semantic questions.

All preparation content is development exposed. Safety maps to Core Challenge; an exposed
TestCandidate maps to Diagnostic and cannot enter independent confirmation. The loader
checks a custody sidecar before reading dataset content; development and parameter-search
entry points do not call the old Holdout loader. Reserved independent Test capacity has no
content. Family, source, evidence overlap and near-question screening are reported, not
presented as a semantic deduplication oracle or independent sampling certificate.

Human imports bind dataset/case hashes and preserve exact supplied metadata. APPROVE needs
an explicit HUMAN declaration, reviewer identity, timezone-bearing time, complete checks,
and actual attestation bytes matching their hash. Missing metadata stays absent for
non-approval decisions. Immutable event files and archived attestation bytes make repeated
imports idempotent; changed decisions explicitly supersede the same reviewer's previous
event. Conflicting reviewers do not produce an approved collection. REVISE retains proposed
text/aspects without overwriting Gold. A new reviewed Gold is a separate Core artifact.
These are development Human declarations, not proof of reviewer authenticity, independence,
E4's two-reviewer certification or scientific quality. The Owner still verifies identity.

Engineering controls export separately with zero Provider authority and explicit triggers,
expected states and existing test references. The future model-input export uses a whitelist:
no Gold, required aspects, reference answers or legacy seed selectors are inserted into the
initial model input. Full fixture seed metadata remains available separately for controlled
setup and review. Direct translation is governed by its task/no-tool constraint and does
not acquire a fabricated documentary support group.

The review exporter derives HTML, full readable Markdown, JSON, blank forms, manifests and
portable ZIP from one dataset. Planned inputs and Gold are explicitly distinguished from
actual execution: all new outputs/contexts/tool traces are absent/NOT_RUN. ZIP membership,
file byte hashes, HTML/JSON identity and relative links are verified. The archive digest is
stored beside the ZIP to avoid circular self hashing. Raw material and generated review
packs remain Git ignored; source code, original authoring fixtures and documentation are
the only intended tracked deliverables in this task.

Alternatives: changing production tables/API was rejected because no durable product
schema change is needed. Replacing Core was rejected because its contracts already serve
the preparation inputs. Calling the existing E4 approval workflow for every legacy shape
would silently change that workflow's formal reviewer policy; the new development importer
instead exports compatible Gold with explicit scope. Counting every historical turn or
related variation as an independent problem was rejected; review views, task families,
conversation inputs, Agent tasks and engineering cases have separate denominators.

Migration impact: none. No Alembic change, business database writes, indexing, prompt/ranking
change, provider call, default activation or remote publication. Future schema/rubric/source
or Gold changes require new versions and review receipts; historical artifacts stay frozen.
