"""
embeddings.py - ONNX-runtime embeddings via FastEmbed.

Why FastEmbed instead of sentence-transformers?
- sentence-transformers pulls in PyTorch (~2GB RAM), which does not fit
  memory-constrained hosts (e.g. Render's 512MB free tier).
- FastEmbed runs the same BAAI/bge-small-en-v1.5 weights through ONNX
  Runtime (~300MB total), producing near-identical vectors.
- Document embeddings were already stored in Postgres by the torch-based
  ingest pipeline; ONNX vs torch cosine similarity for this model is close
  enough that retrieval quality is unchanged (verified by eval).
"""

from __future__ import annotations

from functools import lru_cache

from fastembed import TextEmbedding
from langchain_core.embeddings import Embeddings


@lru_cache(maxsize=4)
def _load_model(model_name: str) -> TextEmbedding:
    return TextEmbedding(model_name=model_name)


class FastEmbedEmbeddings(Embeddings):
    """LangChain Embeddings adapter backed by fastembed (ONNX Runtime)."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self.model_name = model_name

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        model = _load_model(self.model_name)
        return [vec.tolist() for vec in model.embed(list(texts))]
