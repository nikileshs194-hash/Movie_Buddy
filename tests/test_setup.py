"""Phase 0 setup verification tests."""

import importlib
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_required_directories_exist() -> None:
    """Verify the expected project directories are present."""
    for folder in ("src", "data", "docs", "tests", "chroma_db"):
        assert (PROJECT_ROOT / folder).is_dir(), f"Missing directory: {folder}"


def test_gitignore_hides_env() -> None:
    """Verify .gitignore explicitly ignores .env files."""
    gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [line.strip() for line in gitignore]


def test_core_packages_importable_without_torch() -> None:
    """Verify core free-stack packages import and PyTorch is not installed."""
    for pkg in ("openpyxl", "pandas", "fastembed", "chromadb", "groq", "dotenv", "fastapi", "uvicorn"):
        importlib.import_module(pkg)

    assert importlib.util.find_spec("torch") is None, "PyTorch must not be installed"
    assert importlib.util.find_spec("sentence_transformers") is None, "sentence-transformers must not be installed"


def test_dotenv_loading(tmp_path: Path) -> None:
    """Verify python-dotenv loads GROQ_API_KEY from a .env file."""
    env_file = tmp_path / ".env"
    env_file.write_text("GROQ_API_KEY=test_key_123\n", encoding="utf-8")
    load_dotenv(dotenv_path=env_file, override=True)
    assert os.getenv("GROQ_API_KEY") == "test_key_123"
