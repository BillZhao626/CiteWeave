"""Explicit historical product receipts -> existing Evaluation Core read projections.

No model calls, directory serving, historical rewrites, or inferred Human labels.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from citeweave.evaluation.foundation.contracts import ArtifactRef, Gold, Score, Task, digest
from citeweave.evaluation.foundation.core import (
    Environment,
    EvaluationInput,
    MetricDefinition,
    regrade,
    rule_score,
)
from citeweave.evaluation.foundation.e2_scoring import artifact_ref


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def byte_hash(value):
    return hashlib.sha256(value).hexdigest()


def registered_model_identity(manifest):
    """Include pinned local retrieval models; a provider alias alone is insufficient."""
    models = manifest.get("models")
    alias = manifest.get("served_model_alias")
    if not alias or not models:
        raise ValueError("quality_model_identity_missing")
    return alias + "; pinned-retrieval-models-sha256=" + digest(models)


class ArchiveReader:
    """Read explicitly selected files, retaining byte provenance and refusing links."""

    def __init__(self, root):
        self.root = Path(root).absolute()
        self.hashes = {}

    def read(self, relative):
        path = self.root / str(relative).replace("\\", "/")
        if not path.resolve().is_relative_to(self.root.resolve()) or any(
            p.is_symlink() or p.is_junction() for p in (path, *path.parents)
        ):
            raise ValueError("quality_archive_unsafe_path")
        if not path.is_file() or path.stat().st_size > 64_000_000:
            raise ValueError("quality_archive_file_unavailable")
        payload = path.read_bytes()
        name, sha = path.relative_to(self.root).as_posix(), byte_hash(payload)
        if name in self.hashes and self.hashes[name] != sha:
            raise ValueError("quality_archive_changed_during_projection")
        self.hashes[name] = sha
        return json.loads(payload)

    def verify_unchanged(self):
        for name in tuple(self.hashes):
            self.read(name)

    def ref(self, relative, value):
        return ArtifactRef(
            id=str(relative).replace("\\", "/"),
            version=value.get("revision", "1"),
            sha256=self.hashes[str(relative).replace("\\", "/")],
        )


def actual_output(raw, assessed):
    """An absent final stays absent, even when earlier turns have usable answers."""
    value = raw.get("actual_answer")
    if assessed.get("has_final_answer", True) is False:
        if value is not None:
            raise ValueError("quality_unavailable_final_has_actual_output")
        return None
    text = value.get("text") if isinstance(value, dict) else value
    if isinstance(value, dict) and (value.get("answer") or {}).get("text", text) != text:
        raise ValueError("quality_assessment_actual_answer_mismatch")
    expected = assessed.get("actual_answer")
    if text is None or expected != text:
        raise ValueError("quality_assessment_actual_answer_mismatch")
    return text


def evidence_rows(raw):
    value = raw.get("actual_answer")
    citations = (
        (value.get("answer") or {}).get("citations", [])
        if isinstance(value, dict)
        else (raw.get("view") or {}).get("citations", [])
    )
    result = []
    for citation in citations:
        span = citation["span"]
        identity = json.dumps(
            [
                span["scope"],
                span["source_sha256"],
                span["block_id"],
                span["normalizer_revision"],
                span["canonical_text_sha256"],
                span["start_offset"],
                span["end_offset"],
            ],
            sort_keys=True,
            ensure_ascii=False,
        )
        if (
            span["quote_sha256"] != byte_hash(span["quote"].encode("utf8"))
            or span["end_offset"] - span["start_offset"] != len(span["quote"])
            or span["id"] != citation["evidence_id"]
            or span["scope"]["revision_id"] != citation["document_version_id"]
            or str(uuid5(NAMESPACE_URL, identity)) != span["id"]
        ):
            raise ValueError("quality_original_citation_identity_mismatch")
        result.append(
            dict(
                label=citation["label"],
                evidence_id=citation["evidence_id"],
                document_version_id=citation["document_version_id"],
                source_version=citation["document_version_id"],
                filename=citation["filename"],
                block_id=span["block_id"],
                start=span["start_offset"],
                end=span["end_offset"],
                quote=span["quote"],
                sha256=byte_hash(span["quote"].encode("utf8")),
            )
        )
    return result


def actual_materials(raw, reader, record):
    """Keep exact selected input/context/trace payloads, excluding provider response bodies."""
    traces, contexts, inputs = [], [], []

    def trace(stage, payload):
        text = json_text(payload)
        traces.append(dict(stage=stage, payload_json=text, sha256=byte_hash(text.encode("utf8"))))

    model_input = raw["input"]["model_input"]
    inputs.append(dict(stage="registered_product_input", value=model_input))
    for index, turn in enumerate(raw.get("turns", [])):
        readback = turn.get("readback") or {}
        inputs.append(dict(stage=f"turn-{index + 1}", value=(readback.get("turn") or {}).get("request")))
        result = (readback.get("accepted") or {}).get("result")
        if result:
            contexts.append(dict(stage=f"turn-{index + 1}", run_id=turn.get("run_id"), actual_result=result))
        for key in ("component_traces", "navigation_traces", "context_budget"):
            if turn.get(key) is not None:
                trace(f"turn-{index + 1}/{key}", turn[key])
        for key in ("operational", "reliability_events"):
            if readback.get(key) is not None:
                trace(f"turn-{index + 1}/{key}", readback[key])
    value = raw.get("actual_answer")
    if isinstance(value, dict):
        pack = value.get("evidence_pack")
        if pack:
            # prompt_json is the saved actual Generation Context, including its exact string.
            contexts.append(dict(stage="final_generation", evidence_pack=pack))
        if value.get("trace") is not None:
            trace("final_interpretation", value["trace"])
    view = raw.get("view") or {}
    if view:
        inputs.append(dict(stage="agent_product_request", value=view["request"]))
        for index, event in enumerate(view["trace"]):
            kind = event["kind"]
            # Raw provider response/error bodies remain in the private original, never served.
            if kind == "model_response":
                trace(
                    f"agent-{index}/{kind}",
                    {
                        k: v
                        for k, v in event.items()
                        if k in {"kind", "step", "provider_phase_id", "response_sha256"}
                    },
                )
                continue
            trace(f"agent-{index}/{kind}", event)
            if kind == "model_request":
                inputs.append(dict(stage=f"agent-model-request-{index}", value=event["body"]))
            if kind == "evidence_working_set" and event.get("final_phase"):
                contexts.append(dict(stage="agent_final_working_set", value=event["projection"]))
    # Exact RAG request payloads are explicit files in this one known case directory.
    directory = Path(str(record).replace("\\", "/")).parent
    for path in sorted((reader.root / directory).glob("request-*.json")):
        body = reader.read(path.relative_to(reader.root).as_posix())
        inputs.append(dict(stage=path.name, value=body))
    return json_text(inputs), json_text(contexts), traces


def core_projection(task_data, gold_data, raw, output, *, batch_id, task_id, record_ref):
    """Reuse Core regrade. Only terminal legality is measured; semantics remain missing."""
    task, gold = Task.model_validate(task_data), Gold.model_validate(gold_data)
    legal = raw["status"] in {"ACCEPTED", "COMPLETED"} and output is not None
    runtime = "ACCEPTED" if legal else "UNKNOWN" if raw["status"] in {"BLOCKED", "UNKNOWN"} else "FAILED"
    implementation_sha = byte_hash(Path(__file__).read_bytes())
    implementation_version = "quality-archive-v1-" + implementation_sha[:16]
    definitions = tuple(
        MetricDefinition(
            id=name,
            version=implementation_version,
            layer=layer,
            unit="ratio",
            denominator=denominator,
            applicability="BOTH",
            direction="higher",
            evidence_level=level,
            implementation_sha256=implementation_sha,
        )
        for name, layer, level, denominator in (
            (
                "quality_terminal_legal",
                "R5",
                "RULE",
                "One original planned complete task, including blocked tasks",
            ),
            (
                "task_success",
                "R1",
                "SEMANTIC",
                "One original planned complete task; formal Human labels missing",
            ),
            (
                "necessary_aspect_completeness",
                "R2",
                "SEMANTIC",
                "All frozen necessary aspects; missing Human retained",
            ),
            (
                "claim_evidence_support",
                "R3",
                "SEMANTIC",
                "Atomic Human claim census not available; denominator missing",
            ),
        )
    )
    rubric = ArtifactRef(
        id="quality-archive-formal-rubric",
        version=implementation_version,
        sha256=digest([artifact_ref(x).model_dump(mode="json") for x in definitions]),
    )
    observation = EvaluationInput(
        task=task,
        execution=record_ref,
        execution_status=runtime,
        environment=Environment(
            id=batch_id,
            version="1",
            kind=task.kind,
            scope=task.source_ids,
            execution_evidence="CONTROLLED_PRODUCT",
        ),
        gold=artifact_ref(gold),
        gold_status=gold.status,
        output=ArtifactRef(id=task_id + "-actual-output", version="1", sha256=digest(output))
        if output is not None
        else None,
        trace=record_ref,
        materials={"archive_provenance": record_ref},
    )

    def evaluator(_):
        scores = [
            rule_score(
                "quality_terminal_legal",
                int(legal),
                1,
                revision=implementation_version,
                refs=(record_ref.sha256,),
            )
        ]
        for name, denominator in (
            ("task_success", 1),
            ("necessary_aspect_completeness", len(gold.required_aspects)),
            ("claim_evidence_support", None),
        ):
            scores.append(
                Score(
                    metric_id=name,
                    revision=implementation_version,
                    status="MISSING",
                    denominator=denominator,
                    unit="ratio",
                    method="HUMAN",
                    reason="HUMAN_PENDING; historical AI assessment is displayed separately",
                    evidence_refs=(record_ref.sha256,),
                )
            )
        return tuple(scores)

    score = regrade(
        observation,
        rubric=rubric,
        definitions=definitions,
        evaluator=evaluator,
        identity=f"{batch_id}-{task_id}",
        version=implementation_version,
        reason="Read-only historical product import; original AI/Gold/Owner records unchanged",
    )
    return observation, score, definitions


def verify_counts(cases, expected):
    tasks = Counter(c["verdict"] for c in cases)
    aspects = Counter(v["status"] if isinstance(v, dict) else v for c in cases for v in c["aspects"].values())
    if dict(tasks) != {k: v for k, v in expected["task_counts"].items() if v} or dict(aspects) != {
        k: v for k, v in expected["aspect_counts"].items() if v
    }:
        raise ValueError("quality_historical_denominator_mismatch")
    if sum(aspects.values()) != expected["aspect_denominator"]:
        raise ValueError("quality_historical_aspect_denominator_mismatch")
    return tasks, aspects
