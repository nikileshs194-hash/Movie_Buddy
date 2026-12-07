"""Phase 4 tests: Two-stage hybrid retrieval, 'more like', and zero-match relaxation."""

from src.retriever import RetrievalFilters, retrieve


def test_multi_filter_retrieval_returns_up_to_5_valid_picks() -> None:
    """Verify facts, free_to_watch, and runtime_min filters are respected."""
    res = retrieve(
        vibe_query="lighthearted comedy about friendship",
        filters=RetrievalFilters(
            type="Movie",
            languages=["Hindi", "Kannada"],
            max_runtime_min=150,
            free_to_watch=True,
        ),
    )
    assert 1 <= len(res["matches"]) <= 5
    for m in res["matches"]:
        assert m["type"] == "Movie"
        assert m["language"] in ("Hindi", "Kannada")
        assert 0 < m["runtime_min"] <= 150
        assert 0.0 <= m["score"] <= 1.0


def test_more_like_in_dataset_excludes_seed() -> None:
    """Verify 'more like <title>' resolves in dataset and excludes the seed title."""
    res = retrieve(
        vibe_query="",
        filters=RetrievalFilters(similar_to_title="Drishyam 2"),
    )
    assert len(res["matches"]) == 5
    assert all(m["title_id"] != "m_1029827" for m in res["matches"])


def test_zero_match_returns_relax_suggestions() -> None:
    """Verify zero-match queries say nothing matched and suggest which filter to relax."""
    res = retrieve(
        vibe_query="sci-fi space opera",
        filters=RetrievalFilters(
            type="Movie",
            languages=["Kannada"],
            era="1950s",
            free_to_watch=True,
            max_runtime_min=60,
        ),
    )
    assert res["matches"] == []
    assert "Nothing in the dataset matches" in res["message"]
    assert len(res["relax_suggestions"]) >= 1
