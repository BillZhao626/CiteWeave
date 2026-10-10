"""Exposure and connected-family checks; no discovery/opening of sealed material."""

from typing import Literal

from pydantic import Field

from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Dataset, Split, digest


class OpeningApproval(Contract):
    id: str
    dataset: ArtifactRef
    candidate_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    owner_record: ArtifactRef
    decision: Literal["APPROVE_OPEN"]


class Leakage(Contract):
    left_dataset: str
    left_task: str
    right_dataset: str
    right_task: str
    kind: Literal["family", "source_group", "source_identity", "correlation_key", "variant"]
    keys: tuple[str, ...]
    blocks_independence: bool


def check_leakage(datasets: tuple[Dataset, ...]) -> tuple[Leakage, ...]:
    """Direct edges include source lineage across versions and declared variants.

    Closure is implicit: every independent split must have no cross-boundary edge.
    It cannot detect undeclared semantic similarity; metadata needs owner review.
    Exposed regression overlap is reported without claiming independent sampling.
    """
    datasets = tuple(Dataset.model_validate(d.model_dump(mode="json")) for d in datasets)
    rows = [(data.id, task) for data in datasets for task in data.tasks]
    inventories = {d.id: {s.id: s for s in d.sources} for d in datasets}

    def lineage(dataset_id, task):
        sources = inventories[dataset_id]
        return {
            key
            for sid in task.source_ids
            if sid in sources
            for key in (
                "source:" + sid,
                "family:" + sources[sid].family,
                "sha256:" + sources[sid].sha256,
            )
        }

    if len({data.id for data in datasets}) != len(datasets):
        raise ValueError("duplicate_dataset_identity")
    findings = []
    for i, (left_id, left) in enumerate(rows):
        for right_id, right in rows[i + 1 :]:
            if left_id == right_id and left.split == right.split:
                continue
            independent = "SealedConfirmation" in (left.split, right.split)
            pairs = {
                "family": {left.family_id} & {right.family_id},
                "source_group": set(left.source_groups) & set(right.source_groups),
                "source_identity": lineage(left_id, left) & lineage(right_id, right),
                "correlation_key": set(left.correlation_keys) & set(right.correlation_keys),
                "variant": ({left.id} & set(right.variant_of)) | ({right.id} & set(left.variant_of)),
            }
            for kind, keys in pairs.items():
                if keys:
                    findings.append(
                        Leakage(
                            left_dataset=left_id,
                            left_task=left.id,
                            right_dataset=right_id,
                            right_task=right.id,
                            kind=kind,
                            keys=tuple(sorted(keys)),
                            blocks_independence=independent,
                        )
                    )
    return tuple(findings)


def require_use(
    data: Dataset,
    split: Split,
    *,
    approval: OpeningApproval | None = None,
    candidate_sha256=None,
    executable=False,
    related_datasets: tuple[Dataset, ...] = (),
):
    # Validate nested objects even if an external caller used model_copy.
    data = Dataset.model_validate(data.model_dump(mode="json"))
    selected = tuple(t for t in data.tasks if t.split == split)
    if not selected:
        raise ValueError("split_unavailable")
    if split == "SealedConfirmation":
        if data.exposure != "OWNER_SEALED":
            raise ValueError("exposed_confirmation")
        if approval is None:
            raise ValueError("owner_opening_required")
        approval = OpeningApproval.model_validate(approval.model_dump(mode="json"))
        if (
            approval.dataset.id != data.id
            or approval.dataset.version != data.version
            or approval.dataset.sha256 != digest(data)
            or approval.candidate_sha256 != candidate_sha256
        ):
            raise ValueError("owner_opening_binding_mismatch")
    elif data.exposure == "OWNER_SEALED":
        raise ValueError("sealed_material_not_visible")
    if executable and any(t.kind == "AGENT" for t in selected):
        raise ValueError("agent_runtime_unavailable")
    if (executable or split == "SealedConfirmation") and (
        not data.sources or any(not set(t.source_ids) <= {s.id for s in data.sources} for t in selected)
    ):
        raise ValueError("source_inventory_required")
    if split == "SealedConfirmation" and any(
        f.blocks_independence for f in check_leakage((data, *related_datasets))
    ):
        raise ValueError("confirmation_split_leakage")
    return selected
