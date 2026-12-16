"""Synthetic messages prove identity only. No provider traffic."""

import json

import pytest
from test_physical_context import entry

from citeweave.physical_context import excerpt_text
from citeweave.writer_inspection import project


def test_projected_order_does_not_change_the_original_pack_or_disclose_its_text():
    x = entry()
    projected = excerpt_text(x)
    text = "{}\n" + projected
    seen = project(x, text, {"prompt_tokens": 521, "completion_tokens": 39})
    assert seen.labels[0] == "E11" and seen.layout == "excerpts"
    assert seen.input_tokens == 521 and seen.output_tokens == 39
    assert seen.evidence_bytes == len(projected.encode())
    assert "After a failure" not in seen.model_dump_json()
    base = project(x, "{}\n" + x.pack.prompt_json, None)
    assert base.labels[0] == "E1" and base.layout == "pack" and base.input_tokens is None
    assert not seen.examples and not base.examples
    for changed in [
        text.replace("E1", "E500"),
        text.replace("After", "Before"),
        text + "no",
        text + "\n" + projected,
        "{}\n[]",
        "{}\n{}",
        text.replace(projected, json.dumps(json.loads(projected))),
    ]:
        with pytest.raises((ValueError, KeyError)):
            project(x, changed, None)


def test_writer_labels_require_the_physical_span_even_for_a_flat_request():
    x = entry()
    x.citations[0].label = "E11"
    with pytest.raises(ValueError):
        project(x, "{}\n" + x.pack.prompt_json, {"prompt_tokens": 1})
