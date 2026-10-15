"""Finite official-source consultation; no provider, index or database operations."""

import argparse
import hashlib
import json
from pathlib import Path

import httpx
from pypdf import PdfReader

from citeweave.evaluation.foundation.contracts import canonical
from citeweave.settings import ROOT

BASE = ROOT / ".runtime/evaluation/recovery-20261015/corpus-alignment-20261015"
SOURCES = {
    **{
        f"rfc{number}": {
            "url": f"https://www.rfc-editor.org/rfc/rfc{number}.pdf",
            "text_url": f"https://www.rfc-editor.org/rfc/rfc{number}.txt",
            "version": str(number),
            "rights": "IETF Trust Legal Provisions 3.c: unmodified attributed source portions; retain all original notices; original Chinese commentary is separate, not a modified standard",
            "admission": "ADMITTED_WITH_ATTRIBUTION",
        }
        for number in (9000, 9001, 9002, 9110, 9111, 9114, 9293)
    },
    "mqtt5": {
        "url": "https://docs.oasis-open.org/mqtt/mqtt/v5.0/os/mqtt-v5.0-os.pdf",
        "version": "OASIS Standard 07 March 2019",
        "rights": "OASIS 2019 notice permits copies and derivative commentary with copyright and permission notice retained; original unmodified",
        "admission": "NOTICE_VERIFICATION_REQUIRED",
    },
    "nr38212": {
        "url": "https://www.etsi.org/deliver/etsi_ts/138200_138299/138212/18.05.00_60/ts_138212v180500p.pdf",
        "version": "ETSI TS 138 212 V18.5.0 (2025-01), 3GPP Release 18, 5G NR",
        "rights": "ETSI copyright notification requires written permission for reproduction/utilization; none supplied",
        "admission": "BLOCKED_EVIDENCE_REPRODUCTION_PERMISSION",
    },
    "nr38214": {
        "url": "https://www.etsi.org/deliver/etsi_ts/138200_138299/138214/18.05.00_60/ts_138214v180500p.pdf",
        "version": "ETSI TS 138 214 V18.5.0 (2025-01), 3GPP Release 18, 5G NR",
        "rights": "ETSI copyright notification requires written permission for reproduction/utilization; none supplied",
        "admission": "BLOCKED_EVIDENCE_REPRODUCTION_PERMISSION",
    },
    "imt2030": {
        "url": "https://www.itu.int/dms_pubrec/itu-r/rec/m/R-REC-M.2160-0-202311-I%21%21PDF-E.pdf",
        "version": "ITU-R M.2160-0 (11/2023), IMT-2030 framework",
        "rights": "ITU 2023 all rights reserved; reproduction requires written permission; none supplied",
        "admission": "BLOCKED_EVIDENCE_REPRODUCTION_PERMISSION",
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(BASE.resolve()) or output.exists():
        raise ValueError("fresh_owned_acquisition_directory_required")
    output.mkdir(parents=True)
    records = []
    with httpx.Client(timeout=90, follow_redirects=True, trust_env=False) as client:
        for identity, entry in SOURCES.items():
            record = {"source_id": identity, **entry}
            try:
                response = client.get(entry["url"])
                response.raise_for_status()
                raw = response.content
                if not raw.startswith(b"%PDF-"):
                    raise ValueError("not_pdf")
                path = output / (identity + ".pdf")
                path.write_bytes(raw)
                record.update(
                    sha256=hashlib.sha256(raw).hexdigest(),
                    bytes=len(raw),
                    resolved_url=str(response.url),
                )
                reader = PdfReader(path)
                record["pages"] = len(reader.pages)
                # Restricted documents are consulted locally; never copied into evidence exports.
                admitted = not entry["admission"].startswith("BLOCKED")
                pages = reader.pages if admitted else reader.pages[:3]
                blocks = [
                    {"id": f"pdf-page-{i + 1}", "page": i + 1, "text": page.extract_text()}
                    for i, page in enumerate(pages)
                ]
                (output / (identity + ".pages.json")).write_bytes(canonical(blocks))
                if "text_url" in entry:
                    text_response = client.get(entry["text_url"])
                    text_response.raise_for_status()
                    text_raw = text_response.content
                    (output / (identity + ".txt")).write_bytes(text_raw)
                    record["text_sha256"] = hashlib.sha256(text_raw).hexdigest()
                record["acquisition"] = "DOWNLOADED_OFFICIAL_FIXED_VERSION"
                print(identity, "OK", record["pages"], entry["admission"], flush=True)
            except (httpx.HTTPError, ValueError, OSError) as exc:
                record.update(acquisition="BLOCKED", error_class=type(exc).__name__)
                print(identity, "BLOCKED", type(exc).__name__, flush=True)
            records.append(record)
            (output / "acquisition.json").write_bytes(canonical(records))
    print(json.dumps({"sources": len(records), "provider_calls": 0}))


if __name__ == "__main__":
    main()
