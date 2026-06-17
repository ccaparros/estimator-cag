from __future__ import annotations

import time

import structlog
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Chunk, Document
from app.db.session import get_session
from app.embedding_pipeline.chunker import JSONStructuralChunker
from app.embedding_pipeline.embedder import OpenAIEmbedder
from app.embedding_pipeline.schemas import (
    IngestRequest,
    IngestResponse,
    SearchRequest,
    SearchResponse,
    SearchResult,
)

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/embeddings", tags=["embeddings"])

_chunker = JSONStructuralChunker()

# The structural chunker produces exactly one chunk per BudgetComponent.
CHUNK_TYPE_BUDGET_COMPONENT = "budget_component"


@router.post("/ingest", response_model=IngestResponse, summary="Ingest a budget and persist its embedded chunks")
async def ingest(
    request: IngestRequest,
    session: AsyncSession = Depends(get_session),
) -> IngestResponse:
    """
    Receive a single historical budget, split it into structural chunks
    (one chunk per BudgetComponent), embed each chunk in a single batch call
    with text-embedding-3-small, and persist document + chunks atomically.
    """
    start_time = time.perf_counter()

    try:
        existing = await session.scalar(
            select(Document).where(Document.source_path == request.source_path)
        )
        if existing is not None:
            return JSONResponse(
                status_code=409,
                content={"detail": "Document already ingested", "document_id": existing.id},
            )

        document = Document(
            source_path=request.source_path,
            document_type=request.document_type,
        )
        session.add(document)
        await session.flush()

        chunks = _chunker.chunk([request.content])

        embedder = OpenAIEmbedder()
        embedded_chunks = await embedder.embed_many(chunks)

        rows = [
            Chunk(
                document_id=document.id,
                chunk_type=CHUNK_TYPE_BUDGET_COMPONENT,
                content=chunk.text,
                embedding=chunk.embedding,
                metadata_=chunk.metadata,
            )
            for chunk in embedded_chunks
        ]
        session.add_all(rows)
        await session.commit()

        ingestion_time_ms = int((time.perf_counter() - start_time) * 1000)

        log.info(
            "ingest_complete",
            document_id=document.id,
            chunks_created=len(rows),
            ingestion_time_ms=ingestion_time_ms,
        )

        return IngestResponse(
            document_id=document.id,
            chunks_created=len(rows),
            embedding_dimension=len(embedded_chunks[0].embedding) if embedded_chunks else 0,
            ingestion_time_ms=ingestion_time_ms,
        )

    except Exception as exc:
        await session.rollback()
        log.exception("ingest_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"detail": "An error occurred while ingesting the document. Check server logs for details."},
        )


@router.post("/search", response_model=SearchResponse, summary="Semantic search over ingested chunks")
async def search(
    request: SearchRequest,
    session: AsyncSession = Depends(get_session),
) -> SearchResponse:
    """
    Embed the query with the same model used at ingestion time and return
    the k nearest chunks ranked by cosine distance (sequential scan, no index).
    """
    start_time = time.perf_counter()

    try:
        embedder = OpenAIEmbedder()
        query_vector = await embedder.embed_one(request.query)

        distance = Chunk.embedding.cosine_distance(query_vector).label("distance")
        stmt = (
            select(
                Chunk.id,
                Chunk.document_id,
                Chunk.chunk_type,
                Chunk.content,
                Chunk.metadata_,
                distance,
            )
            .order_by(distance)
            .limit(request.k)
        )
        rows = (await session.execute(stmt)).all()

        results = [
            SearchResult(
                chunk_id=row.id,
                document_id=row.document_id,
                chunk_type=row.chunk_type,
                content=row.content,
                distance=row.distance,
                metadata=row.metadata_,
            )
            for row in rows
        ]

        search_time_ms = int((time.perf_counter() - start_time) * 1000)

        log.info(
            "search_complete",
            query=request.query,
            k=request.k,
            results_found=len(results),
            search_time_ms=search_time_ms,
        )

        return SearchResponse(
            query=request.query,
            k=request.k,
            search_time_ms=search_time_ms,
            results=results,
        )

    except Exception as exc:
        log.exception("search_error", error=str(exc))
        return JSONResponse(
            status_code=500,
            content={"detail": "An error occurred while searching. Check server logs for details."},
        )
