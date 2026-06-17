from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.prompts.loader import render_estimation_prompt
from app.schemas import (
    CreateSessionResponse,
    DetailLevel,
    EstimationRequest,
    EstimationResponse,
    OutputFormat,
    ProjectType,
    SessionStateResponse,
)
from app.services.estimation import EstimationService
from app.services.llm_wrapper import generate_estimation_from_messages
from app.sessions import create_session, get_session

router = APIRouter()
_estimation_service = EstimationService()


@router.post(
    "/sessions",
    response_model=CreateSessionResponse,
    summary="Crear una sesión conversacional",
)
async def create_conversation_session() -> CreateSessionResponse:
    session = create_session()
    return CreateSessionResponse(session_id=session.session_id)


@router.get(
    "/sessions/{session_id}",
    response_model=SessionStateResponse,
    summary="Consultar el estado de una sesión",
)
async def get_conversation_session(session_id: str) -> SessionStateResponse:
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sesión no encontrada.")
    return SessionStateResponse(
        session_id=session.session_id,
        project_metadata=session.project_metadata,
        history_messages=len(session.history.messages),
        message_count=len(session.history.messages),
        anchors_count=len(session.anchors),
        summary_chars=len(session.summary),
        anchors=session.anchors,
        summary=session.summary,
        last_resolved_tier=session.last_resolved_tier,
        last_tier_rule=session.last_tier_rule,
        last_turn_observed=session.last_turn_observed,
    )


@router.post(
    "/estimate",
    response_model=EstimationResponse,
    summary="Generar estimación de software",
    description=(
        "Recibe los parámetros tipados del proyecto y devuelve "
        "una estimación generada por un LLM usando templates Jinja2 versionados."
    ),
)
async def estimate(
    request: EstimationRequest, prompt_version: str = "v1"
) -> EstimationResponse:
    try:
        system, user = render_estimation_prompt(request, version=prompt_version)
        llm_result = await generate_estimation_from_messages(
            [{"role": "system", "content": system}, {"role": "user", "content": user}]
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error al comunicarse con el proveedor LLM: {exc}",
        ) from exc

    return EstimationResponse(output=llm_result.output, prompt_version=prompt_version)


@router.post(
    "/sessions/{session_id}/estimate",
    response_model=EstimationResponse,
    summary="Generar estimación dentro de una sesión conversacional",
    description=(
        "Acepta una transcripción y adjuntos opcionales en multipart/form-data. "
        "El historial y los metadatos del proyecto se actualizan en memoria."
    ),
)
async def estimate_in_session(
    session_id: str,
    transcript: str = Form(...),
    project_type: ProjectType = Form(...),
    detail_level: DetailLevel = Form(...),
    output_format: OutputFormat = Form(...),
    prompt_version: str = Form("v1"),
    attachments: list[UploadFile] | None = File(default=None),
) -> EstimationResponse:
    session = get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Sesión no encontrada.")

    try:
        return await _estimation_service.estimate_conversational(
            session,
            transcript=transcript,
            project_type=project_type,
            detail_level=detail_level,
            output_format=output_format,
            prompt_version=prompt_version,
            attachments=attachments,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error al comunicarse con el proveedor LLM: {exc}",
        ) from exc
