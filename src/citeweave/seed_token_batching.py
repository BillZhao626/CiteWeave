"""Opt-in exact-text count prefetch; only verified counts can create a Pack."""

from collections import OrderedDict
from copy import copy

from citeweave.evidence_selection import select_evidence
from citeweave.trace import stage

MAX_TEXTS = 128
MAX_BYTES = 512 * 1024


class _PlanningStopped(Exception):
    """Stop the optimistic exploration before the final count / Pack constructor."""


def select_seed_batched(ordered, candidates, children, repository, tokenizer, **options):
    if options.get("parent_expansion") is not False or options.get("seed_atoms") is None:
        raise ValueError("seed_batch_requires_complete_seed_only_material")
    if len(ordered) > 60 or len(children) > 60 or len(candidates) > 60:
        raise ValueError("seed_batch_candidate_bound")
    planned = {}
    planned_bytes = 0

    class Planner:
        def count(self, texts):
            nonlocal planned_bytes
            # Seed fits always count [serialized Pack, original seed text]. The
            # one-text call is finalization: this pass must never reach it.
            if len(texts) == 1:
                raise _PlanningStopped()
            if len(texts) != 2:
                raise ValueError("seed_batch_unexpected_planning_probe")
            for text in texts:
                if text not in planned:
                    size = len(text.encode("utf8"))
                    if len(planned) == MAX_TEXTS or planned_bytes + size > MAX_BYTES:
                        raise ValueError("seed_batch_planning_bound")
                    planned[text] = None
                    planned_bytes += size
            # Private optimistic branch exploration, never a tokenizer receipt.
            # It unconditionally stops before creating any EvidencePack.
            return [{"bge": 0} for _ in texts]

    with stage("seed_token_batching", revision="verified-exact-text-prefetch-v1") as observation:
        try:
            select_evidence(
                ordered,
                {key: copy(value) for key, value in candidates.items()},
                children,
                repository,
                Planner(),
                **options,
            )
        except _PlanningStopped:
            pass
        else:
            raise ValueError("seed_batch_planning_reached_pack")
        observation.update(planned_texts=len(planned), planned_utf8_bytes=planned_bytes)
        cache = OrderedDict()
        cache_bytes = 0
        actual_texts = 0
        cache_hits = 0

        def acquire(texts):
            nonlocal cache_bytes, actual_texts
            if not texts:
                return {}
            actual_texts += len(texts)
            rows = tokenizer.count(texts)
            if (
                not isinstance(rows, list)
                or len(rows) != len(texts)
                or any(
                    not isinstance(value, dict) or type(value.get("bge")) is not int or value["bge"] < 0
                    for value in rows
                )
            ):
                raise ValueError("seed_batch_verified_counts_required")
            fresh = {}
            for text, value in zip(texts, rows, strict=True):
                fresh[text] = dict(value)
                size = len(text.encode("utf8"))
                if size > MAX_BYTES:
                    continue
                if text in cache:
                    cache_bytes -= len(text.encode("utf8"))
                    del cache[text]
                while cache and (len(cache) == MAX_TEXTS or cache_bytes + size > MAX_BYTES):
                    old, _ = cache.popitem(last=False)
                    cache_bytes -= len(old.encode("utf8"))
                cache[text] = dict(value)
                cache_bytes += size
            return fresh

        acquire(list(planned))

        class VerifiedCache:
            def count(self, texts):
                nonlocal cache_hits
                # A real rejection can change the explored prefix. Never reuse
                # a different prefix's count; acquire the exact missing texts.
                existing = {text: dict(cache[text]) for text in texts if text in cache}
                cache_hits += sum(text in cache for text in texts)
                for text in existing:
                    cache.move_to_end(text)
                fresh = acquire(list(dict.fromkeys(text for text in texts if text not in existing)))
                values = {**existing, **fresh}
                return [dict(values[text]) for text in texts]

        try:
            return select_evidence(ordered, candidates, children, repository, VerifiedCache(), **options)
        finally:
            observation.update(
                actual_counted_texts=actual_texts,
                exact_cache_hits=cache_hits,
                cached_texts=len(cache),
                cached_utf8_bytes=cache_bytes,
                planning_authority="NONE; stopped before Pack construction",
            )
