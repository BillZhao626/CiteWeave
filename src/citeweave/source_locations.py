"""Location proofs over already resolved immutable source spans, without fake pages.

These helpers confer no authorization. Callers must resolve spans against their
published source before using the location, just as for PDF bounding boxes.
"""

import re
from pathlib import PurePosixPath

NATIVE_REVISIONS = frozenset(
    {
        "native-ooxml-source-locators-v1",
        "native-ooxml-source-locators-v2-segmented",
        "native-ooxml-source-locators-v3-local-property-definitions",
        "native-ooxml-source-locators-v4-equation-native-v1",
    }
)


def native_span_location(span):
    if span.normalizer_revision not in NATIVE_REVISIONS or span.boxes:
        raise ValueError("native_span_location_unproven")
    part, separator, path = span.block_id.partition(":")
    if (
        not separator
        or not part.startswith(("word/", "xl/"))
        or ".." in PurePosixPath(part).parts
        or "\\" in part
        or not part.endswith(".xml")
        or not path.startswith("/")
    ):
        raise ValueError("native_span_location_unproven")
    segment = re.search(r"#representation\[(\d+):(\d+)\]$", path)
    start = int(segment[1]) if segment else 0
    if segment and (int(segment[2]) <= start or span.end_offset > int(segment[2]) - start):
        raise ValueError("native_span_location_unproven")
    return dict(
        kind="native_source",
        part=part,
        path=path[: segment.start()] if segment else path,
        block_id=span.block_id,
        source_sha256=span.source_sha256,
        start_offset=span.start_offset,
        end_offset=span.end_offset,
        source_unit_start=start + span.start_offset,
        source_unit_end=start + span.end_offset,
    )
