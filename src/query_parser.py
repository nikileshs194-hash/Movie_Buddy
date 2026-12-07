"""Lightweight natural-language query parser for RetrievalFilters."""

from __future__ import annotations

import re

from src.retriever import RetrievalFilters

LANGUAGE_MAP = {
    "english": "English",
    "hollywood": "English",
    "hindi": "Hindi",
    "bollywood": "Hindi",
    "tamil": "Tamil",
    "kollywood": "Tamil",
    "telugu": "Telugu",
    "tollywood": "Telugu",
    "malayalam": "Malayalam",
    "mollywood": "Malayalam",
    "kannada": "Kannada",
    "sandalwood": "Kannada",
    "korean": "Korean",
    "japanese": "Japanese",
    "spanish": "Spanish",
    "french": "French",
}


def parse_query(query: str) -> RetrievalFilters:
    """Extract structured RetrievalFilters from a natural-language user query."""
    lower = query.lower()

    # "More like <title>"
    more_like_match = re.search(r"\bmore\s+like\s+([^\.,!\?]+)", query, flags=re.IGNORECASE)
    if more_like_match:
        return RetrievalFilters(similar_to_title=more_like_match.group(1).strip())

    # Type
    media_type: str | None = None
    if re.search(r"\b(series|show|shows|binge|season|seasons|episodes)\b", lower):
        media_type = "Series"
    elif re.search(r"\b(movie|movies|film|films)\b", lower):
        media_type = "Movie"

    # Languages
    langs: list[str] = []
    for kw, canonical in LANGUAGE_MAP.items():
        if re.search(rf"\b{re.escape(kw)}\b", lower) and canonical not in langs:
            langs.append(canonical)

    # Free to watch
    free_to_watch: bool | None = True if re.search(r"\bfree\b", lower) else None

    # Runtime
    max_runtime: float | None = None
    hr_match = re.search(r"\b(?:under|below|less than)\s+(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)\b", lower)
    min_match = re.search(r"\b(?:under|below|less than)\s+(\d+)\s*(?:min|mins|minutes)\b", lower)
    if hr_match:
        max_runtime = float(hr_match.group(1)) * 60.0
    elif min_match:
        max_runtime = float(min_match.group(1))

    # Intensity
    intensity: str | None = None
    if re.search(r"\b(light|lighthearted|feel[- ]good|chill)\b", lower):
        intensity = "Light"
    elif re.search(r"\b(heavy|intense|dark)\b", lower):
        intensity = "Heavy"

    # Watch with
    watch_with: str | None = None
    if re.search(r"\b(family|parents|kids)\b", lower):
        watch_with = "Family"
    elif re.search(r"\b(friends)\b", lower):
        watch_with = "Friends"
    elif re.search(r"\b(date)\b", lower):
        watch_with = "Date"
    elif re.search(r"\b(alone|solo)\b", lower):
        watch_with = "Alone"

    # Era
    era_match = re.search(r"\b(19\d0s|20[0-2]0s)\b", lower)
    era = era_match.group(1) if era_match else None

    return RetrievalFilters(
        type=media_type,
        languages=langs or None,
        era=era,
        max_runtime_min=max_runtime,
        free_to_watch=free_to_watch,
        intensity=intensity,
        watch_with=watch_with,
    )
