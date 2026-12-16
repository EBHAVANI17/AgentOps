"""
Embedding providers for Phase D memory + RAG.

`Embedder` protocol. `DeterministicHashEmbedder` — REAL, offline, verified:
hashes token bags into a fixed-dim unit vector (no model, no network). Pluggable
provider (e.g. SARVAM/OpenAI embeddings) optional; NOT required.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol, runtime_checkable

__all__ = ["Embedder", "DeterministicHashEmbedder", "embed_text"]

_TOKEN_RE = re.compile(r"[a-z0-9]+")


@runtime_checkable
class Embedder(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]: ...


class DeterministicHashEmbedder:
    """Deterministic, dependency-free bag-of-tokens hashing embedder. Unit-normalized."""

    def __init__(self, dim: int = 256) -> None:
        if dim < 8:
            raise ValueError("dim too small")
        self.dim = dim

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for tok in _TOKEN_RE.findall((text or "").lower()):
            h = int.from_bytes(hashlib.sha256(tok.encode("utf-8")).digest()[:8], "big")
            idx = h % self.dim
            sign = 1.0 if (h >> 63) & 1 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]


def embed_text(text: str, embedder: Embedder | None = None) -> list[float]:
    return (embedder or DeterministicHashEmbedder()).embed(text)


class OpenAICompatibleEmbedder:
    """
    REAL embedding provider: any OpenAI-compatible `embeddings.create` endpoint
    (OpenAI `text-embedding-3-*`, local vLLM, Text-Embeddings-Inference, etc.).

    Constructs its own `openai.OpenAI` client (api_key + base_url). Unit-normalizes.
    `dim` must match `memory_records.embedding vector(N)`. NOT used by default;
    NOT verified offline here (needs network + a real embedding model).

    HONESTY NOTE: app.llm.client (SARVAM) is chat-only here; SARVAM embeddings
    model name not verified (`embeddings.create` returned 404 for a guessed
    name). This class is provider-agnostic; verify your endpoint/model.
    """

    def __init__(self, *, api_key: str, model: str, base_url: str | None = None, dim: int, timeout_seconds: float = 60.0) -> None:
        self.dim = dim
        self._model = model
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout_seconds, max_retries=3)

    def embed(self, text: str) -> list[float]:
        resp = self._client.embeddings.create(model=self._model, input=text or "")
        vec = list(resp.data[0].embedding)
        if len(vec) != self.dim:
            raise ValueError(f"Embedding dim {len(vec)} != declared dim {self.dim}; memory_records.embedding vector(N) must match.")
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        return [x / norm for x in vec]
