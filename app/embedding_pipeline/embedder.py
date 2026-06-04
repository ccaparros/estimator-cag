from __future__ import annotations

import asyncio
import time

import openai
import structlog

from app.config import settings
from app.embedding_pipeline.schemas import Chunk, EmbeddedChunk

log = structlog.get_logger(__name__)

# Current price for text-embedding-3-small (USD per million input tokens).
# Update this constant when OpenAI changes its pricing.
PRICE_PER_MILLION_TOKENS_USD: float = 0.02

EMBEDDING_MODEL = "text-embedding-3-small"
BATCH_SIZE = 100

_RETRY_DELAYS = (1, 2, 4)


class OpenAIEmbedder:
    """Embeds text using OpenAI text-embedding-3-small via the async client."""

    def __init__(self) -> None:
        self._client = openai.AsyncOpenAI(api_key=settings.openai_api_key)

    async def embed_one(self, text: str) -> list[float]:
        """Embed a single text string and return its vector."""
        for attempt, delay in enumerate((*_RETRY_DELAYS, None), start=1):
            try:
                response = await self._client.embeddings.create(
                    model=EMBEDDING_MODEL,
                    input=[text],
                )
                return response.data[0].embedding
            except openai.RateLimitError:
                if delay is None:
                    raise
                log.warning(
                    "openai_rate_limit",
                    attempt=attempt,
                    retry_in_seconds=delay,
                )
                await asyncio.sleep(delay)

        raise RuntimeError("embed_one: exhausted retries")  # unreachable

    async def embed_many(self, chunks: list[Chunk]) -> list[EmbeddedChunk]:
        """Embed a list of chunks in batches and return EmbeddedChunk list."""
        embedded: list[EmbeddedChunk] = []
        total_tokens = 0

        for batch_start in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[batch_start : batch_start + BATCH_SIZE]
            texts = [c.text for c in batch]
            batch_tokens = sum(c.token_count for c in batch)

            batch_start_time = time.perf_counter()
            vectors = await self._embed_batch(texts)
            latency_ms = (time.perf_counter() - batch_start_time) * 1000

            log.info(
                "embedding_batch_complete",
                batch_index=batch_start // BATCH_SIZE,
                chunks_in_batch=len(batch),
                tokens_in_batch=batch_tokens,
                latency_ms=round(latency_ms, 1),
            )

            for chunk, vector in zip(batch, vectors):
                embedded.append(
                    EmbeddedChunk(
                        chunk_id=chunk.chunk_id,
                        text=chunk.text,
                        metadata=chunk.metadata,
                        token_count=chunk.token_count,
                        embedding=vector,
                    )
                )
            total_tokens += batch_tokens

        return embedded

    async def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Call the OpenAI embeddings endpoint for a single batch with retry."""
        for attempt, delay in enumerate((*_RETRY_DELAYS, None), start=1):
            try:
                response = await self._client.embeddings.create(
                    model=EMBEDDING_MODEL,
                    input=texts,
                )
                # The API preserves order, but sort by index to be safe.
                items = sorted(response.data, key=lambda d: d.index)
                return [item.embedding for item in items]
            except openai.RateLimitError:
                if delay is None:
                    raise
                log.warning(
                    "openai_rate_limit_batch",
                    attempt=attempt,
                    retry_in_seconds=delay,
                )
                await asyncio.sleep(delay)

        raise RuntimeError("_embed_batch: exhausted retries")  # unreachable


def estimate_cost(total_tokens: int) -> float:
    """Return the estimated cost in USD for embedding *total_tokens* tokens."""
    return (total_tokens / 1_000_000) * PRICE_PER_MILLION_TOKENS_USD
