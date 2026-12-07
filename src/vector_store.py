"""Phase 3: Embed chunks with FastEmbed (BAAI/bge-small-en-v1.5 ONNX) and persist in ChromaDB."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import chromadb
from fastembed import TextEmbedding

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHUNKS_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.json"
DEFAULT_CHROMA_DIR = PROJECT_ROOT / "data" / "chroma"
DEFAULT_TITLE_LOOKUP_PATH = PROJECT_ROOT / "data" / "processed" / "title_lookup.json"

EMBEDDING_MODEL_NAME = "BAAI/bge-small-en-v1.5"
COLLECTION_NAME = "movie_buddy_titles"


def get_embedding_model(model_name: str = EMBEDDING_MODEL_NAME) -> TextEmbedding:
    """Load the FastEmbed ONNX embedding model on CPU."""
    return TextEmbedding(model_name=model_name)


def get_chroma_collection(
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
) -> chromadb.Collection:
    """Open or create the persistent ChromaDB collection using cosine similarity."""
    chroma_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def build_title_lookup(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Create a lightweight lookup list for 'more like <title>' resolution."""
    lookup: list[dict[str, Any]] = []
    for chunk in chunks:
        meta = chunk["metadata"]
        lookup.append(
            {
                "title_id": meta["title_id"],
                "title": meta["title"],
                "original_title": meta["original_title"],
                "type": meta["type"],
                "release_year": meta["release_year"],
                "popularity": meta["popularity"],
            }
        )
    return lookup


def _dir_size_mb(path: Path) -> float:
    """Compute total disk size of a directory in megabytes."""
    total_bytes = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return round(total_bytes / (1024 * 1024), 2)


def run_phase3(
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    chroma_dir: Path = DEFAULT_CHROMA_DIR,
    title_lookup_path: Path = DEFAULT_TITLE_LOOKUP_PATH,
    batch_size: int = 250,
) -> dict[str, Any]:
    """Embed all chunks with FastEmbed and persist them + metadata in data/chroma."""
    chunks = json.loads(chunks_path.read_text(encoding="utf-8"))
    embedder = get_embedding_model()
    collection = get_chroma_collection(chroma_dir=chroma_dir)

    documents = [c["document"] for c in chunks]
    t0 = time.perf_counter()
    embeddings = [vec.tolist() for vec in embedder.embed(documents, batch_size=64)]
    embed_seconds = round(time.perf_counter() - t0, 2)

    for start in range(0, len(chunks), batch_size):
        end = start + batch_size
        batch_chunks = chunks[start:end]
        collection.upsert(
            ids=[c["id"] for c in batch_chunks],
            embeddings=embeddings[start:end],
            documents=[c["document"] for c in batch_chunks],
            metadatas=[c["metadata"] for c in batch_chunks],
        )

    lookup = build_title_lookup(chunks)
    title_lookup_path.write_text(json.dumps(lookup, ensure_ascii=False, indent=2), encoding="utf-8")

    # Warm similarity query benchmark
    sample_query = "lighthearted comedy about college friendship"
    q_vec = next(embedder.embed([sample_query])).tolist()
    q_t0 = time.perf_counter()
    sample_res = collection.query(query_embeddings=[q_vec], n_results=3)
    query_ms = round((time.perf_counter() - q_t0) * 1000, 2)

    sample_hits = [
        {
            "title_id": m["title_id"],
            "title": m["title"],
            "language": m["language"],
            "release_year": m["release_year"],
            "rating": m["rating"],
        }
        for m in sample_res["metadatas"][0]
    ]

    return {
        "collection_count": collection.count(),
        "chroma_dir": str(chroma_dir),
        "chroma_size_mb": _dir_size_mb(chroma_dir),
        "embed_seconds": embed_seconds,
        "warm_query_ms": query_ms,
        "sample_hits": sample_hits,
    }


if __name__ == "__main__":
    summary = run_phase3()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
