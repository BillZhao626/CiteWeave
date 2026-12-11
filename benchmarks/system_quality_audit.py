"""Provider-free source re-extraction and explicitly scoped system metrics."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

from benchmarks.memory_study import read, save
from citeweave.document_profiles import document_profile
from citeweave.evidence import Scope
from citeweave.parsing import parse_structural_pdf


def source_audit(rows, corpus):
    blocks, observations = {}, []
    for row in rows:
        if not row["published"]:
            continue
        result = read(Path(row["path"]) / "result.json")["body"]["result"]
        for citation in result.get("citations", []):
            name, span = citation["filename"], citation["span"]
            if Path(name).name != name:
                raise ValueError("source_filename_not_allowlisted")
            if name not in blocks:
                parsed, _, _ = parse_structural_pdf(
                    corpus / name,
                    Scope.model_validate(span["scope"]),
                    document_profile("general-text-pdf-v1"),
                )
                blocks[name] = {b.block_id: b for b in parsed}
            block = blocks[name][span["block_id"]]
            start, end = span["start_offset"], span["end_offset"]
            quote = block.text[start:end]

            def h(value):
                return hashlib.sha256(value.encode("utf8")).hexdigest()

            errors = []
            checks = dict(
                immutable_source=block.source_sha256 == span["source_sha256"],
                canonical_text=h(block.text) == span["canonical_text_sha256"],
                offsets=0 <= start < end <= len(block.text),
                quote=quote == span["quote"] and h(quote) == span["quote_sha256"],
                version=span["scope"]["revision_id"] == citation["document_version_id"],
                normalizer=block.normalizer_revision == span["normalizer_revision"],
                geometry=[b.model_dump(mode="json") for b in block.char_boxes[start:end]] == span["boxes"],
            )
            errors.extend(k for k, ok in checks.items() if not ok)
            observations.append(dict(key=row["key"], label=citation["label"], errors=errors))
    return dict(
        cited_occurrences=len(observations),
        verified=sum(not r["errors"] for r in observations),
        errors=[r for r in observations if r["errors"]],
        semantic_support="NOT_INFERRED_FROM_PHYSICAL_VALIDITY; only named manual audits are available",
        checks="fresh licensed-PDF extraction, source/canonical/quote hashes, offsets, version and all character boxes",
    )


def cohort(rows):
    output = {}
    for arm in sorted({r["arm"] for r in rows}):
        selected = [r for r in rows if r["arm"] == arm]
        output[arm] = dict(
            positions=len(selected),
            parents=len({r["parent_id"] for r in selected}),
            published=sum(r["published"] for r in selected),
            strict_positions=sum(r["strict"] for r in selected),
            strict_parents=sum(
                all(r["strict"] for r in selected if r["parent_id"] == parent)
                for parent in {r["parent_id"] for r in selected}
            ),
            covered=sum(sum(r["assessment"]["covered"]) for r in selected),
            necessary=sum(len(r["required"]) for r in selected),
            material_errors=sum(r["assessment"]["material_error"] for r in selected),
            kinds=dict(Counter(r["kind"] for r in selected)),
            statuses=dict(Counter(r["status"] for r in selected)),
        )
    return output


def retrieval(rows):
    result = {}
    for arm in ("A", "B", "C", "D"):
        selected = [r for r in rows if r["arm"] == arm]
        values = [
            r["retrieval_metrics"][0]
            for r in selected
            if r["retrieval_metrics"] and r["retrieval_metrics"][0]
        ]
        denominator = sum(v["pack"]["necessary_groups"] for v in values)
        stages = {}
        for stage in ("dense", "bm25", "rrf", "bge"):
            if values:
                stages[stage] = dict(
                    macro_recall_at_10=mean(v[stage]["recall_at_10"] for v in values),
                    macro_recall_full=mean(v[stage]["recall_full"] for v in values),
                    mrr=mean(v[stage]["reciprocal_rank"] for v in values),
                    group_unit_ndcg_at_10=mean(
                        v[stage]["group_deduplicated_unit_ndcg_at_10"] for v in values
                    ),
                )
        tokens = [
            v["pack"]["serialized_tokens"] for v in values if v["pack"]["serialized_tokens"] is not None
        ]
        result[arm] = dict(
            scheduled_positions=len(selected),
            actual_retrieval_records=len(values),
            missing_retrieval_records=len(selected) - len(values),
            necessary_groups=denominator,
            pack_covered=sum(sum(v["pack"]["covered"]) for v in values),
            median_pack_proxy_tokens=median(tokens) if tokens else None,
            stages=stages,
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    metrics = read(args.metrics)
    rows = metrics["rows"]
    focal = [r for r in rows if r["cohort"] in {"historical", "confirmation"}]
    result = dict(
        scoring="Frozen necessary aspects, contextual application required; implementing assistant, masked identities only, not independent",
        denominators="11 primary parents, one correlated live parent per arm, three lifecycle parents; R2 is a separate cohort",
        cohorts={
            name: cohort([r for r in rows if r["cohort"] == name])
            for name in sorted({r["cohort"] for r in rows})
        },
        retrieval=retrieval(focal),
        citation_identity=source_audit(rows, args.corpus),
        primary_pairs=dict(
            wins=sum(p["strict_direction"] > 0 for p in metrics["pairs"]),
            ties=sum(p["strict_direction"] == 0 for p in metrics["pairs"]),
            losses=sum(p["strict_direction"] < 0 for p in metrics["pairs"]),
            both_published=sum(p["both_published"] for p in metrics["pairs"]),
        ),
    )
    save(args.out, result)
    print(json.dumps({k: v for k, v in result.items() if k in {"primary_pairs", "citation_identity"}}))


if __name__ == "__main__":
    main()
