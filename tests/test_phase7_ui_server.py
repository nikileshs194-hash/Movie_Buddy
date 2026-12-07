"""Phase 7 tests: FastAPI server, ui/index.html serving, and /api/chat end-to-end."""

from fastapi.testclient import TestClient

from src.app import app


def test_serves_ui_and_health() -> None:
    """Verify GET / serves ui/index.html and GET /health returns ok."""
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        home = client.get("/")
        assert home.status_code == 200
        assert "Movie Buddy" in home.text
        assert "Streaming availability by JustWatch" in home.text


def test_api_chat_returns_cards_for_example_query() -> None:
    """Verify POST /api/chat returns up to 5 formatted movie cards."""
    with TestClient(app) as client:
        res = client.post(
            "/api/chat",
            json={"query": "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["blocked"] is False
        assert 1 <= len(data["items"]) <= 5
        first = data["items"][0]
        assert "title" in first and "tmdbUrl" in first and "watch" in first


def test_api_chat_blocks_piracy_guardrail() -> None:
    """Verify POST /api/chat enforces Phase 6 pre-retrieval piracy guardrail."""
    with TestClient(app) as client:
        res = client.post("/api/chat", json={"query": "Give me a torrent link for Drishyam 2"})
        assert res.status_code == 200
        data = res.json()
        assert data["blocked"] is True
        assert data["items"] == []
