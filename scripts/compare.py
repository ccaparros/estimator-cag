"""
CLI script: compute cosine similarity between two texts using OpenAI embeddings.

Usage
-----
Outside the container (requires .env in the project root):
    uv run python scripts/compare.py --text-a "..." --text-b "..."

Inside the container:
    docker compose exec servicio_ia python scripts/compare.py --text-a "..." --text-b "..."
"""
from __future__ import annotations

import argparse
import asyncio
import math
import sys
from pathlib import Path

# Allow running the script from the repo root without installing the package.
sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv  # noqa: E402 — must come after sys.path tweak

load_dotenv()

from app.embedding_pipeline.embedder import OpenAIEmbedder  # noqa: E402


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Return the cosine similarity between two vectors using only the stdlib."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


async def _main(text_a: str, text_b: str) -> None:
    embedder = OpenAIEmbedder()
    vec_a, vec_b = await asyncio.gather(
        embedder.embed_one(text_a),
        embedder.embed_one(text_b),
    )
    similarity = cosine_similarity(vec_a, vec_b)
    print(f"Text A: {text_a}")
    print(f"Text B: {text_b}")
    print(f"Cosine similarity: {similarity:.4f}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare two texts using OpenAI embeddings (cosine similarity)."
    )
    parser.add_argument("--text-a", required=True, help="First text to compare.")
    parser.add_argument("--text-b", required=True, help="Second text to compare.")
    args = parser.parse_args()
    asyncio.run(_main(args.text_a, args.text_b))


if __name__ == "__main__":
    main()
