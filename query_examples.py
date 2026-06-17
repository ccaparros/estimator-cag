"""
CLI script: run five representative semantic queries against POST /search
and print the top-5 results for each, formatted for terminal reading.

Usage
-----
Inside the container (Postgres + ingested corpus required):
    docker compose run --rm ai_service python query_examples.py

Outside the container (requires .env + DATABASE_URL pointing at a reachable Postgres):
    uv run python query_examples.py
"""
from __future__ import annotations

import asyncio

from dotenv import load_dotenv

load_dotenv()

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.main import app  # noqa: E402

# Five queries exercising the corpus from different angles (see README for rationale):
#   1. Direct known component        — sanity check, near-perfect match expected.
#   2. Semantic reformulation         — same idea, different vocabulary.
#   3. Different domain               — should surface as clearly irrelevant / high distance.
#   4. Ambiguous / generic query      — short query many chunks could partially match.
#   5. Highly specific query          — precise technical vocabulary.
QUERIES: list[tuple[str, str]] = [
    ("Direct known component", "REST API development with JWT authentication for financial sector"),
    ("Semantic reformulation", "secure backend service with token-based access control for banking applications"),
    ("Different domain", "mobile application for restaurant reservations"),
    ("Ambiguous query", "integration with external system"),
    ("Specific technical query", "migration from monolith to microservices architecture using Kubernetes"),
]

TOP_K = 5
CONTENT_PREVIEW_CHARS = 120


async def _run_query(client: AsyncClient, label: str, query: str) -> None:
    response = await client.post("/embeddings/search", json={"query": query, "k": TOP_K})
    response.raise_for_status()
    data = response.json()

    print(f"\n=== {label} ===")
    print(f"Query: {query!r}")
    print(f"search_time_ms: {data['search_time_ms']}")
    print(f"{'chunk_id':>9}  {'distance':>8}  {'chunk_type':<18}  content")
    print("-" * 100)
    for result in data["results"]:
        preview = result["content"].replace("\n", " ")[:CONTENT_PREVIEW_CHARS]
        print(
            f"{result['chunk_id']:>9}  {result['distance']:>8.4f}  "
            f"{result['chunk_type']:<18}  {preview}..."
        )


async def _main() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for label, query in QUERIES:
            await _run_query(client, label, query)


if __name__ == "__main__":
    asyncio.run(_main())
