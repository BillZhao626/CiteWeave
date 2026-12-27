"""Offline boundaries for the optional CPU reader profile. No model downloads."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from citeweave.tokenization import TOKENIZERS
from scripts import reader_encoder as compact

BASE = Path(__file__).resolve().parents[1]


def test_encoder_requires_review_for_any_runtime_or_snapshot_change(monkeypatch):
    lock = set((BASE / "requirements-models.lock").read_text(encoding="utf-8").splitlines())
    for name, pin in compact.VERSIONS.items():
        if name == "torch":
            assert f"{name}=={pin} --hash=" in (BASE / "scripts/m1.ps1").read_text(encoding="utf-8")
        else:
            assert f"{name}=={pin}" in lock
    monkeypatch.setattr(compact, "version", compact.VERSIONS.__getitem__)
    compact.check_profile(TOKENIZERS)
    for kind in TOKENIZERS:
        with pytest.raises(ValueError, match="asset_revision"):
            compact.check_profile({**TOKENIZERS, kind: {**TOKENIZERS[kind], "revision": "other"}})
    monkeypatch.setattr(
        compact, "version", lambda name: "other" if name == "torch" else compact.VERSIONS[name]
    )
    with pytest.raises(ValueError, match="runtime_version"):
        compact.check_profile(TOKENIZERS)


@pytest.mark.parametrize(
    "flags",
    [
        [],
        ["--reader-cpu", "--device", "cuda"],
        ["--reader-cpu", "--embedding", "bge-m3"],
    ],
)
def test_compact_profile_cannot_start_a_full_gateway_or_change_model(flags, tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-S",
            str(BASE / "scripts/model_gateway.py"),
            "--reader-compact",
            *flags,
        ],
        capture_output=True,
        cwd=tmp_path,
        timeout=12,
    )
    assert result.returncode == 2
    assert b"requires" in result.stderr


def test_tokenizer_keeps_codepoint_offsets_and_never_accepts_truncation():
    calls = []

    def encode(text, *, add_special_tokens):
        calls.append((text, add_special_tokens))
        return SimpleNamespace(ids=[20, 9], offsets=[(0, 1), (2, 3)])

    tok = compact.ReaderTokenizer.__new__(compact.ReaderTokenizer)
    tok.backend = SimpleNamespace(encode=encode, num_special_tokens_to_add=lambda pair: 4 if pair else 2)
    assert tok("甲 乙", add_special_tokens=False, return_offsets_mapping=True) == {
        "input_ids": [20, 9],
        "offset_mapping": [(0, 1), (2, 3)],
    }
    assert tok("甲 乙") == {"input_ids": [20, 9]}
    assert tok.num_special_tokens_to_add(pair=True) == 4
    with pytest.raises(ValueError, match="truncation_forbidden"):
        tok("甲 乙", truncation=True)
    assert calls == [("甲 乙", False), ("甲 乙", True)]
