"""Read-only public legacy adapters. No historical score is a new certification."""

from citeweave.evaluation.dataset import load_dataset
from citeweave.evaluation.dev_dataset import DATASET_ID as DEV_ID
from citeweave.evaluation.dev_dataset import load_dev
from citeweave.evaluation.foundation.contracts import ArtifactRef, Contract, Dataset, Gold, Source, Task
from citeweave.settings import ROOT

_HASHES = {
    "public-standards-v1": "3769061016dc8b6ec0009a03e6510fa0722e437a60f10e5011799f1a32c16476",
    "public-protocols-holdout-v1": "a9347c585d08b833fd891729c8691c669d19c4af0622ce1fc127aa873eb64a03",
    "citeweave-public-telecom-eval-v1": "d133f682dd0724c7479aeb0948e846dd148653061b9e3b9fefaf5eda966582a7",
}


class LegacyBundle(Contract):
    revision: str = "legacy-evaluation-adapter-v1"
    dataset: Dataset
    gold: tuple[Gold, ...]
    # Keep alternatives and exact source ranges intact; product UUID mapping
    # requires a separate verified source/version resolver, never guessed IDs.
    support_payload: dict[str, dict]


def load_legacy(identity: str) -> LegacyBundle:
    if identity not in {*_HASHES, DEV_ID}:
        raise ValueError("legacy_dataset_not_allowlisted")
    if identity == DEV_ID:
        raw, sha = load_dev(ROOT)
        sources = tuple(
            Source(
                id=s.id,
                family=s.family,
                version=str(s.version_id),
                sha256=s.canonical_sha256,
                license="MIT",
                domain="original_synthetic",
                structure="original_text_pdf",
                provenance=s.provenance,
            )
            for s in raw.sources
        )
        tasks = tuple(
            Task(
                id=v.id,
                family_id=v.family,
                split="Development",
                question=v.question,
                source_ids=v.scope,
                source_groups=tuple("dev-source-family:" + s.family for s in raw.sources if s.id in v.scope),
                correlation_keys=("dev-family:" + v.family,),
                dimensions=v.categories,
                history_turns=len(v.prefix),
                difficulty="hard" if v.hard else "unrated",
            )
            for v in raw.views
        )
        gold = tuple(
            Gold(
                id=v.id + "-proposal",
                version="legacy-v3",
                task_id=v.id,
                status="PROVISIONAL",
                answerable=v.outcome == "documentary_answer",
                required_aspects=v.required_aspects,
                reference=v.reference_answer,
                evidence_refs=(v.sha256,),
            )
            for v in raw.views
        )
        support = {
            v.id: {
                "evidence_support": v.model_dump(mode="json")["evidence_support"],
                "required_history": v.model_dump(mode="json")["required_history"],
                "owner_review": raw.owner_review,
            }
            for v in raw.views
        }
        exposure, license, version = "DEVELOPMENT_EXPOSED", "MIT", str(raw.version)
    else:
        raw, sha = load_dataset(identity)
        if sha != _HASHES[identity]:
            raise ValueError("legacy_integrity_mismatch")
        sources = tuple(
            Source(
                id=s["source_id"],
                family=s["source_id"],
                version=s.get("title", s["source_id"]),
                sha256=s["sha256"],
                license=s.get("license_notes", "See THIRD_PARTY_NOTICES; raw redistribution prohibited"),
                domain="public_protocol_standard",
                structure=s.get("rendering", "source_pdf"),
                provenance=s.get("canonical_url", "public source metadata"),
            )
            for s in raw["sources"]
        )
        tasks, gold, support = [], [], {}
        for row in raw["cases"]:
            source_ids = tuple(
                dict.fromkeys(
                    row.get("required_sources")
                    or [g["source_id"] for g in row.get("gold", ())]
                    or [row.get("primary_source")]
                    or [s.id for s in sources]
                )
            )
            # Unanswerable legacy cases may have no Gold source; the full
            # allowlisted source scope is retained rather than inventing evidence.
            if not source_ids or source_ids == (None,):
                source_ids = tuple(s.id for s in sources)
            split = (
                "Regression"
                if identity == "public-protocols-holdout-v1"
                else {
                    "dev": "Development",
                    "test": "Regression",
                    "regression": "Regression",
                    "safety": "Challenge",
                }[row["split"]]
            )
            tasks.append(
                Task(
                    id=row["case_id"],
                    family_id=row["case_id"],
                    split=split,
                    question=row["question"],
                    source_ids=source_ids,
                    source_groups=tuple("legacy-source:" + sid for sid in source_ids),
                    correlation_keys=tuple(
                        row.get("clause_groups") or ["legacy-source:" + sid for sid in source_ids]
                    ),
                    dimensions=(row["question_type"],),
                )
            )
            aspects = tuple(a["aspect_id"] for a in row.get("required_aspects", ()))
            gold.append(
                Gold(
                    id=row["case_id"] + "-proposal",
                    version="legacy-v1",
                    task_id=row["case_id"],
                    status="PROVISIONAL",
                    answerable=row["answerable"],
                    required_aspects=aspects,
                    reference=row["reference_answer"],
                    evidence_refs=(sha,),
                )
            )
            support[row["case_id"]] = {
                k: row[k] for k in ("gold", "support_groups", "required_aspects", "label_origin") if k in row
            }
        tasks, gold = tuple(tasks), tuple(gold)
        exposure, license, version = "PUBLIC", "Per-source notices; raw redistribution prohibited", "1"
    data = Dataset(
        id=identity,
        version=version,
        exposure=exposure,
        license=license,
        provenance="read_only_legacy_adapter; original source hashes retained",
        sources=sources,
        tasks=tasks,
        gold_status="PROVISIONAL",
        legacy=ArtifactRef(id=identity, version=version, sha256=sha),
        limitations=(
            "Exposed diagnostics/regression; not independent confirmation.",
            "Gold proposal is not promoted; separate approved Human Gold receipts must be explicitly bound.",
            "Family metadata is conservative; source correlation prevents unseen-source claims.",
        ),
    )
    return LegacyBundle(dataset=data, gold=gold, support_payload=support)
