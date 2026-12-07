"""Phase 5 tests: Groq generation config, prompt grounding, and 2 scenario checks."""

from types import SimpleNamespace
from unittest.mock import MagicMock

from src.generator import (
    GROQ_MODEL,
    MAX_TOKENS,
    TEMPERATURE,
    generate_response,
)
from src.retriever import RetrievalFilters, retrieve


def _mock_groq_client(reply_text: str) -> MagicMock:
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=reply_text))]
    )
    return client


def test_groq_model_and_params() -> None:
    """Verify openai/gpt-oss-20b, temperature=0.2, and max_tokens=500."""
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert TEMPERATURE == 0.2
    assert MAX_TOKENS == 500


def test_scenario_1_grounded_family_thriller() -> None:
    """Scenario 1: Grounded retrieval -> Groq call uses exact retrieved titles."""
    retrieval_res = retrieve(
        vibe_query="suspenseful family thriller mystery",
        filters=RetrievalFilters(type="Movie", languages=["Hindi", "Malayalam"], watch_with="Family"),
        top_k=3,
    )
    assert len(retrieval_res["matches"]) >= 1
    mock_client = _mock_groq_client("1. Rorschach (2022) - JioHotstar (Free with ads, as of 2026-11-21)")

    output = generate_response("Suggest a family thriller in Hindi or Malayalam", retrieval_res, client=mock_client)
    assert "Rorschach" in output

    call_kwargs = mock_client.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "openai/gpt-oss-20b"
    assert call_kwargs["temperature"] == 0.2
    assert call_kwargs["max_tokens"] == 500


def test_scenario_2_empty_match_passes_relax_suggestions() -> None:
    """Scenario 2: Zero-match retrieval passes empty results + relax_suggestions to Groq."""
    retrieval_res = retrieve(
        vibe_query="sci-fi space opera",
        filters=RetrievalFilters(type="Movie", languages=["Kannada"], era="1950s", free_to_watch=True),
    )
    assert retrieval_res["matches"] == []
    mock_client = _mock_groq_client("Nothing in the dataset matched all filters. Try removing free_to_watch.")

    output = generate_response("1950s Kannada sci-fi free to watch", retrieval_res, client=mock_client)
    assert "Nothing in the dataset" in output
    sent_user_msg = mock_client.chat.completions.create.call_args.kwargs["messages"][1]["content"]
    assert '"retrieved_results": []' in sent_user_msg
    assert '"relax_suggestions"' in sent_user_msg
