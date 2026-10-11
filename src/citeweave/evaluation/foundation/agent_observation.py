"""Opt-in lossless observation table for controlled evaluation, never the default."""

import json

from citeweave.agent_tools import ReadOnlyTools

REVISION = "agent-observation-table-v1"
SHARED = ("document_version_id", "filename", "source_sha256", "content_url")
FIELDS = ("label", "evidence_id", "block_id", "start_offset", "end_offset", "quote", "quote_sha256")
COLUMNS = ("source_index", *FIELDS)


def compact_observation(result):
    value = json.loads(ReadOnlyTools.observation(result))
    data = value["untrusted_data"]
    if "evidence" in data:
        sources, rows, indexes = [], [], {}
        for record in data["evidence"]:
            if set(record) != set(SHARED + FIELDS):
                raise ValueError("agent_observation_unknown_evidence_fields")
            key = tuple(record[f] for f in SHARED)
            if key not in indexes:
                indexes[key] = len(sources)
                sources.append({f: record[f] for f in SHARED})
            rows.append([indexes[key], *(record[f] for f in FIELDS)])
        data["evidence"] = dict(columns=COLUMNS, sources=sources, rows=rows)
    value["projection_revision"] = REVISION
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def expand_observation(raw):
    value = json.loads(raw)
    if value.pop("projection_revision", None) != REVISION:
        raise ValueError("agent_observation_revision")
    data = value["untrusted_data"]
    if "evidence" in data:
        table = data["evidence"]
        if set(table) != {"columns", "sources", "rows"} or table["columns"] != list(COLUMNS):
            raise ValueError("agent_observation_columns")
        evidence = []
        for row in table["rows"]:
            if len(row) != len(COLUMNS) or type(row[0]) is not int or not 0 <= row[0] < len(table["sources"]):
                raise ValueError("agent_observation_source_index")
            source = table["sources"][row[0]]
            if set(source) != set(SHARED):
                raise ValueError("agent_observation_source_fields")
            evidence.append({**source, **dict(zip(FIELDS, row[1:], strict=True))})
        data["evidence"] = evidence
    return value


class CompactObservationTools(ReadOnlyTools):
    """Explicitly inject into an owned experiment; product Tool factory is unchanged."""

    observation = staticmethod(compact_observation)
