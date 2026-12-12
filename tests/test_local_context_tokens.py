from pathlib import Path
from types import SimpleNamespace

import pytest

from citeweave import local_context_tokens
from citeweave.context_tokens import ContextTokenizer
from citeweave.settings import settings


def test_unpinned_tokenizer_bytes_fail_closed(tmp_path):
    path = tmp_path / "tokenizer.json"
    path.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="identity_mismatch"):
        local_context_tokens.load(str(path))


def test_explicit_local_mode_does_not_contact_gateway(monkeypatch):
    config = settings()
    monkeypatch.setattr(config, "structural_context_tokenizer", "local-bge-v1")
    monkeypatch.setattr(config, "structural_context_tokenizer_path", Path("original-synthetic-tokenizer"))
    observed = []

    class Tokenizer:
        def encode_batch(self, texts, *, add_special_tokens):
            observed.append((texts, add_special_tokens))
            return [SimpleNamespace(ids=[0] * len(text)) for text in texts]

    monkeypatch.setattr(local_context_tokens, "load", lambda path: Tokenizer())
    gateway = SimpleNamespace(call=lambda *args: pytest.fail("must not contact model service"))
    assert ContextTokenizer(gateway).count(["中英文", "a"]) == [{"bge": 3}, {"bge": 1}]
    assert observed == [(["中英文", "a"], False)]


def test_local_mode_requires_explicit_pinned_path(monkeypatch):
    monkeypatch.setattr(settings(), "structural_context_tokenizer", "local-bge-v1")
    monkeypatch.setattr(settings(), "structural_context_tokenizer_path", None)
    with pytest.raises(ValueError, match="path_required"):
        ContextTokenizer(None).count(["original"])
