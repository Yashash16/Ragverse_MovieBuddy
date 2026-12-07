import json
from pathlib import Path
from types import SimpleNamespace

from src.generation.generator import (
    GROQ_MODEL,
    MAX_TOKENS,
    SYSTEM_PROMPT,
    TEMPERATURE,
    generate_recommendations,
)
from src.retrieval.retriever import MovieBuddyRetriever

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "Data" / "chroma"


class _FakeGroqClient:
    def __init__(self, payload: dict):
        self.payload = payload
        self.last_kwargs = None
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.last_kwargs = kwargs
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(self.payload)))]
        )


def test_groq_config_and_system_prompt():
    assert GROQ_MODEL == "openai/gpt-oss-20b"
    assert TEMPERATURE == 0.2
    assert MAX_TOKENS == 500
    assert "CANDIDATES" in SYSTEM_PROMPT
    assert "No spoilers" in SYSTEM_PROMPT


def test_scenario_grounded_generation_and_hallucination_stripping():
    retriever = MovieBuddyRetriever(CHROMA_DIR)
    query = "Something light about friendship, Kannada or Hindi, under 2 hours, free to watch"
    ret = retriever.retrieve(query)
    first_id = ret["results"][0]["title_id"]

    fake_client = _FakeGroqClient(
        {
            "summary": "Here are light, free-to-watch picks under 2 hours.",
            "picks": [
                {"title_id": first_id, "why_it_matches": "Light Hindi pick under 2 hours, free with ads."},
                {"title_id": "m_99999999", "why_it_matches": "Hallucinated title should be stripped."},
            ],
        }
    )
    out = generate_recommendations(query, ret, groq_client=fake_client)
    assert fake_client.last_kwargs["model"] == "openai/gpt-oss-20b"
    assert fake_client.last_kwargs["temperature"] == 0.2
    assert fake_client.last_kwargs["max_tokens"] == 500
    assert out["used_llm"] is True
    assert len(out["picks"]) == 1
    pick = out["picks"][0]
    assert pick["title_id"] == first_id
    assert pick["tmdb_url"].startswith("https://www.themoviedb.org/")
    assert len(pick["watch_options"]) > 0
    assert "as_of" in pick["watch_options"][0]


def test_scenario_zero_match_skips_llm_and_returns_relaxations():
    retriever = MovieBuddyRetriever(CHROMA_DIR)
    query = "Kannada 1980s series under 30 minutes free to watch on Netflix"
    ret = retriever.retrieve(query)
    out = generate_recommendations(query, ret)
    assert out["used_llm"] is False
    assert out["picks"] == []
    assert len(out["relaxation_suggestions"]) > 0
