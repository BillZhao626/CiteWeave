# ADR 0298 · Keep an authored clause together across questions

Local candidate, limited to the document reader. Extends ADR 0297.

## Problem

The first reader found a block with the requested quantity yet offered a string of nouns. A later question about a direction could land on unrelated mentions. A topic return after a different document set searched the words of the command. Short translations also attached a future decision to the wrong actor. A page hit, a complete list and a correct interpretation are different observations.

## Decision

* Keep topic selection, temporary filters and actual business memory distinct. A return rechecks earlier turns from this workspace, KB and thread in reverse order. Use exact version-set equality for return and stop at any later overlapping clear. An explicit change replaces the focus. Only an overlapping scope can carry a topic across adjacent turns. Never dispatch a request to change an account setting from this reader.
* Read authored list markers only from the authenticated Word main part already covered by the imported package. Restore the lead, its list and directly qualified clauses. Stop at gaps, a new declaration, section or table. Do not turn an incomplete expression into a finding. Independent refinements must occur in a single item. A separate check binds all cited blocks and every member span back to the durable source version.
* Keep a small, process-local projection cache for repeated reads. Revalidate active bindings and original DOCX and canonical blobs. A change to the tree's row membership or tuple versions requires reconstruction. Never cache permission decisions. Each returned quotation still resolves every stored span.
* Optional local interpretation is a separate operator action. The main process never starts an LLM. The operator verifies model identity and local scope, supplies the exact serialized request and complete response, and reopens the original reading. Rebuild the expected input on this fresh authorized result. Validate stage, field set, quantities, modality, conditions, direction and the source's voice. For a mixed requirement with an explicit restatement, translate each original side separately. Preserve both, including any later qualification. This screen cannot certify entailment. A failed interpretation is excluded.
* Store only checked interpretations and receipt digests in PostgreSQL. Match the exact tenant, KB, immutable version, kind, role, ordered group including evidence identities, and qualification list. Label renumbering does not matter. Reassess on new use. Never alter the earlier reading or replace a different note at a used key. The UI marks notes, exposes identities and allows inspection of contiguous source text.
* A successful POST supplies the sidebar and thread head while the browser revalidates history. A late replay cannot displace a newer known head. The database remains the final arbiter of concurrent writers.

## Alternatives and limitations

Per-question translation repeats work and would require persistent generation rights. Copying a previous answer can leak a condition to the wrong source. A bigger top-k does not enforce group identity or modality. Reuse requires an exact group, so legitimate paraphrases, unsupported file structures and later versions can have no translation. Extraction remains available without a model. An operator-supplied hash is provenance, not a cryptographic statement of who ran a model.

## Deployment

Alembic 0025 is additive. It has no effect on conversations, Qdrant, evidence offsets or acceptance. Reading notes default off. Disabling them only affects new reads. Already committed entries remain auditable under their original identities and current access checks. Run the previous application against the additive schema for rollback. A downgrade refuses to drop a populated table. Keep raw files, weights, provider payloads and demonstration databases private.
