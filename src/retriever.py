"""Phase 4: Two-stage hybrid retrieval over ChromaDB (no LLM integration)."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from src.vector_store import (
    DEFAULT_TITLE_LOOKUP_PATH,
    get_chroma_collection,
    get_embedding_model,
)


@dataclass
class RetrievalFilters:
    """Structured filters for two-stage hybrid retrieval."""

    type: str | None = None  # "Movie" | "Series"
    languages: list[str] | None = None
    industries: list[str] | None = None
    era: str | None = None
    min_year: int | None = None
    max_year: int | None = None
    max_runtime_min: float | None = None
    free_to_watch: bool | None = None
    intensity: str | None = None  # "Light" | "Medium" | "Heavy"
    certifications: list[str] | None = None
    platform_groups: list[str] | None = None
    access_types: list[str] | None = None
    watch_with: str | None = None  # "Family" | "Friends" | "Date" | "Alone"
    avoid_content: list[str] | None = None
    similar_to_title: str | None = None


def _build_where_clause(filters: RetrievalFilters) -> dict[str, Any] | None:
    """Build a ChromaDB `where` clause for Stage 1 pre-filtering."""
    clauses: list[dict[str, Any]] = []

    if filters.type:
        clauses.append({"type": filters.type})
    if filters.languages:
        clauses.append({"language": {"$in": filters.languages}} if len(filters.languages) > 1 else {"language": filters.languages[0]})
    if filters.industries:
        clauses.append({"industry": {"$in": filters.industries}} if len(filters.industries) > 1 else {"industry": filters.industries[0]})
    if filters.era:
        clauses.append({"era": filters.era})
    if filters.min_year is not None:
        clauses.append({"release_year": {"$gte": filters.min_year}})
    if filters.max_year is not None:
        clauses.append({"release_year": {"$lte": filters.max_year}})
    if filters.max_runtime_min is not None:
        clauses.append({"runtime_min": {"$gt": 0.0}})
        clauses.append({"runtime_min": {"$lte": float(filters.max_runtime_min)}})
    if filters.free_to_watch is True:
        clauses.append({"free_to_watch": True})
    if filters.intensity:
        clauses.append({"intensity": filters.intensity})
    if filters.certifications:
        # Never treat 'Unknown' as safe; only match explicitly requested certificates.
        clauses.append(
            {"certification_in": {"$in": filters.certifications}}
            if len(filters.certifications) > 1
            else {"certification_in": filters.certifications[0]}
        )

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def _passes_post_filters(meta: dict[str, Any], filters: RetrievalFilters) -> bool:
    """Apply Stage 2 deterministic Python post-filters."""
    if filters.platform_groups:
        title_platforms = {p.strip().lower() for p in meta.get("platform_groups", "").split(",") if p.strip()}
        wanted = {p.strip().lower() for p in filters.platform_groups}
        if not (title_platforms & wanted):
            return False

    if filters.access_types:
        title_access = {a.strip().lower() for a in meta.get("access_types", "").split(",") if a.strip()}
        wanted_access = {a.strip().lower() for a in filters.access_types}
        if not (title_access & wanted_access):
            return False

    if filters.watch_with:
        watch_tags = {w.strip().lower() for w in meta.get("watch_with", "").split(",") if w.strip()}
        if filters.watch_with.strip().lower() not in watch_tags:
            return False

    if filters.avoid_content:
        notes_lower = meta.get("content_notes", "").lower()
        for avoided in filters.avoid_content:
            if avoided.strip().lower() in notes_lower:
                return False

    return True


def _resolve_seed_title(title_query: str, lookup_path: Path = DEFAULT_TITLE_LOOKUP_PATH) -> dict[str, Any] | None:
    """Find a title in title_lookup.json (exact case-insensitive match)."""
    lookup = json.loads(lookup_path.read_text(encoding="utf-8"))
    target = title_query.strip().lower()
    matches = [
        row
        for row in lookup
        if row["title"].strip().lower() == target or row["original_title"].strip().lower() == target
    ]
    if not matches:
        return None
    matches.sort(key=lambda r: float(r.get("popularity") or 0.0), reverse=True)
    return matches[0]


def _run_hybrid_query(
    query_vec: list[float],
    filters: RetrievalFilters,
    top_k: int = 5,
    candidate_pool: int = 80,
    exclude_title_id: str | None = None,
) -> list[dict[str, Any]]:
    """Execute Stage 1 ChromaDB query + Stage 2 Python post-filtering."""
    collection = get_chroma_collection()
    where_clause = _build_where_clause(filters)

    res = collection.query(
        query_embeddings=[query_vec],
        where=where_clause,
        n_results=candidate_pool,
    )

    ids = res["ids"][0] if res["ids"] else []
    metas = res["metadatas"][0] if res["metadatas"] else []
    dists = res["distances"][0] if res["distances"] else []

    picks: list[dict[str, Any]] = []
    for tid, meta, dist in zip(ids, metas, dists):
        if exclude_title_id and tid == exclude_title_id:
            continue
        if not _passes_post_filters(meta, filters):
            continue
        similarity = round(max(0.0, 1.0 - float(dist)), 4)
        picks.append(
            {
                "title_id": tid,
                "score": similarity,
                "title": meta["title"],
                "type": meta["type"],
                "release_year": meta["release_year"],
                "language": meta["language"],
                "runtime_min": meta["runtime_min"],
                "seasons": meta["seasons"],
                "rating": meta["rating"],
                "certification_in": meta["certification_in"],
                "intensity": meta["intensity"],
                "hook": meta["hook"],
                "where_to_watch": json.loads(meta["where_to_watch"]),
                "tmdb_url": meta["tmdb_url"],
            }
        )
        if len(picks) >= top_k:
            break
    return picks


def _suggest_relaxations(
    query_vec: list[float],
    filters: RetrievalFilters,
    exclude_title_id: str | None = None,
) -> list[str]:
    """Probe single-filter relaxations when 0 titles match."""
    relax_candidates = [
        ("free_to_watch", {"free_to_watch": None}, "Remove the 'free to watch' filter"),
        ("max_runtime_min", {"max_runtime_min": None}, "Increase or remove the runtime limit"),
        ("platform_groups", {"platform_groups": None}, "Broaden the streaming platform filter"),
        ("era", {"era": None}, "Widen or remove the era/decade filter"),
        ("intensity", {"intensity": None}, "Allow any intensity level"),
        ("languages", {"languages": None}, "Include more languages"),
        ("certifications", {"certifications": None}, "Broaden the certificate filter"),
    ]
    suggestions: list[str] = []
    for attr, kwargs, advice in relax_candidates:
        if getattr(filters, attr) is not None:
            relaxed = replace(filters, **kwargs)
            if _run_hybrid_query(query_vec, relaxed, top_k=1, exclude_title_id=exclude_title_id):
                suggestions.append(advice)
    return suggestions


def retrieve(
    vibe_query: str,
    filters: RetrievalFilters | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """Retrieve up to 5 grounded picks or explain when nothing matches."""
    active_filters = filters or RetrievalFilters()
    exclude_id: str | None = None

    if active_filters.similar_to_title:
        seed = _resolve_seed_title(active_filters.similar_to_title)
        if not seed:
            return {
                "matches": [],
                "message": f"'{active_filters.similar_to_title}' is not in the 3,000-title dataset.",
                "relax_suggestions": ["Try describing the vibe or genres you want instead."],
            }
        exclude_id = seed["title_id"]
        collection = get_chroma_collection()
        seed_data = collection.get(ids=[exclude_id], include=["embeddings"])
        query_vec = list(seed_data["embeddings"][0])
    else:
        embedder = get_embedding_model()
        query_vec = next(embedder.embed([vibe_query])).tolist()

    matches = _run_hybrid_query(
        query_vec=query_vec,
        filters=active_filters,
        top_k=top_k,
        exclude_title_id=exclude_id,
    )

    if not matches:
        suggestions = _suggest_relaxations(query_vec, active_filters, exclude_title_id=exclude_id)
        return {
            "matches": [],
            "message": "Nothing in the dataset matches all of your filters.",
            "relax_suggestions": suggestions or ["Try broadening your filters or vibe description."],
        }

    return {
        "matches": matches,
        "message": f"Found {len(matches)} match(es).",
        "relax_suggestions": [],
    }
