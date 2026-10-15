"""Coordinate-order PDF extraction with retained first-parser failure evidence."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import pdfplumber

from citeweave.evaluation.foundation.contracts import canonical, digest
from citeweave.settings import ROOT

BASE = ROOT / ".runtime/evaluation/recovery-20261015/corpus-alignment-20261015"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.input.resolve()
    output = args.output.resolve()
    if (
        not source.is_relative_to(BASE.resolve())
        or not output.is_relative_to(BASE.resolve())
        or output.exists()
    ):
        raise ValueError("fresh_owned_parse_paths_required")
    output.mkdir(parents=True)
    records = json.loads((source / "acquisition.json").read_bytes())
    mqtt = next(r for r in records if r["source_id"] == "mqtt5")
    if mqtt["acquisition"] == "BLOCKED":
        manifest = json.loads((ROOT / "corpus/public_telecom_manifest.json").read_bytes())
        entry = next(r for r in manifest["sources"] if r["source_id"] == "mqtt-v5.0-os")
        path = ROOT / ".runtime/private/public-telecom/mqtt-v5.0-os.pdf"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry["raw_sha256"]:
            raise ValueError("archived_official_mqtt_identity_mismatch")
        shutil.copyfile(path, output / "mqtt5.pdf")
        mqtt.update(
            acquisition="ARCHIVED_OFFICIAL_BYTES_VERIFIED_AFTER_NEW_DOWNLOAD_TIMEOUT",
            sha256=entry["raw_sha256"],
            archived_original=str(path.relative_to(ROOT)),
            bytes=len(raw),
            retained_failed_acquisition="acquisition-01/acquisition.json",
        )
    failures = []
    for record in records:
        identity = record["source_id"]
        if record["admission"].startswith("BLOCKED") or record["acquisition"] == "BLOCKED":
            continue
        path = output / (identity + ".pdf") if identity == "mqtt5" else source / (identity + ".pdf")
        if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
            raise ValueError("fixed_pdf_identity_mismatch")
        blocks = []
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                if not text.strip():
                    failures.append(dict(source_id=identity, page=i + 1, defect="EMPTY_PAGE_EXTRACTION"))
                blocks.append(dict(id=f"pdf-page-{i + 1}", page=i + 1, text=text))
                page.close()
        if identity == "mqtt5":
            notice = blocks[2]["text"]
            if "without restriction of any kind" not in notice or "copyright notice" not in notice:
                raise ValueError("mqtt_derivative_commentary_permission_not_verified")
            record["admission"] = "ADMITTED_WITH_ATTRIBUTION"
        record.update(
            parser="pdfplumber-coordinate-text-v1",
            canonical_sha256=digest(blocks),
            pages=len(blocks),
            raw_local_path=str(path.relative_to(ROOT)),
        )
        (output / (identity + ".pages.json")).write_bytes(canonical(blocks))
        print(identity, len(blocks), "coordinate-order extracted", flush=True)
    failures.append(
        dict(
            source_id="rfc9114",
            page=24,
            defect="PYPDF_READING_ORDER_MOVED_MODAL_VERBS_TO_PAGE_END",
            original="acquisition-01/rfc9114.pages.json",
            resolution="Coordinate-order extraction; evidence must bind parse-02 hashes, not old offsets",
            semantic_quality="NOT_A_MODEL_FAILURE",
        )
    )
    (output / "parse-failures.json").write_bytes(canonical(failures))
    (output / "sources.json").write_bytes(canonical(records))


if __name__ == "__main__":
    main()
