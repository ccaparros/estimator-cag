from __future__ import annotations

import structlog
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.embedding_pipeline.chunker import JSONStructuralChunker
from app.embedding_pipeline.embedder import OpenAIEmbedder, estimate_cost
from app.embedding_pipeline.schemas import IngestRequest, IngestResponse

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/embeddings", tags=["embeddings"])

_chunker = JSONStructuralChunker()


@router.post("/ingest", response_model=IngestResponse, summary="Ingest budgets and return embeddings")
async def ingest(request: IngestRequest) -> IngestResponse:
    """
    Receive a list of historical budgets, split them into structural chunks
    (one chunk per BudgetComponent), embed each chunk with text-embedding-3-small,
    and return the vectorized chunks together with aggregated stats.
    """
    try:
        embedder = OpenAIEmbedder()

        chunks = _chunker.chunk(request.budgets)
        embedded_chunks = await embedder.embed_many(chunks)

        total_tokens = sum(c.token_count for c in embedded_chunks)
        stats = {
            "total_budgets": len(request.budgets),
            "total_chunks": len(embedded_chunks),
            "total_tokens": total_tokens,
            "estimated_cost_usd": estimate_cost(total_tokens),
        }

        log.info(
            "ingest_complete",
            total_budgets=stats["total_budgets"],
            total_chunks=stats["total_chunks"],
            total_tokens=stats["total_tokens"],
            estimated_cost_usd=stats["estimated_cost_usd"],
        )

        return IngestResponse(chunks=embedded_chunks, stats=stats)

    except Exception as exc:
        log.exception("ingest_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"detail": "An error occurred while generating embeddings. Check server logs for details."},
        )
