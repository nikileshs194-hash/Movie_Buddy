"""Phase 1 unit & data-quality tests covering EC-DATA-01 through EC-DATA-05."""

import json
from pathlib import Path

import pandas as pd

from src.data_loader import DEFAULT_OUTPUT_DIR


def test_processed_files_exist() -> None:
    """Verify all processed artifacts exist in data/processed."""
    for fname in (
        "titles_cleaned.csv",
        "where_to_watch_cleaned.csv",
        "data_dictionary.csv",
        "sources_and_credits.csv",
        "titles_joined.json",
    ):
        assert (DEFAULT_OUTPUT_DIR / fname).is_file(), f"Missing processed file: {fname}"


def test_row_counts_and_no_duplicates() -> None:
    """EC-DATA-05: 3,000 unique titles and 8,886 where-to-watch rows."""
    titles = pd.read_csv(DEFAULT_OUTPUT_DIR / "titles_cleaned.csv")
    wtw = pd.read_csv(DEFAULT_OUTPUT_DIR / "where_to_watch_cleaned.csv")
    joined = json.loads((DEFAULT_OUTPUT_DIR / "titles_joined.json").read_text(encoding="utf-8"))

    assert len(titles) == 3000
    assert titles["title_id"].nunique() == 3000
    assert len(wtw) == 8886
    assert len(joined) == 3000


def test_certification_normalized_to_unknown() -> None:
    """EC-DATA-01 & EC-DATA-02: No null or untrimmed certification_in values."""
    titles = pd.read_csv(DEFAULT_OUTPUT_DIR / "titles_cleaned.csv", keep_default_na=False)
    certs = titles["certification_in"].tolist()
    assert "" not in certs
    assert "UA " not in certs
    assert certs.count("Unknown") == 1226


def test_length_bucket_no_nulls() -> None:
    """EC-DATA-03: Null length_bucket values are mapped to 'Unknown'."""
    titles = pd.read_csv(DEFAULT_OUTPUT_DIR / "titles_cleaned.csv", keep_default_na=False)
    assert "" not in titles["length_bucket"].tolist()
    assert titles["length_bucket"].tolist().count("Unknown") == 285


def test_where_to_watch_uses_platform_group() -> None:
    """EC-DATA-04: Joined where_to_watch entries expose platform_group, access_type, as_of."""
    joined = json.loads((DEFAULT_OUTPUT_DIR / "titles_joined.json").read_text(encoding="utf-8"))
    with_wtw = [row for row in joined if row["where_to_watch"]]
    assert len(with_wtw) > 0
    sample_entry = with_wtw[0]["where_to_watch"][0]
    assert "platform_group" in sample_entry
    assert "access_type" in sample_entry
    assert "as_of" in sample_entry
    assert "platform" not in sample_entry
