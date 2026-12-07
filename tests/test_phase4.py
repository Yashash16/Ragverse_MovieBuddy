from pathlib import Path

from src.retrieval.retriever import MovieBuddyRetriever, parse_query_filters

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "Data" / "chroma"


def test_parse_query_filters_extracts_facts_free_runtime():
    q = "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
    parsed = parse_query_filters(q)
    assert parsed.languages == ["Kannada", "Hindi"]
    assert parsed.intensity == "Light"
    assert parsed.max_runtime_min == 120.0
    assert parsed.free_only is True


def test_retriever_handles_multi_filter_query():
    retriever = MovieBuddyRetriever(CHROMA_DIR)
    out = retriever.retrieve(
        "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
    )
    assert len(out["results"]) <= 5
    for item in out["results"]:
        m = item["metadata"]
        assert m["language"] in {"Kannada", "Hindi"}
        assert m["free_to_watch"] is True
        assert 0 < m["runtime_min"] <= 120.0


def test_retriever_more_like_excludes_seed():
    retriever = MovieBuddyRetriever(CHROMA_DIR)
    out = retriever.retrieve("More like Iron Man")
    assert len(out["results"]) == 5
    assert all(r["title_id"] != "m_1726" for r in out["results"])


def test_retriever_zero_match_returns_relaxation_suggestions():
    retriever = MovieBuddyRetriever(CHROMA_DIR)
    out = retriever.retrieve("Kannada 1980s series under 30 minutes free to watch on Netflix")
    assert out["results"] == []
    assert "Nothing" in out["message"]
    assert len(out["relaxation_suggestions"]) > 0
