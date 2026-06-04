from fastapi import FastAPI

from app.config import settings
from app.embedding_pipeline.router import router as embeddings_router
from app.routers.estimations import router as estimations_router

app = FastAPI(
    title="Estimador CAG",
    description=(
        "Servicio de estimación de software basado en arquitectura CAG "
        "(Context-Augmented Generation). Recibe la transcripción de una reunión "
        "con un cliente e inyecta ejemplos de estimaciones previas directamente en "
        "el prompt del LLM para generar una estimación detallada."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(estimations_router, prefix="/api/v1")
app.include_router(embeddings_router)


@app.get("/health", summary="Estado del servicio")
async def health() -> dict:
    return {
        "status": "ok",
        "provider": settings.llm_provider,
        "model": (
            settings.openai_model
            if settings.llm_provider == "openai"
            else settings.anthropic_model
        ),
        "env": settings.app_env,
    }
