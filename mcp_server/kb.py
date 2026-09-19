"""Local, sovereign knowledge base on ChromaDB (persistent, embedded). Playbooks are chunked by H2 heading."""
from __future__ import annotations

import os
import re
from pathlib import Path

CHROMA_PATH = os.getenv("CHROMA_PATH", "./chroma")
KB_DIR = Path(os.getenv("KB_DIR", "./data/kb"))
COLLECTION = "travel_kb"


def _embedding_function():
    """Default: Chroma's bundled MiniLM (downloaded once). Sovereign/air-gapped: set OLLAMA_URL to use local Ollama embeddings."""
    url = os.getenv("OLLAMA_URL")
    if not url:
        return None
    import httpx
    from chromadb.api.types import EmbeddingFunction

    class OllamaEmbedding(EmbeddingFunction):
        def __init__(self, base: str, model: str):
            self.base, self.model = base.rstrip("/"), model

        def __call__(self, input):  # noqa: A002 - signature required by Chroma
            r = httpx.post(f"{self.base}/api/embed", json={"model": self.model, "input": list(input)}, timeout=120)
            r.raise_for_status()
            return r.json()["embeddings"]

        @staticmethod
        def name() -> str:
            return "reroute-ollama"

    return OllamaEmbedding(url, os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text"))


def _collection():
    import chromadb  # lazy: keeps unit tests light
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    ef = _embedding_function()
    kwargs = {"embedding_function": ef} if ef else {}
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"}, **kwargs)


def chunk_markdown(text: str) -> list[tuple[str, str]]:
    """Split on '## ' headings -> [(heading, body)]."""
    parts = re.split(r"^##\s+", text, flags=re.M)
    title = parts[0].strip().splitlines()[0].lstrip("# ").strip() if parts[0].strip() else "untitled"
    chunks = []
    for p in parts[1:]:
        head, _, body = p.partition("\n")
        chunks.append((f"{title} / {head.strip()}", body.strip()))
    return [(h, b) for h, b in chunks if b]


def ingest(kb_dir: Path = KB_DIR) -> int:
    col = _collection()
    ids, docs, metas = [], [], []
    for path in sorted(kb_dir.glob("*.md")):
        for i, (heading, body) in enumerate(chunk_markdown(path.read_text(encoding="utf-8"))):
            ids.append(f"{path.stem}-{i}")
            docs.append(f"{heading}\n{body}")
            metas.append({"source": path.name, "section": heading})
    if ids:
        col.upsert(ids=ids, documents=docs, metadatas=metas)
    return len(ids)


def search(query: str, top_k: int = 3) -> list[dict]:
    col = _collection()
    if col.count() == 0:
        return []
    res = col.query(query_texts=[query], n_results=max(1, min(top_k, 8)))
    out = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        out.append({
            "source": meta["source"],
            "section": meta["section"],
            "relevance": round(1 - dist, 3),
            "excerpt": doc[:700],
        })
    return out
