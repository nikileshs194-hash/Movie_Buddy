"""Phase 2: Entity-level chunking (1 document per title) with ChromaDB-compatible metadata."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_JOINED_PATH = PROJECT_ROOT / "data" / "processed" / "titles_joined.json"
DEFAULT_CHUNKS_PATH = PROJECT_ROOT / "data" / "processed" / "chunks.json"

INT_FIELDS = ("release_year", "seasons", "episodes", "vote_count")
FLOAT_FIELDS = ("runtime_min", "binge_hours", "rating", "popularity")
BOOL_FIELDS = ("free_to_watch",)
STR_FIELDS = (
    "title_id",
    "type",
    "title",
    "original_title",
    "language",
    "industry",
    "origin_country",
    "era",
    "length_bucket",
    "status",
    "certification_in",
    "genres",
    "mood",
    "themes",
    "intensity",
    "watch_with",
    "content_notes",
    "hook",
    "overview",
    "director_or_creator",
    "top_cast",
    "streaming_in",
    "watch_page_url",
    "poster_url",
    "tmdb_url",
    "imdb_url",
    "data_as_of",
)


def build_chunk(record: dict[str, Any]) -> dict[str, Any]:
    """Convert one joined title record into a ChromaDB-ready chunk."""
    metadata: dict[str, str | int | float | bool] = {}

    for field in STR_FIELDS:
        val = record.get(field)
        metadata[field] = "" if val is None else str(val)

    for field in INT_FIELDS:
        val = record.get(field)
        metadata[field] = 0 if val is None else int(val)

    for field in FLOAT_FIELDS:
        val = record.get(field)
        metadata[field] = 0.0 if val is None else float(val)

    for field in BOOL_FIELDS:
        metadata[field] = bool(record.get(field, False))

    wtw = record.get("where_to_watch", [])
    platform_groups = sorted({entry["platform_group"] for entry in wtw if entry.get("platform_group")})
    access_types = sorted({entry["access_type"] for entry in wtw if entry.get("access_type")})

    metadata["platform_groups"] = ", ".join(platform_groups)
    metadata["access_types"] = ", ".join(access_types)
    metadata["where_to_watch"] = json.dumps(wtw, ensure_ascii=False)

    return {
        "id": metadata["title_id"],
        "document": str(record.get("search_text") or "").strip(),
        "metadata": metadata,
    }


def run_phase2(
    joined_path: Path = DEFAULT_JOINED_PATH,
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
) -> list[dict[str, Any]]:
    """Build 1-document-per-title chunks and save them to data/processed/chunks.json."""
    records = json.loads(joined_path.read_text(encoding="utf-8"))
    chunks = [build_chunk(rec) for rec in records]

    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    chunks_path.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    return chunks


if __name__ == "__main__":
    all_chunks = run_phase2()
    print(f"Total chunks saved: {len(all_chunks)}")
    movie_sample = next(c for c in all_chunks if c["metadata"]["type"] == "Movie")
    series_sample = next(c for c in all_chunks if c["metadata"]["type"] == "Series")
    print("\n=== Sample Chunk 1 (Movie) ===")
    print(json.dumps(movie_sample, ensure_ascii=False, indent=2))
    print("\n=== Sample Chunk 2 (Series) ===")
    print(json.dumps(series_sample, ensure_ascii=False, indent=2))
