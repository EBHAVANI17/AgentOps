"""Real embedding provider wiring (interface verified offline; network NOT verified)."""

from __future__ import annotations

import pytest

from app.memory.embeddings import DeterministicHashEmbedder, OpenAICompatibleEmbedder, embed_text


def test_openai_compatible_embedder_offline_with_stub(monkeypatch):
    emb = OpenAICompatibleEmbedder(api_key="x", model="m", base_url="http://localhost", dim=3)

    class _Data:
        def __init__(self, embedding): self.embedding = embedding

    class _Resp:
        def __init__(self, embedding): self.data = [_Data(embedding)]

    class _Embeddings:
        def create(self, model, input):  # noqa: ANN001
            assert model == "m"
            return _Resp([3.0, 0.0, 4.0])

    class _Client:
        embeddings = _Embeddings()

    monkeypatch.setattr(emb, "_client", _Client())
    v = emb.embed("hello")
    assert len(v) == 3
    n = sum(x * x for x in v) ** 0.5
    assert abs(n - 1.0) < 1e-6  # unit normalized
    assert v == [0.6, 0.0, 0.8]


def test_dim_mismatch_rejected(monkeypatch):
    emb = OpenAICompatibleEmbedder(api_key="x", model="m", base_url="http://localhost", dim=3)

    class _Data:
        def __init__(self, embedding): self.embedding = embedding

    class _Embeddings:
        def create(self, model, input):  # noqa: ANN001
            return type("R", (), {"data": [_Data([1.0, 2.0])]})()

    class _Client:
        embeddings = _Embeddings()

    monkeypatch.setattr(emb, "_client", _Client())
    with pytest.raises(ValueError):
        emb.embed("x")


def test_default_offline_embedder_still_available():
    e = DeterministicHashEmbedder(dim=256)
    v = embed_text("hello", e)
    assert len(v) == 256
    assert abs(sum(x * x for x in v) - 1.0) < 1e-6
