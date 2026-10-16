"""Prepare NOT_SENT generation inputs from actual Packs; never invoke a provider."""

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from citeweave.conversation_runtime import generation_messages
from citeweave.evaluation.foundation.contracts import canonical
from citeweave.settings import ROOT, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    run = parser.parse_args().run.resolve()
    if not run.is_relative_to(ROOT / ".runtime/evaluation/retrieval-20261016"):
        raise ValueError("owned_local_run_required")
    prompt_path = ROOT / "prompts" / (settings().telecom_answer_prompt + ".txt")
    formatter = ROOT / "src/citeweave/generation_context.py"
    prompt = prompt_path.read_text(encoding="utf8")
    rows = []
    for path in sorted((run / "baseline").glob("*.json")):
        actual = json.loads(path.read_bytes())
        task = actual["input"]
        row = dict(
            case_id=task["case_id"],
            execution_class=task["execution_class"],
            original_input=task["model_input"],
            state="NOT_SENT",
            source_receipt_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            actual_retrieval_status=actual["status"],
            actual_evidence_pack=actual.get("pack"),
            messages=None,
            actual_answer=None,
            human=None,
            judge=None,
        )
        if actual["status"] == "COMPLETED" and task["execution_class"] == "SINGLE_TURN_RETRIEVAL":
            # A preparation DTO, explicitly not a real Context Interpretation result.
            context = SimpleNamespace(
                original_question=task["model_input"]["question"],
                retrieval_query=task["model_input"]["question"],
                interpretation=SimpleNamespace(mode="USE_ORIGINAL", topic_relation="shift", facts=[]),
                history=[],
                working_state=[],
                evidence=SimpleNamespace(pack=SimpleNamespace(prompt_json=actual["pack"]["prompt_json"])),
            )
            row.update(
                messages=generation_messages(context, prompt),
                interpretation_status="PREPARATION_DTO_ONLY_NOT_ACTUAL_MODEL_INTERPRETATION",
            )
            wire = canonical(row["messages"])
            row.update(messages_sha256=hashlib.sha256(wire).hexdigest(), messages_utf8_bytes=len(wire))
        else:
            row["missing"] = "Paid interpretation/tool decisions or separately selected governance protocol"
        rows.append(row)
    assert len(rows) == 33
    packet = dict(
        state="PREPARED_NOT_SENT_NO_EXECUTION_AUTHORITY",
        model_candidate=settings().deepseek_model,
        immutable_provider_revision="UNVERIFIED_ALIAS",
        prompt=dict(
            path=str(prompt_path.relative_to(ROOT)),
            sha256=hashlib.sha256(prompt_path.read_bytes()).hexdigest(),
        ),
        formatter=dict(
            path=str(formatter.relative_to(ROOT)), sha256=hashlib.sha256(formatter.read_bytes()).hexdigest()
        ),
        labels_in_messages=False,
        provider_calls=0,
        rows=rows,
    )
    with (run / "next-e2e-inputs.json").open("xb") as stream:
        stream.write(canonical(packet))
    print("Prepared", sum(r["messages"] is not None for r in rows), "actual-Pack single-turn drafts; sent 0")


if __name__ == "__main__":
    main()
