import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "Data" / "processed"


def test_processed_files_exist_and_counts():
    expected = {
        "titles_clean.json": 3000,
        "where_to_watch_clean.json": 8886,
        "data_dictionary.json": 46,
        "sources_and_credits.json": 5,
        "titles_enriched.json": 3000,
    }
    for filename, expected_count in expected.items():
        path = PROCESSED_DIR / filename
        assert path.exists(), f"Missing processed file: {path}"
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data) == expected_count, f"{filename}: expected {expected_count}, got {len(data)}"


def test_empty_certification_normalized_to_unknown():
    titles = json.loads((PROCESSED_DIR / "titles_clean.json").read_text(encoding="utf-8"))
    certs = [t["certification_in"] for t in titles]
    assert all(isinstance(c, str) and c != "" for c in certs)
    assert "Unknown" in certs


def test_watch_options_joined_on_title_id():
    enriched = json.loads((PROCESSED_DIR / "titles_enriched.json").read_text(encoding="utf-8"))
    with_options = [t for t in enriched if t["watch_options"]]
    assert len(with_options) > 0
    sample = with_options[0]["watch_options"][0]
    assert {"platform_group", "access_type", "as_of"}.issubset(sample.keys())
