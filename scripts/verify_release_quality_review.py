"""Verify byte-bound Delta Pack formats and its independently portable copy."""

import argparse
import csv
import hashlib
import json
import zipfile
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from review_receipt_projection import LOCATORS, agent_visible_rows, verify_locator_reading

from citeweave.evaluation.foundation.contracts import Rubric, digest
from citeweave.evaluation.foundation.development_human import development_plan


def sha(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def markdown_receipts(path):
    """Read complete JSON receipts one at a time; the Markdown itself stays full."""
    position = None
    other_fence = None
    with path.open(encoding="utf8") as stream:
        for line in stream:
            marker = line.rstrip("\r\n")
            if other_fence is not None:
                if marker == other_fence:
                    other_fence = None
                continue
            if len(marker) >= 4 and set(marker) == {"`"}:
                other_fence = marker
                continue
            if line.startswith("## ") and " — " in line:
                position = line[3:].split(" — ", 1)[0]
            heading = line.rstrip("\r\n")
            if heading not in {"### 完整本题结构化收据", "## 完整共享收据与历史因果基线"}:
                continue
            fence = next(stream).rstrip("\r\n")
            while not fence:
                fence = next(stream).rstrip("\r\n")
            assert len(fence) >= 4 and set(fence) == {"`"}
            parts = []
            for content in stream:
                if content.rstrip("\r\n") == fence:
                    break
                parts.append(content)
            else:
                raise ValueError("review_markdown_receipt_not_closed")
            yield (
                "shared" if heading.startswith("## 完整共享") else "record",
                position,
                json.loads("".join(parts)),
            )


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.positions = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a":
            self.links.append(values["href"])
        if tag == "article":
            self.positions.append(values)


class FullValue(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "pre" and dict(attrs).get("id") == "full-value":
            self.active = True

    def handle_endtag(self, tag):
        if tag == "pre":
            self.active = False

    def handle_data(self, text):
        if self.active:
            self.parts.append(text)


def verify(directory):
    directory = directory.resolve()
    packet = json.loads((directory / "review.json").read_bytes())
    manifest = json.loads((directory / "manifest.json").read_bytes())
    receipt = packet["receipt_sha256"]
    assert receipt == digest({k: v for k, v in packet.items() if k != "receipt_sha256"})
    assert receipt == manifest["receipt_sha256"]
    assert packet["formal_human_reviews"] == packet["formal_human_gold"] == 0
    assert packet["independent_test"] == "NOT_RUN"
    members = manifest["members"]
    files = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()}
    assert files - {"manifest.json", "portable.zip", "portable.sha256"} == set(members)
    for name, expected in members.items():
        target = (directory / name).resolve()
        assert target.is_relative_to(directory) and target.is_file() and not target.is_symlink()
        assert sha(target) == expected, name
    records = packet["records"]
    locators = packet.get("native_locator_catalog")
    if locators is not None:
        assert packet["revision"] == "release-quality-human-review-delta-2"
        assert json.loads((directory / LOCATORS).read_bytes()) == locators
        assert all(digest(boxes) == key for key, boxes in locators.items())
    assert len(records) == manifest["planned"]
    identities = {r["position_id"] for r in records}
    assert len(identities) == len(records)
    expected = {
        r["execution_name"] + ":" + p["arm"] + ":" + p["case_id"]
        for r in records
        for p in r["execution_manifest"]["planned"]
    }
    assert identities == expected
    shared = {k: v for k, v in packet.items() if k != "records"}
    assert json.loads((directory / "shared-receipt.json").read_bytes()) == shared
    by_position = {r["position_id"]: r for r in records}
    markdown_positions, shared_count = set(), 0
    for kind, position, payload in markdown_receipts(directory / "review.md"):
        if kind == "shared":
            assert payload == shared
            shared_count += 1
        else:
            assert position not in markdown_positions and payload == by_position[position]
            markdown_positions.add(position)
    assert shared_count == 1 and markdown_positions == identities
    assert (
        sha(directory / packet["causal_baseline"]["full_actual_rows_file"])
        == packet["causal_baseline"]["full_actual_rows_byte_sha256"]
    )
    for historical in packet.get("historical_manifests", {}).values():
        assert sha(directory / historical["file"]) == historical["byte_sha256"]
        assert json.loads((directory / historical["file"]).read_bytes()) == historical["actual"]
    for preflight in packet.get("preflight_attempts", []):
        assert sha(directory / preflight["price_file"]) == preflight["price_byte_sha256"]
        assert preflight["provider_requests"] == 0 and preflight["actual_run"].startswith("NOT_AVAILABLE")
    for section in json.loads((directory / "section-index.json").read_bytes()):
        payload = FullValue()
        payload.feed((directory / section["file"]).read_text("utf8"))
        assert digest(json.loads("".join(payload.parts))) == section["value_sha256"]
    parser = Links()
    parser.feed((directory / "review.html").read_text("utf8"))
    assert len(parser.positions) == len(records)
    for link in parser.links:
        url = urlsplit(link)
        assert not url.scheme and not url.netloc
        target = (directory / unquote(url.path)).resolve()
        assert target.is_relative_to(directory) and target.is_file(), link
    with (directory / "human-decisions.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    units = set()
    for row in rows:
        record = by_position[row["position_id"]]
        assert row["receipt_sha256"] == receipt
        assert row["execution_sha256"] == record["exact_row_sha256"]
        assert row["answer_sha256"] == (record["answer_utf8_sha256"] or "NOT_AVAILABLE")
        assert row["gold_sha256"] == digest(record["gold"])
        unit = (row["position_id"], row["item_kind"], row["item_id"])
        assert unit not in units
        units.add(unit)
        assert all(not row[k] for k in ("decision", "custom_status", "comment", "reviewer_id", "reviewed_at"))
    for record, article in zip(records, parser.positions, strict=True):
        if "human_core_plan" in record:
            assert (
                development_plan(record, Rubric.model_validate(packet["rubric"])).model_dump(mode="json")
                == record["human_core_plan"]
            )
            assert {
                ("core:" + metric, unit)
                for metric, ids in record["human_core_plan"]["units"].items()
                for unit in ids
            } <= {(kind, unit) for position, kind, unit in units if position == record["position_id"]}
        assert article["data-status"] == record["actual"]["status"]
        assert record["human_status"] == "HUMAN_PENDING" and record["human_decision"] is None
        assert digest(record["actual"]) == record["exact_row_sha256"]
        answer = record["actual_user_visible_answer"]
        assert record["answer_utf8_sha256"] == (
            hashlib.sha256(answer.encode()).hexdigest() if answer is not None else None
        )
        assert json.loads((directory / record["record_file"]).read_bytes()) == record
        assert (record["position_id"], "task", "whole_task") in units
        for aspect in record["required_aspects"]:
            assert (record["position_id"], "aspect", aspect["aspect_id"]) in units
        for request in record["actual_sent_requests"] + record["previous_sent_requests"]:
            assert sha(directory / request["portable_file"]) == request["byte_sha256"]
            assert json.loads((directory / request["portable_file"]).read_bytes()) == request["body"]
        assert record["actual_context_view"]["actual_sent_requests"] == record["actual_sent_requests"]
        for citation in record["actual_citation_reading"]:
            assert hashlib.sha256(citation["quote"].encode()).hexdigest() == citation["quote_sha256"]
            assert (directory / "sources" / (citation["source_id"] + ".pdf")).is_file()
        if locators is not None:
            assert record["native_locator_catalog_file"] == LOCATORS
            readings = list(record["actual_citation_reading"])
            for stage in record["retrieval_stages"]:
                readings.extend(stage["immutable_span_reading"])
            agent = record["actual_agent_context_reading"]
            if agent is not None:
                expected_agent = agent_visible_rows(record["actual"].get("view"))
                reduced = {**agent, "steps": []}
                for step in agent["steps"]:
                    reduced["steps"].append(
                        {**step, "evidence": [e["actual_model_evidence_row"] for e in step["evidence"]]}
                    )
                    readings.extend(step["evidence"])
                assert reduced == expected_agent
            for span in readings:
                verify_locator_reading(span, locators)
                assert (directory / "sources" / (span["source_id"] + ".pdf")).is_file()
    return dict(
        receipt_sha256=receipt,
        positions=len(records),
        review_units=len(units),
        hash_members=len(members),
        links=len(parser.links),
        formal_human=0,
        passed=True,
    )


def verify_portable(directory):
    directory = directory.resolve()
    original = verify(directory)
    archive = directory / "portable.zip"
    assert (directory / "portable.sha256").read_text("ascii") == sha(archive) + "  portable.zip\n"
    extracted = directory.with_name(directory.name + "-extracted")
    if extracted.exists():
        raise ValueError("fresh_extraction_target_required")
    with zipfile.ZipFile(archive) as source:
        names = source.namelist()
        assert len(names) == len(set(names))
        assert set(names) == set(json.loads((directory / "manifest.json").read_bytes())["members"]) | {
            "manifest.json"
        }
        assert all(
            not PurePosixPath(n).is_absolute() and ".." not in PurePosixPath(n).parts and "\\" not in n
            for n in names
        )
        assert all((i.external_attr >> 16) & 0o170000 != 0o120000 for i in source.infolist())
        source.extractall(extracted)
    portable = verify(extracted)
    assert original == portable
    return dict(original=original, extracted=portable, archive_sha256=sha(archive))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise ValueError("fresh_verification_receipt_required")
    result = verify_portable(args.directory)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    print("Delta Pack original / extracted identities and hashes PASS", result["original"]["positions"])
