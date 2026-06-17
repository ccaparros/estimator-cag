"""
Reproducible trace client for the architectural diagnosis (Session 09 pre-work).

Runs the *current* system (S06-S08) against a raw meeting transcript:
  Step 1 - embed the full transcript with the IA service embedder
           (text-embedding-3-small) and report dimensionality / norm / endpoints.
  Step 2 - call the semantic search endpoint (k=5) with the raw transcript as the
           query string and print the raw response (chunks + cosine distances).

It is a *client* script only: it does not modify any endpoint, retriever or schema.
It calls the search API in-process via httpx.ASGITransport against the same FastAPI
app, using the Postgres+pgvector instance from docker-compose (DATABASE_URL).

Usage (Postgres running via `docker compose up -d postgres`, corpus already ingested):
    uv run python examples/trace_ambiguous.py

Notes
-----
`truststore.inject_into_ssl()` makes Python trust the Windows certificate store,
which is required here because the corporate network performs TLS inspection with a
self-signed root CA. Without it, outbound calls to api.openai.com fail with
CERTIFICATE_VERIFY_FAILED. This is environment/TLS setup, not application logic.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
from pathlib import Path

import truststore

truststore.inject_into_ssl()

from dotenv import load_dotenv

load_dotenv()

# Point the async engine at the docker-compose Postgres exposed on localhost.
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://estimator:estimator@localhost:5432/estimator",
)

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.embedding_pipeline.embedder import OpenAIEmbedder  # noqa: E402
from app.main import app  # noqa: E402

TRANSCRIPT_PATH = Path(__file__).parent / "transcripts" / "02_ambiguous.txt"
TOP_K = 5


async def main() -> None:
    transcript = TRANSCRIPT_PATH.read_text(encoding="utf-8")
    print(f"# Transcript: {TRANSCRIPT_PATH.name}  ({len(transcript)} chars)\n")

    # --- Step 1: embed the full transcript -------------------------------------
    embedder = OpenAIEmbedder()
    vector = await embedder.embed_one(transcript)
    norm = math.sqrt(sum(component * component for component in vector))
    print("## Step 1 - embedding of the full transcript")
    print(f"model: text-embedding-3-small")
    print(f"dimension: {len(vector)}")
    print(f"L2 norm: {norm:.6f}")
    print(f"first component: {vector[0]:.6f}")
    print(f"last component: {vector[-1]:.6f}\n")

    # --- Step 2: semantic search with the raw transcript as the query ----------
    print(f"## Step 2 - POST /embeddings/search (k={TOP_K})")
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test", timeout=60.0) as client:
        response = await client.post(
            "/embeddings/search",
            json={"query": transcript, "k": TOP_K},
        )
        response.raise_for_status()
        data = response.json()

    # Trim embedding-free, readable raw output.
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
