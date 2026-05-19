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
from app.services.attachment_service import (
    enrich_transcript_with_attachments,
    extract_attachments_text,
)
from app.services.llm_service import generate_estimation, generate_estimation_from_messages
from app.sessions import create_session, get_session


router = APIRouter()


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
        result = await generate_estimation(system, user)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error al comunicarse con el proveedor LLM: {exc}",
        ) from exc

    return EstimationResponse(output=result, prompt_version=prompt_version)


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
        attachments_text = await extract_attachments_text(attachments)
        enriched_transcript = enrich_transcript_with_attachments(
            transcript, attachments_text
        )
        request = EstimationRequest(
            description=enriched_transcript,
            project_type=project_type,
            detail_level=detail_level,
            output_format=output_format,
        )
        system, user = render_estimation_prompt(
            request,
            version=prompt_version,
            project_metadata=session.project_metadata,
        )
        session.history.add_user_message(user)
        result = await generate_estimation_from_messages(
            session.history.to_messages_list(system)
        )
        session.history.add_assistant_message(result.model_dump_json())
        project_metadata = session.update_project_metadata(enriched_transcript, result)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Error al comunicarse con el proveedor LLM: {exc}",
        ) from exc

    return EstimationResponse(
        output=result,
        prompt_version=prompt_version,
        session_id=session.session_id,
        project_metadata=project_metadata,
    )

