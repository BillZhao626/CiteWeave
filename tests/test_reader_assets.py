"""No models or remote services are required by these adapter checks."""

import hashlib

import pytest

from citeweave.tokenization import CONTRACT, TOKENIZERS
from scripts.model_gateway import reader_allows
from scripts.reader_assets import FILES, missing_files, resolve_snapshot


def test_minimal_assets_are_for_the_same_two_tokenizers():
    assert set(FILES) == {m["model"] for m in TOKENIZERS.values()}
    assert "model.safetensors" in FILES[TOKENIZERS["e5"]["model"]]
    for model in FILES.values():
        assert {"config.json", "tokenizer.json", "tokenizer_config.json"} <= model.keys()
        assert not any("/onnx/" in "/" + f for f in model)
        assert all(len(h) == 64 and n > 0 for n, h in model.values())
    assert not any(name.endswith((".safetensors", ".bin")) for name in FILES[TOKENIZERS["bge"]["model"]])


def test_cached_assets_are_verified_first_and_only_missing_files_requested(tmp_path):
    calls = []
    items = {k: (len(v), hashlib.sha256(v).hexdigest()) for k, v in (("alpha", b"one"), ("beta", b"two"))}

    def fetch(**args):
        calls.append(args)
        if not args["local_files_only"]:
            assert args["allow_patterns"] == ["beta"]
            (tmp_path / "beta").write_bytes(b"two")
        return str(tmp_path)

    def check(fetch, download):
        return resolve_snapshot("sample", "fixed", items, fetch, tmp_path, download=download)

    (tmp_path / "alpha").write_bytes(b"one")
    with pytest.raises(FileNotFoundError):
        check(fetch, False)
    assert len(calls) == 1 and calls[0]["local_files_only"]
    assert check(fetch, True) == tmp_path and check(fetch, True) == tmp_path
    assert [c["local_files_only"] for c in calls] == [True, True, False, True]
    assert all(c["revision"] == "fixed" and c["token"] is False and c["max_workers"] == 1 for c in calls)
    (tmp_path / "beta").write_bytes(b"bad")
    with pytest.raises(ValueError, match="hash_mismatch"):
        check(fetch, True)
    assert len(calls) == 5 and calls[-1]["local_files_only"]
    assert (tmp_path / "beta").read_bytes() == b"bad"
    with pytest.raises(ValueError):
        missing_files(tmp_path, {"alpha": (100, "z" * 64)})


def test_incomplete_snapshot_not_accepted(tmp_path):
    def fetch(**args):
        if args["local_files_only"]:
            raise FileNotFoundError
        return tmp_path

    with pytest.raises(FileNotFoundError, match="incomplete"):
        resolve_snapshot("repo", "fixed", {"x": (13, "abc")}, fetch, tmp_path, download=True)


def test_reader_mode_admits_token_counts_and_document_vectors_only():
    assert reader_allows("/tokenize", {"contract": CONTRACT}, CONTRACT)
    assert reader_allows("/embed", {"contract": CONTRACT}, CONTRACT)
    assert reader_allows("/embed", {"query": False}, CONTRACT)
    for path in ("/embed", "/tokenize", "/rerank", "/context-tokenize", "/query-tokenize", "/other"):
        assert not reader_allows(path, {"query": True}, CONTRACT)
        assert not reader_allows(path, {"contract": "query"}, CONTRACT)
        assert not reader_allows(path, [], CONTRACT)
    for path in ("/rerank", "/query-tokenize", "/other"):
        assert not reader_allows(path, {"contract": CONTRACT}, CONTRACT)


def test_reader_gateway_health_distinguishes_profiles(monkeypatch):
    from types import SimpleNamespace

    import httpx

    from citeweave import runtime_operations
    from citeweave.embeddings import E5

    cfg = SimpleNamespace(model_url="http://127.0.0.1:12345", reader_only=True)
    body = {
        "status": "reader_ready",
        "ingestion_only": True,
        "device": "cpu",
        "embedding": E5,
        "tokenizers": TOKENIZERS,
    }

    def probe(**kw):
        response = httpx.Response(
            200, json={**body, **kw}, request=httpx.Request("GET", cfg.model_url + "/health")
        )
        monkeypatch.setattr(runtime_operations.httpx, "get", lambda *args, **kwargs: response)
        return runtime_operations.observe_model(cfg).status

    assert probe() == "available"
    for change in (
        {"status": "ready"},
        {"device": "cuda"},
        {"ingestion_only": False},
        {"tokenizers": {}},
        {"embedding": {}},
    ):
        assert probe(**change) == "unavailable"
    cfg.reader_only = False
    assert probe() == "unavailable"
    assert probe(status="ready") == "available"


def test_reader_api_refuses_generation_even_when_an_executor_is_injected(monkeypatch):
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from citeweave.api import create_app
    from citeweave.settings import settings

    cfg = settings()
    monkeypatch.setattr(cfg, "reader_only", True)
    token = "reader-mocked-testclient-only"
    host = TestClient(create_app(token, uuid4(), agent_runtime=object(), conversation_runtime=object()))
    assert host.get("/v1/runtime-capabilities").status_code == 401
    headers = {"Authorization": "Bearer " + token, "Idempotency-Key": "blocked"}
    rt = host.get("/v1/runtime-capabilities", headers=headers).json()
    assert rt["reader_only"] and rt["agent"] == rt["conversation"] == "UNAVAILABLE"
    assert rt["model_label"] is None
    kb = str(uuid4())
    scope = {"kb_id": kb, "version_ids": [str(uuid4())]}
    for path, payload in [
        ("queries", dict(kb_id=kb, question="question")),
        ("agent-runs", dict(goal="question", scope=scope)),
        ("evaluations", dict(kb_id=kb)),
    ]:
        assert host.post("/v1/" + path, json=payload).status_code == 401
        answer = host.post("/v1/" + path, headers=headers, json=payload)
        assert answer.status_code == 503
        reason = answer.json()["error"]
        assert reason["code"] in {"reader_ingestion_only", "agent_runtime_not_authorized"}
        assert reason["retryable"] is False


def test_reader_rejects_ambiguous_query_flags():
    for flag in (0, 1, "", None, "false", [], {}):
        assert not reader_allows("/embed", {"query": flag}, CONTRACT)


def test_asset_plan_is_read_only_and_fails_closed_on_modified_cache(tmp_path, monkeypatch):
    from scripts import reader_assets as assets

    small = (3, hashlib.sha256(b"one").hexdigest())
    bge = TOKENIZERS["bge"]
    monkeypatch.setattr(
        assets,
        "FILES",
        {bge["model"]: {"tokenizer.json": small}, TOKENIZERS["e5"]["model"]: {"model.safetensors": small}},
    )
    cache = tmp_path / "hub dir"
    assert assets.inventory(cache) == {
        "missing_bytes": 6,
        "missing_files": 2,
        "required_bytes": 6,
        "required_files": 2,
    }
    assert not cache.exists()
    target = (
        cache
        / ("models--" + bge["model"].replace("/", "--"))
        / "snapshots"
        / bge["revision"]
        / "tokenizer.json"
    )
    target.parent.mkdir(parents=True)
    target.write_bytes(b"one")
    assert assets.inventory(cache)["missing_bytes"] == 3
    target.write_bytes(b"two")
    with pytest.raises(ValueError, match="hash_mismatch"):
        assets.inventory(cache)
    assert target.read_bytes() == b"two"


def test_plan_before_environment_setup_uses_only_stdlib(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    entry = repo / "scripts" / "reader_assets.py"
    target = tmp_path / "absent hub"
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-S", str(entry), "--plan", "--cache-dir", str(target)],
        capture_output=True,
        check=True,
        cwd=tmp_path,
        timeout=10,
    )
    report = json.loads(proc.stdout)
    assert report["missing_bytes"] == report["required_bytes"] == 514965546
    assert report["missing_files"] == report["required_files"] == 14
    assert not target.exists()
