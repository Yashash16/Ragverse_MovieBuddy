import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_python_version():
    assert sys.version_info[:2] == (3, 11), f"Expected Python 3.11, got {sys.version}"


def test_required_packages_importable():
    for pkg in ["openpyxl", "chromadb", "fastembed", "groq", "dotenv", "fastapi", "uvicorn"]:
        assert importlib.util.find_spec(pkg) is not None, f"Missing package: {pkg}"


def test_disallowed_heavy_packages_absent():
    for pkg in ["torch", "sentence_transformers"]:
        assert importlib.util.find_spec(pkg) is None, f"Heavy package should not be installed: {pkg}"


def test_gitignore_hides_env():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore.splitlines()
