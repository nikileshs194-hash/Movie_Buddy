"""Phase 1: Load and clean all sheets from data/movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXCEL_PATH = PROJECT_ROOT / "data" / "movie_buddy_starter_3000.xlsx"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

TEXT_COLS_WITH_EMPTY_DEFAULT = (
    "original_title",
    "status",
    "genres",
    "keywords",
    "mood",
    "themes",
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
    "search_text",
)


def _clean_str_series(series: pd.Series, default: str = "") -> pd.Series:
    """Strip whitespace and replace null/nan-like strings with a default."""
    return (
        series.fillna(default)
        .astype(str)
        .str.strip()
        .replace({"": default, "nan": default, "None": default, "NaN": default})
    )


def load_all_sheets(excel_path: Path = DEFAULT_EXCEL_PATH) -> dict[str, pd.DataFrame]:
    """Load all four sheets from the Movie Buddy Excel workbook."""
    return pd.read_excel(excel_path, sheet_name=None)


def clean_titles(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and normalize the Titles sheet according to the Data dictionary."""
    cleaned = df.copy()

    # Normalize certification_in: trim whitespace ('UA ' -> 'UA') and map empty to 'Unknown'
    cleaned["certification_in"] = _clean_str_series(cleaned["certification_in"], default="Unknown")

    # Normalize length_bucket nulls (285 rows) to 'Unknown'
    cleaned["length_bucket"] = _clean_str_series(cleaned["length_bucket"], default="Unknown")

    # Strip core string columns
    for col in ("title_id", "type", "title", "language", "industry", "origin_country", "era", "intensity", "data_as_of"):
        cleaned[col] = _clean_str_series(cleaned[col], default="")

    for col in TEXT_COLS_WITH_EMPTY_DEFAULT:
        cleaned[col] = _clean_str_series(cleaned[col], default="")

    # Ensure booleans
    for col in ("free_to_watch", "has_plot"):
        cleaned[col] = cleaned[col].fillna(False).astype(bool)

    # Ensure numeric types
    cleaned["release_year"] = pd.to_numeric(cleaned["release_year"], errors="coerce").astype("Int64")
    cleaned["runtime_min"] = pd.to_numeric(cleaned["runtime_min"], errors="coerce")
    cleaned["seasons"] = pd.to_numeric(cleaned["seasons"], errors="coerce").astype("Int64")
    cleaned["episodes"] = pd.to_numeric(cleaned["episodes"], errors="coerce").astype("Int64")
    cleaned["binge_hours"] = pd.to_numeric(cleaned["binge_hours"], errors="coerce")
    cleaned["rating"] = pd.to_numeric(cleaned["rating"], errors="coerce")
    cleaned["vote_count"] = pd.to_numeric(cleaned["vote_count"], errors="coerce").astype("Int64")
    cleaned["popularity"] = pd.to_numeric(cleaned["popularity"], errors="coerce")

    return cleaned


def clean_where_to_watch(df: pd.DataFrame) -> pd.DataFrame:
    """Clean and normalize the Where to watch sheet, preserving platform_group."""
    cleaned = df.copy()
    for col in ("title_id", "title", "platform", "platform_group", "access_type", "region", "as_of"):
        cleaned[col] = _clean_str_series(cleaned[col], default="")
    cleaned["region"] = cleaned["region"].replace({"": "IN"})
    return cleaned


def clean_reference_sheet(df: pd.DataFrame) -> pd.DataFrame:
    """Clean Data dictionary or Sources and credits sheets."""
    cleaned = df.dropna(how="all").copy()
    for col in cleaned.columns:
        cleaned[col] = _clean_str_series(cleaned[col], default="")
    return cleaned


def _df_value_to_python(val: Any) -> Any:
    """Convert pandas/numpy scalars (including pd.NA/NaN) to JSON-serializable Python values."""
    if pd.isna(val):
        return None
    if hasattr(val, "item"):
        return val.item()
    return val


def build_joined_records(titles_df: pd.DataFrame, wtw_df: pd.DataFrame) -> list[dict[str, Any]]:
    """Join Where to watch entries onto each Title record using title_id."""
    wtw_grouped: dict[str, list[dict[str, str]]] = {}
    for row in wtw_df.to_dict(orient="records"):
        tid = row["title_id"]
        wtw_grouped.setdefault(tid, []).append(
            {
                "platform_group": row["platform_group"],
                "access_type": row["access_type"],
                "region": row["region"],
                "as_of": row["as_of"],
            }
        )

    records: list[dict[str, Any]] = []
    for row in titles_df.to_dict(orient="records"):
        clean_row = {k: _df_value_to_python(v) for k, v in row.items()}
        clean_row["where_to_watch"] = wtw_grouped.get(clean_row["title_id"], [])
        records.append(clean_row)
    return records


def run_phase1(
    excel_path: Path = DEFAULT_EXCEL_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> dict[str, Any]:
    """Load all sheets, clean them, join on title_id, and save to data/processed."""
    sheets = load_all_sheets(excel_path)

    titles_clean = clean_titles(sheets["Titles"])
    wtw_clean = clean_where_to_watch(sheets["Where to watch"])
    dict_clean = clean_reference_sheet(sheets["Data dictionary"])
    sources_clean = clean_reference_sheet(sheets["Sources and credits"])
    joined_records = build_joined_records(titles_clean, wtw_clean)

    output_dir.mkdir(parents=True, exist_ok=True)
    titles_clean.to_csv(output_dir / "titles_cleaned.csv", index=False)
    wtw_clean.to_csv(output_dir / "where_to_watch_cleaned.csv", index=False)
    dict_clean.to_csv(output_dir / "data_dictionary.csv", index=False)
    sources_clean.to_csv(output_dir / "sources_and_credits.csv", index=False)

    with (output_dir / "titles_joined.json").open("w", encoding="utf-8") as f:
        json.dump(joined_records, f, ensure_ascii=False, indent=2)

    return {
        "counts": {
            "titles": len(titles_clean),
            "where_to_watch": len(wtw_clean),
            "data_dictionary": len(dict_clean),
            "sources_and_credits": len(sources_clean),
            "joined_records": len(joined_records),
        },
        "sample_rows": joined_records[:4],
    }


if __name__ == "__main__":
    summary = run_phase1()
    print("Row counts:", json.dumps(summary["counts"], indent=2))
    print("\nSample rows (first 4):")
    for idx, rec in enumerate(summary["sample_rows"], start=1):
        preview = {
            "title_id": rec["title_id"],
            "type": rec["type"],
            "title": rec["title"],
            "release_year": rec["release_year"],
            "language": rec["language"],
            "certification_in": rec["certification_in"],
            "intensity": rec["intensity"],
            "free_to_watch": rec["free_to_watch"],
            "where_to_watch": rec["where_to_watch"][:2],
        }
        print(f"Row {idx}:", json.dumps(preview, ensure_ascii=False))
