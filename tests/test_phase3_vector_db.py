"""Phase 3 tests: FastEmbed BGE-small + persistent ChromaDB in data/chroma."""

import json
import time

from src.vector_store import (
    COLLECTION_NAME,
    DEFAULT_CHROMA_DIR,
    DEFAULT_TITLE_LOOKUP_PATH,
    get_chroma_collection,
    get_embedding_model,
)


def test_chroma_collection_exists_with_3000_records() -> None:
    """Verify data/chroma exists and holds all 3,000 embedded chunks."""
    assert DEFAULT_CHROMA_DIR.is_dir(), "data/chroma directory is missing"
    collection = get_chroma_collection()
    assert collection.name == COLLECTION_NAME
    assert collection.count() == 3000


def test_title_lookup_exists_and_matches_count() -> None:
    """Verify lightweight title_lookup.json exists with 3,000 entries."""
    assert DEFAULT_TITLE_LOOKUP_PATH.is_file()
    lookup = json.loads(DEFAULT_TITLE_LOOKUP_PATH.read_text(encoding="utf-8"))
    assert len(lookup) == 3000


def test_metadata_and_query_latency() -> None:
    """Verify metadata is persisted and a warm similarity query runs under 200 ms."""
    embedder = get_embedding_model()
    collection = get_chroma_collection()

    q_vec = next(embedder.embed(["feel good friendship comedy"])).tolist()
    t0 = time.perf_counter()
    res = collection.query(
        query_embeddings=[q_vec],
        where={"language": "Hindi"},
        n_results=5,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000

    assert len(res["ids"][0]) == 5
    for meta in res["metadatas"][0]:
        assert meta["language"] == "Hindi"
        assert "where_to_watch" in meta and "tmdb_url" in meta
    assert elapsed_ms < 200, f"Warm query took {elapsed_ms:.1f} ms"
