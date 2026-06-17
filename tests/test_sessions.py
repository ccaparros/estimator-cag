from httpx import ASGITransport, AsyncClient
import pytest

from app.main import app
from app.schemas import EstimationOutput, Riesgo
from app.services.llm_wrapper import LLMCallResult
from app.sessions import MAX_TURNS, clear_sessions, get_session

@pytest.fixture(autouse=True)
def _clear_session_store():
    clear_sessions()
    yield
    clear_sessions()


def _estimation(total_horas: int = 120, equipo: str = "2 devs y 1 PM") -> EstimationOutput:
    return EstimationOutput(
        narrativa="Estimacion generada para el proyecto.",
        total_horas=total_horas,
        equipo_recomendado=equipo,
        duracion_estimada="4 semanas",
        riesgos=[
            Riesgo(
                descripcion="Alcance pendiente de cerrar",
                probabilidad="media",
                impacto="medio",
            )
        ],
    )


def _llm_result(total_horas: int = 120, equipo: str = "2 devs y 1 PM") -> LLMCallResult:
    return LLMCallResult(
        output=_estimation(total_horas=total_horas, equipo=equipo),
        latency_ms=120.0,
        tokens_in=500,
        tokens_out=200,
        cost_usd=0.0002,
        model="gpt-4o-mini",
        provider="fake",
    )


async def _client() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_session_links_requests_and_updates_metadata(monkeypatch):
    async def fake_generate(messages):
        assert messages[0]["role"] == "system"
        return _llm_result(equipo="3 devs, 1 QA y 1 PM")
    monkeypatch.setattr("app.services.estimation.generate_estimation_from_messages", fake_generate)

    async with await _client() as client:
        created = await client.post("/api/v1/sessions")
        session_id = created.json()["session_id"]

        first = await client.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "El proyecto llamado Atlas CRM necesita una plataforma web con React y FastAPI.",
                "project_type": "web_saas",
                "detail_level": "medium",
                "output_format": "narrative",
            },
        )
        assert first.status_code == 200
        metadata = first.json()["project_metadata"]
        assert metadata["project_name"] == "Atlas CRM"
        assert "React" in metadata["mentioned_technologies"]
        assert "FastAPI" in metadata["mentioned_technologies"]

        second = await client.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "En el siguiente turno se confirma despliegue en Azure y base de datos PostgreSQL.",
                "project_type": "web_saas",
                "detail_level": "medium",
                "output_format": "narrative",
            },
        )
        assert second.status_code == 200
        metadata = second.json()["project_metadata"]
        assert "Azure" in metadata["mentioned_technologies"]
        assert "PostgreSQL" in metadata["mentioned_technologies"]
        assert metadata["assumed_team_size"] == "3 devs, 1 QA y 1 PM"


@pytest.mark.asyncio
async def test_pdf_attachment_content_can_influence_estimation(monkeypatch):
    async def fake_extract(attachments):
        assert attachments[0].filename == "specs.pdf"
        return "--- attachment: specs.pdf ---\nLa especificacion exige integracion con HubSpot."

    async def fake_generate(messages):
        joined = "\n".join(message["content"] for message in messages)
        return _llm_result(total_horas=180 if "HubSpot" in joined else 100)
    monkeypatch.setattr("app.services.estimation.extract_attachments_text", fake_extract)
    monkeypatch.setattr("app.services.estimation.generate_estimation_from_messages", fake_generate)

    async with await _client() as client:
        created = await client.post("/api/v1/sessions")
        session_id = created.json()["session_id"]
        response = await client.post(
            f"/api/v1/sessions/{session_id}/estimate",
            data={
                "transcript": "Necesitamos estimar una herramienta interna para ventas y operaciones.",
                "project_type": "internal_tool",
                "detail_level": "medium",
                "output_format": "narrative",
            },
            files={"attachments": ("specs.pdf", b"%PDF-1.4 fake", "application/pdf")},
        )

    assert response.status_code == 200
    assert response.json()["output"]["total_horas"] == 180
    assert "HubSpot" in response.json()["project_metadata"]["mentioned_technologies"]


@pytest.mark.asyncio
async def test_conversation_history_keeps_sliding_window(monkeypatch):
    async def fake_generate(messages):
        assert len(messages) <= (MAX_TURNS * 2) + 1
        return _llm_result()
    monkeypatch.setattr("app.services.estimation.generate_estimation_from_messages", fake_generate)

    async with await _client() as client:
        created = await client.post("/api/v1/sessions")
        session_id = created.json()["session_id"]
        for index in range(8):
            response = await client.post(
                f"/api/v1/sessions/{session_id}/estimate",
                data={
                    "transcript": f"Turno {index}: el cliente amplia el alcance de una aplicacion web con React y Azure.",
                    "project_type": "web_saas",
                    "detail_level": "medium",
                    "output_format": "narrative",
                },
            )
            assert response.status_code == 200

    session = get_session(session_id)
    assert session is not None
    assert len(session.history.messages) == MAX_TURNS * 2
