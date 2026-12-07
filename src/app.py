"""Phase 7: Lightweight FastAPI server connecting ui/index.html to Movie Buddy."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from src.generator import generate_response
from src.guardrails import check_input, check_output
from src.query_parser import parse_query
from src.retriever import retrieve
from src.vector_store import get_chroma_collection, get_embedding_model

PROJECT_ROOT = Path(__file__).resolve().parent.parent
UI_INDEX_PATH = PROJECT_ROOT / "ui" / "index.html"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Preload FastEmbed ONNX and ChromaDB once at startup for < 5s warm latency."""
    get_embedding_model()
    get_chroma_collection()
    yield


app = FastAPI(title="Movie Buddy", lifespan=lifespan)


class ChatRequest(BaseModel):
    query: str


def _format_card(match: dict[str, Any], user_query: str) -> dict[str, Any]:
    """Format a retrieved match into the exact card schema expected by ui/index.html."""
    if match["type"] == "Series":
        seasons = match.get("seasons") or 0
        duration = f"{seasons} Season{'s' if seasons != 1 else ''}" if seasons else "Series"
    else:
        rt = match.get("runtime_min") or 0
        duration = f"{int(rt)} min" if rt else "Movie"

    watch_badges = [
        f"{w['platform_group']} • {w['access_type']} • as of {w['as_of']}"
        for w in match.get("where_to_watch", [])[:4]
    ]

    return {
        "title": match["title"],
        "originalTitle": "",
        "rating": f"★ {match['rating']} / 10",
        "cert": match["certification_in"],
        "type": match["type"],
        "year": str(match["release_year"]),
        "language": match["language"],
        "duration": duration,
        "hook": match["hook"],
        "why": f"Matches your vibe ({match['intensity']} intensity, score {match['score']}).",
        "watch": watch_badges or ["Check TMDB for India availability"],
        "tmdbUrl": match["tmdb_url"],
    }


@app.get("/")
def serve_ui() -> FileResponse:
    """Serve the Google Stitch single-page UI."""
    return FileResponse(UI_INDEX_PATH)


@app.get("/health")
def health() -> dict[str, str]:
    """Render health check endpoint."""
    return {"status": "ok"}


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    """Run input guardrail -> hybrid retrieval -> Groq generation -> output guardrail."""
    g_in = check_input(req.query)
    if not g_in.allowed:
        return {
            "query": req.query,
            "answer": g_in.message,
            "items": [],
            "relax_suggestions": [],
            "blocked": True,
        }

    filters = parse_query(g_in.message)
    ret = retrieve(g_in.message, filters=filters, top_k=5)
    items = [_format_card(m, g_in.message) for m in ret["matches"]]

    answer = ret["message"]
    try:
        raw_answer = generate_response(g_in.message, ret)
        g_out = check_output(raw_answer, ret)
        if g_out.allowed and g_out.message:
            answer = g_out.message
    except Exception:
        # Graceful fallback if Groq free tier is rate-limited or unconfigured
        if not items and ret.get("relax_suggestions"):
            answer = f"{ret['message']} Try: {'; '.join(ret['relax_suggestions'])}."

    return {
        "query": g_in.message,
        "answer": answer,
        "items": items,
        "relax_suggestions": ret.get("relax_suggestions", []),
        "blocked": False,
    }
