from fastapi import APIRouter, HTTPException

from app.prompts.loader import render_estimation_prompt
from app.schemas import EstimationRequest, EstimationResponse
from app.services.llm_service import generate_estimation


router = APIRouter()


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

    return EstimationResponse(text=result["text"], prompt_version=prompt_version)

