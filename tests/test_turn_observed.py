import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.estimation import clear_exact_cache
from tests.test_sessions import _llm_result


@pytest.fixture(autouse=True)
def _reset_state():
    from app.sessions import clear_sessions

    clear_sessions()
    clear_exact_cache()
    yield
    clear_sessions()
    clear_exact_cache()


@pytest.mark.asyncio
async def test_estimate_emits_turn_observed(monkeypatch):
    async def fake_generate(messages):
        return _llm_result()

    monkeypatch.setattr("app.services.estimation.generate_estimation_from_messages", fake_generate)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/api/v1/sessions")
        session_id = created.json()["session_id"]
        response = await client.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "El proyecto llamado Nimbus necesita estimacion inicial con React.",
                "project_type": "web_saas",
                "detail_level": "medium",
                "output_format": "narrative",
            },
        )
        assert response.status_code == 200
        observed = response.json()["turn_observed"]
        assert observed["turn_index"] == 1
        assert observed["session_id"] == session_id
        assert observed["cache_hit_kind"] == "none"
        assert observed["anchors_count"] >= 1
        assert observed["tokens_in"] > 0

        snapshot = await client.get(f"/api/v1/sessions/{session_id}")
        assert snapshot.status_code == 200
        assert snapshot.json()["last_turn_observed"]["turn_index"] == 1
