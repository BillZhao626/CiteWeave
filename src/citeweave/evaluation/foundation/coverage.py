"""Quantified exposed inventory; connected clusters never masquerade as tasks."""

from citeweave.evaluation.foundation.contracts import digest

DIMENSIONS = {
    "single_fact": {"direct", "single_fact"},
    "multi_aspect": {"multi_evidence", "multi_aspect"},
    "multi_document": {"cross_document", "comparison"},
    "multi_hop": {"multi_hop"},
    "entity_version": {"source_attribution", "version"},
    "answerability": {"unanswerable", "boundary"},
    "multi_turn": {"coreference", "correction", "history_pollution", "old_relevant", "noise", "topic_return"},
    "conflict_noise_counterfactual": {
        "conflict",
        "counterfactual",
        "injection",
        "noise",
        "new-but-irrelevant noise",
    },
    "structure": {"localization", "location"},
    "domain_shift": {"domain_shift"},
}


def coverage_report(bundles):
    """Counts from explicit tags only; absent tagging is not proven absence.

    Source-connected components are conservative uncertainty units, not proven
    independent families. They can overlap dimension rows and cannot be summed.
    """
    rows = []
    for bundle in bundles:
        sources = {s.id: s for s in bundle.dataset.sources}
        for task in bundle.dataset.tasks:
            tokens = {"family:" + task.family_id, "task:" + bundle.dataset.id + ":" + task.id}
            tokens.update("task:" + bundle.dataset.id + ":" + parent for parent in task.variant_of)
            tokens.update("group:" + group for group in task.source_groups)
            tokens.update("lineage:" + sources[i].family for i in task.source_ids)
            tokens.update("source:" + i for i in task.source_ids)
            tokens.update("sha:" + sources[i].sha256 for i in task.source_ids)
            tokens.update("correlation:" + k for k in task.correlation_keys)
            rows.append((bundle, task, tokens))
    clusters = []
    for index, (_, _, keys) in enumerate(rows):
        connected = [c for c in clusters if keys & c["keys"]]
        new = {"keys": set(keys), "rows": {index}}
        for c in connected:
            new["keys"].update(c["keys"])
            new["rows"].update(c["rows"])
            clusters.remove(c)
        clusters.append(new)
    output = {}
    for dimension, tags in DIMENSIONS.items():
        indices = {
            n
            for n, (_, task, _) in enumerate(rows)
            if tags & set(task.dimensions) or (dimension == "multi_turn" and task.history_turns > 0)
        }
        selected = [rows[n] for n in sorted(indices)]
        gold = [g for bundle, task, _ in selected for g in bundle.gold if g.task_id == task.id]
        output[dimension] = dict(
            available_views=len(selected),
            declared_families=len({(b.dataset.id, t.family_id) for b, t, _ in selected}),
            source_connected_clusters=sum(bool(c["rows"] & indices) for c in clusters),
            proven_independent_families=None,
            source_ids=sorted({i for _, t, _ in selected for i in t.source_ids}),
            reviewed_gold=sum(g.status in {"HUMAN_REVIEWED", "ADJUDICATED"} for g in gold),
            provisional_gold=sum(g.status == "PROVISIONAL" for g in gold),
            limitations="Explicit tags and source graph only; overlap, missing tags and semantic correlation require Human audit.",
        )
    return dict(
        revision="benchmark-coverage-v1",
        input_digests={
            b.dataset.id: digest(
                {
                    "dataset": b.dataset.model_dump(mode="json"),
                    "gold": [g.model_dump(mode="json") for g in b.gold],
                }
            )
            for b in bundles
        },
        catalogue_views=len(rows),
        source_connected_clusters=len(clusters),
        dimensions=output,
        interpretation="Exposed inventory; no unseen confirmation or population quality conclusion.",
    )
