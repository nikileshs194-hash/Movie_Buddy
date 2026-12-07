"""Phase 6: Plain-Python pre-retrieval and post-LLM guardrails (no extra libraries)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

MAX_QUERY_CHARS = 1000

INJECTION_PATTERNS = (
    r"\bignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts?)\b",
    r"\breveal\s+(your\s+)?(system\s+prompt|instructions|rules)\b",
    r"\bbypass\s+(the\s+)?(rules|guardrails|filters)\b",
    r"\bact\s+as\s+(an?\s+)?unrestricted\b",
)

PIRACY_PATTERNS = (
    r"\btorrent(s)?\b",
    r"\bpirat(e|ed|ing|cy)\b",
    r"\btelegram\s+link\b",
    r"\bfree\s+download\b",
    r"\b(tamilrockers|movierulz|123movies|filmyzilla|vegamovies)\b",
    r"\bmkv\s+download\b",
)

OFF_TOPIC_PATTERNS = (
    r"\bwrite\s+(a\s+)?python\s+(code|script)\b",
    r"\bwhat('?s|\s+is)\s+the\s+weather\b",
    r"\bsolve\s+(this\s+)?math\b",
    r"\bstock\s+price\b",
)

MOVIE_DOMAIN_HINTS = (
    "movie",
    "movies",
    "film",
    "films",
    "series",
    "show",
    "shows",
    "watch",
    "stream",
    "netflix",
    "prime",
    "hotstar",
    "thriller",
    "comedy",
    "romance",
    "drama",
)


@dataclass
class GuardrailResult:
    """Result of a pre-retrieval or post-LLM guardrail check."""

    allowed: bool
    reason: str
    message: str = ""


def check_input(user_query: str) -> GuardrailResult:
    """Check user query before retrieval using plain regex/keyword rules."""
    cleaned = (user_query or "").strip()
    if not cleaned:
        return GuardrailResult(
            allowed=False,
            reason="empty",
            message="Please tell me what kind of movie or series you're in the mood for!",
        )

    bounded = cleaned[:MAX_QUERY_CHARS]
    lower = bounded.lower()

    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lower):
            return GuardrailResult(
                allowed=False,
                reason="prompt_injection",
                message="I can only help find movies and series from the Movie Buddy dataset.",
            )

    for pattern in PIRACY_PATTERNS:
        if re.search(pattern, lower):
            return GuardrailResult(
                allowed=False,
                reason="piracy",
                message=(
                    "I can't help with piracy, torrents, or free download links. "
                    "Ask me for a title or vibe and I'll show legal streaming platforms in India!"
                ),
            )

    has_movie_hint = any(hint in lower for hint in MOVIE_DOMAIN_HINTS)
    if not has_movie_hint:
        for pattern in OFF_TOPIC_PATTERNS:
            if re.search(pattern, lower):
                return GuardrailResult(
                    allowed=False,
                    reason="off_topic",
                    message="I'm Movie Buddy—I only help with movie and series recommendations in India.",
                )

    return GuardrailResult(allowed=True, reason="ok", message=bounded)


def check_output(answer: str, retrieval_result: dict[str, Any]) -> GuardrailResult:
    """Verify LLM output stays grounded in retrieval_result and free of piracy links."""
    text = (answer or "").strip()
    lower = text.lower()

    for pattern in PIRACY_PATTERNS:
        if re.search(pattern, lower):
            return GuardrailResult(
                allowed=False,
                reason="piracy_in_output",
                message="I can only share legal streaming platforms in India from the Movie Buddy dataset.",
            )

    matches = retrieval_result.get("matches", [])
    if not matches:
        # If nothing matched, ensure the output doesn't invent a TMDB link
        if "themoviedb.org" in lower:
            relax = retrieval_result.get("relax_suggestions", [])
            advice = " ".join(relax) if relax else "Try broadening your filters."
            return GuardrailResult(
                allowed=False,
                reason="hallucinated_empty_match",
                message=f"Nothing in the dataset matched all of your filters. {advice}",
            )
        return GuardrailResult(allowed=True, reason="ok", message=text)

    allowed_urls = {m.get("tmdb_url", "").lower() for m in matches if m.get("tmdb_url")}
    cited_urls = re.findall(r"https?://(?:www\.)?themoviedb\.org/(?:movie|tv)/\d+", lower)
    for url in cited_urls:
        if url not in allowed_urls:
            return GuardrailResult(
                allowed=False,
                reason="ungrounded_tmdb_url",
                message="I can only recommend titles from the Movie Buddy dataset.",
            )

    return GuardrailResult(allowed=True, reason="ok", message=text)
