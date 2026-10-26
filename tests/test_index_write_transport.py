"""Write batches preserve dynamic deadlines, verification and exact payloads."""

import ssl
from types import SimpleNamespace
from uuid import uuid4

import pytest

import citeweave.index as module
from citeweave.document_profiles import content_hash
from citeweave.http_transport import TLS_CONTEXT


def test_each_write_uses_fresh_remaining_deadline_and_verified_transport(monkeypatch):
    made, writes, closed = [], [], []
    remaining = iter((8.0, 3.25, 0.125))

    class Client:
        def __init__(self, **kwargs):
            self.options = kwargs
            made.append(kwargs)

        def upsert(self, collection, points, **kwargs):
            writes.append((self.options, collection, points, kwargs))

        def close(self):
            closed.append(self.options)

    monkeypatch.setattr(module, "QdrantClient", Client)
    monkeypatch.setattr(module, "network_timeout", lambda limit: next(remaining))
    adapter = module.QdrantIndex()
    version, child_id, parent, span, artifact = [str(uuid4()) for _ in range(5)]
    scope = dict(workspace_id=str(uuid4()), kb_id=str(uuid4()), version_id=version)
    binding = dict(
        unit_kind="structural_child",
        artifact_id=artifact,
        index_profile_hash="profile",
        embedding_identity="fixed-embedding",
        bm25_hash="fixed-bm25",
    )
    child = dict(
        id=child_id,
        version_id=version,
        artifact_id=artifact,
        parent_node_id=parent,
        span_ids=[span],
        membership_hash=content_hash([span]),
        text_hash="original-text-hash",
    )
    encoder = SimpleNamespace(document_vector=lambda index: SimpleNamespace(indices=[index], values=[1.5]))
    adapter.write_children("private-owned-index", [child], [[0.5]], encoder, 7, binding, scope)
    legacy = dict(id=str(uuid4()), evidence=dict(scope=dict(revision_id=version, kb_id=scope["kb_id"])))
    adapter.write("legacy-owned-index", [legacy], [[0.25]], encoder, 9)
    assert [item["timeout"] for item in made] == [8.0, 3.25, 0.125]
    assert made[0].get("check_compatibility", True) is True
    assert all(item["check_compatibility"] is False for item in made[1:])
    assert all(item["verify"] is TLS_CONTEXT and item["trust_env"] is False for item in made)
    assert TLS_CONTEXT.verify_mode == ssl.CERT_REQUIRED and TLS_CONTEXT.check_hostname is True
    assert closed == made[1:]
    assert all(item[3] == dict(wait=True) for item in writes)
    point = writes[0][2][0]
    assert str(point.id) == child_id
    assert point.payload == module.child_payload(child, binding, scope)
    assert point.vector["dense"] == [0.5]
    assert point.vector["bm25"].indices == [7] and point.vector["bm25"].values == [1.5]
    assert writes[1][2][0].payload == dict(unit_kind="legacy_span", version_id=version, kb_id=scope["kb_id"])


@pytest.mark.parametrize("stale", (False, True))
def test_expired_or_lost_ownership_rejects_before_constructing_or_writing(monkeypatch, stale):
    from citeweave.ingestion_state import StaleAttempt

    calls = []
    monkeypatch.setattr(module, "QdrantClient", lambda **kwargs: calls.append(kwargs))

    def expired(limit):
        if stale:
            raise StaleAttempt()
        raise TimeoutError("query_deadline_exhausted")

    monkeypatch.setattr(module, "network_timeout", expired)
    adapter = object.__new__(module.QdrantIndex)
    with pytest.raises(StaleAttempt if stale else TimeoutError):
        adapter.write_client()
    assert calls == []


def test_failed_upsert_closes_only_its_bounded_client(monkeypatch):
    clients, closed = [], []

    class Client:
        def __init__(self, **kwargs):
            clients.append(self)

        def upsert(self, *args, **kwargs):
            raise RuntimeError("local_write_failed")

        def close(self):
            closed.append(self)

    monkeypatch.setattr(module, "QdrantClient", Client)
    monkeypatch.setattr(module, "network_timeout", lambda limit: 0.5)
    adapter = module.QdrantIndex()
    encoder = SimpleNamespace(document_vector=lambda index: SimpleNamespace(indices=[0], values=[1.0]))
    chunk = dict(id=str(uuid4()), evidence=dict(scope=dict(revision_id=str(uuid4()), kb_id=str(uuid4()))))
    with pytest.raises(RuntimeError, match="local_write_failed"):
        adapter.write("owned-index", [chunk], [[1.0]], encoder, 0)
    assert len(clients) == 2 and closed == clients[1:]
