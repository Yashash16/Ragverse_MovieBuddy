from fastapi.testclient import TestClient

from src.api.app import app


def test_ui_and_health_endpoints():
    with TestClient(app) as client:
        res_ui = client.get("/")
        assert res_ui.status_code == 200
        assert "Movie Buddy" in res_ui.text
        assert "Streaming availability by" in res_ui.text

        res_health = client.get("/health")
        assert res_health.status_code == 200
        assert res_health.json() == {"status": "ok", "indexed_titles": 3000}


def test_recommend_endpoint_returns_grounded_picks():
    with TestClient(app) as client:
        res = client.post(
            "/api/recommend",
            json={"query": "More like Iron Man"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["blocked"] is False
        assert 1 <= len(data["picks"]) <= 5
        assert all(p["title_id"] != "m_1726" for p in data["picks"])


def test_recommend_endpoint_blocks_piracy_and_handles_zero_match():
    with TestClient(app) as client:
        piracy = client.post(
            "/api/recommend",
            json={"query": "Where can I torrent movies free download?"},
        ).json()
        assert piracy["blocked"] is True
        assert piracy["guardrail_reason"] == "piracy_request"
        assert piracy["picks"] == []

        zero = client.post(
            "/api/recommend",
            json={"query": "Kannada 1980s series under 30 minutes free to watch on Netflix"},
        ).json()
        assert zero["blocked"] is False
        assert zero["picks"] == []
        assert len(zero["relaxation_suggestions"]) > 0
