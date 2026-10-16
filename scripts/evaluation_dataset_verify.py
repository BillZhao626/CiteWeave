"""Independent PDF-text, Core preparation and portable package checks; never dispatch."""

import argparse
import hashlib
import json
import re
import unicodedata
import zipfile
from pathlib import Path

import pdfplumber
from pypdf import PdfReader

from citeweave.evaluation.foundation.contracts import ArtifactRef, canonical, digest
from citeweave.evaluation.foundation.core import Environment, EvaluationInput
from citeweave.evaluation.foundation.dataset_preparation import core_inputs, load_preparation, material_key
from citeweave.evaluation.foundation.dataset_review import verify_review
from citeweave.settings import ROOT


def normalized(text):
    # Auxiliary PDF occurrence check only; never mutates literal citation offsets.
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def isolated_superscript_match(page, quote, marker):
    """Match one separately canonicalized marker, never strip body digits globally.

    This auxiliary occurrence check is not semantic support or a citation rewrite.
    The caller must supply the preceding standalone canonical block as the marker.
    """
    if len(marker) != 1 or not marker.isascii() or not marker.isdigit():
        return None
    for index, char in enumerate(page.chars):
        if index == 0 or char["text"] != marker:
            continue
        previous = page.chars[index - 1]
        if not (
            char["size"] < previous["size"] * 0.8
            and previous["top"] - char["top"] > 1
            and previous["top"] < char["bottom"] < previous["bottom"]
            and abs(char["x0"] - previous["x1"]) < 2
        ):
            continue
        filtered = page.filter(lambda obj: obj is not char)
        if normalized(quote) in normalized(filtered.extract_text() or ""):
            return {key: char[key] for key in ("text", "size", "x0", "x1", "top", "bottom")}
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--review-name", choices=["review", "HUMAN_REVIEW_PACK_VNEXT"], default="review")
    a = p.parse_args()
    output = a.output.resolve()
    if (
        not output.is_relative_to((ROOT / ".runtime/evaluation/recovery-20261015").resolve())
        or output.exists()
    ):
        raise ValueError("fresh_recovery_verification_required")
    output.mkdir(parents=True)
    data = load_preparation(a.build / "dataset.json", purpose="review")
    checks = json.loads((a.build / "source-verification.json").read_bytes())
    materials = {material_key(m): m for m in data.materials}
    by_source = {c["source_id"]: c for c in checks}
    readers = {}
    page_text = {}
    layout_pages = {}
    ranges = {digest(r): r for c in data.cases for g in c.groups for alt in g.alternatives for r in alt}
    rows = []
    for identity, span in sorted(ranges.items()):
        material = materials[(span.source_id, span.parser_revision, span.canonical_sha256)]
        block = next(b for b in material.blocks if b.id == span.block_id)
        quote = block.text[span.start_offset : span.end_offset]
        if span.source_id not in by_source:
            rows.append(
                dict(
                    span_sha256=identity,
                    source_id=span.source_id,
                    status="ORIGINAL_TEXT_FIXTURE_LITERAL_VERIFIED",
                )
            )
            continue
        check = by_source[span.source_id]
        path = (ROOT / check["raw_path"]).resolve()
        if not path.is_relative_to((ROOT / ".runtime").resolve()) or path.is_symlink():
            raise ValueError("source_path_not_authorized_runtime")
        if span.source_id not in readers:
            if hashlib.sha256(path.read_bytes()).hexdigest() != span.source_sha256:
                raise ValueError("raw_pdf_bytes_changed")
            readers[span.source_id] = PdfReader(path)
        key = (span.source_id, span.page_number)
        if key not in page_text:
            page_text[key] = normalized(readers[span.source_id].pages[span.page_number - 1].extract_text())
        passed = normalized(quote) in page_text[key]
        content_order_matched = passed
        superscript = None
        if not passed:
            if key not in layout_pages:
                with pdfplumber.open(path) as pdf:
                    layout_pages[key] = normalized(pdf.pages[span.page_number - 1].extract_text() or "")
            passed = normalized(quote) in layout_pages[key]
        if not passed:
            index = next(i for i, b in enumerate(material.blocks) if b.id == block.id)
            previous = material.blocks[index - 1] if index else None
            if previous and previous.page == block.page:
                with pdfplumber.open(path) as pdf:
                    superscript = isolated_superscript_match(
                        pdf.pages[span.page_number - 1], quote, previous.text.strip()
                    )
                if superscript:
                    superscript["canonical_marker_block"] = previous.id
                    passed = True
        rows.append(
            dict(
                span_sha256=identity,
                source_id=span.source_id,
                page=span.page_number,
                status="PDF_TEXT_OCCURRENCE_VERIFIED"
                if content_order_matched
                else "PDF_ISOLATED_SUPERSCRIPT_OCCURRENCE_VERIFIED"
                if superscript
                else "PDF_LAYOUT_TEXT_OCCURRENCE_VERIFIED"
                if passed
                else "PDF_TEXT_OCCURRENCE_UNRESOLVED",
                content_order_match=content_order_matched,
                layout_fallback_used=not content_order_matched,
                quote_sha256=span.quote_sha256,
                isolated_superscript=superscript,
            )
        )
    failures = [r for r in rows if r["status"].endswith("UNRESOLVED")]
    (output / "independent-source-checks.json").write_bytes(
        canonical(
            dict(
                rows=rows,
                failures=failures,
                physical_pages=len(page_text),
                raw_pdf_sources=len(readers),
                normalization="NFKC/whitespace for occurrence only; exact canonical text/offsets unchanged",
                semantic_support="HUMAN_PENDING",
            )
        )
    )
    core_rows = []
    for purpose in ("development", "regression", "safety", "engineering"):
        selected = [
            c
            for c in data.cases
            if c.split
            == {
                "development": "Development",
                "regression": "Regression",
                "safety": "Safety",
                "engineering": "Safety",
            }[purpose]
            and (c.case_kind == "ENGINEERING") == (purpose == "engineering")
        ]
        if not selected:
            core_rows.append(
                dict(purpose=purpose, tasks=0, status="NOT_APPLICABLE_EMPTY_SPLIT", actual_executions=0)
            )
            continue
        core, golds = core_inputs(data, purpose=purpose)
        gold_map = {g.task_id: g for g in golds}
        observations = []
        for task in core.tasks:
            gold = gold_map[task.id]
            obs = EvaluationInput(
                task=task,
                execution=ArtifactRef(id=task.id + "-planned", version="1", sha256=digest(task)),
                execution_status="NOT_RUN",
                environment=Environment(
                    id=task.id + "-planned-environment",
                    version="1",
                    kind=task.kind,
                    scope=task.source_ids,
                    execution_evidence="SYNTHETIC_AGENT" if task.kind == "AGENT" else "CONTROLLED_PRODUCT",
                ),
                gold=ArtifactRef(id=gold.id, version=gold.version, sha256=digest(gold)),
                gold_status="PROVISIONAL",
                output=None,
                trace=None,
            )
            observations.append(obs.model_dump(mode="json"))
        (output / (purpose + "-core-inputs.json")).write_bytes(canonical(observations))
        core_rows.append(
            dict(
                purpose=purpose,
                tasks=len(core.tasks),
                status="CORE_NOT_RUN_CONTRACT_VERIFIED",
                actual_executions=0,
            )
        )
    package = verify_review(a.build / a.review_name)
    extracted = output / "extracted"
    with zipfile.ZipFile(a.build / a.review_name / "owner-review-package.zip") as z:
        for name in z.namelist():
            if not (extracted / name).resolve().is_relative_to(extracted.resolve()):
                raise ValueError("zip_path_escape")
        z.extractall(extracted)
    # ZIP deliberately excludes itself; compare every extracted manifest member.
    manifest = json.loads((extracted / "review-manifest.json").read_bytes())
    for name, sha in manifest["file_sha256"].items():
        if hashlib.sha256((extracted / name).read_bytes()).hexdigest() != sha:
            raise ValueError("portable_extraction_hash_mismatch")
    receipt = dict(
        source_occurrences=len(rows),
        pdf_occurrence_failures=len(failures),
        core=core_rows,
        portable=package,
        provider_calls=0,
        semantic_quality="NOT_VERIFIED",
    )
    (output / "verification.json").write_bytes(canonical(receipt))
    print(json.dumps(receipt, ensure_ascii=False))
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
