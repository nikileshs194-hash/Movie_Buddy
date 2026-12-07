"""Phase 2 chunking tests covering entity-level chunks and ChromaDB metadata rules."""

import json

from src.chunker import DEFAULT_CHUNKS_PATH


def test_chunks_file_exists_and_has_3000_unique_ids() -> None:
    """Verify all 3,000 titles are saved as unique chunks."""
    assert DEFAULT_CHUNKS_PATH.is_file(), "data/processed/chunks.json is missing"
    chunks = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))
    assert len(chunks) == 3000
    assert len({c["id"] for c in chunks}) == 3000


def test_chunks_fit_embedding_window_and_are_non_empty() -> None:
    """EC-DATA-06: Every chunk has non-empty search_text within BGE-small 512-token window."""
    chunks = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))
    for chunk in chunks:
        doc = chunk["document"]
        assert isinstance(doc, str) and len(doc) > 0
        assert len(doc.split()) <= 350


def test_chunk_metadata_is_chromadb_compatible() -> None:
    """EC-DATA-07: Metadata contains only str, int, float, or bool values (no None/list/dict)."""
    chunks = json.loads(DEFAULT_CHUNKS_PATH.read_text(encoding="utf-8"))
    allowed_types = (str, int, float, bool)
    for chunk in chunks:
        meta = chunk["metadata"]
        assert isinstance(meta, dict)
        for key, val in meta.items():
            assert isinstance(val, allowed_types), f"{chunk['id']}.{key} has invalid type {type(val)}"
        assert "where_to_watch" in meta and isinstance(meta["where_to_watch"], str)
        wtw_parsed = json.loads(meta["where_to_watch"])
        assert isinstance(wtw_parsed, list) and len(wtw_parsed) >= 1
