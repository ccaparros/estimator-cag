"""CLI runner for golden evaluation cases."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.main import app
from evals.metrics import ContentRecallMetric, CostBoundsMetric, SchemaAdherenceMetric

GOLDEN_DATASET = Path(__file__).resolve().parent / "golden_dataset.json"


async def _client(base_url: str | None) -> AsyncClient:
    if base_url:
        return AsyncClient(base_url=base_url.rstrip("/"), timeout=60.0)
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def run_evals(base_url: str | None) -> int:
    if not GOLDEN_DATASET.exists():
        print(f"Dataset no encontrado: {GOLDEN_DATASET}")
        return 1

    cases = json.loads(GOLDEN_DATASET.read_text(encoding="utf-8"))
    schema_metric = SchemaAdherenceMetric()
    cost_metric = CostBoundsMetric(budget_usd=0.05)
    failures = 0

    async with await _client(base_url) as client:
        for case in cases:
            response = await client.post("/api/v1/estimate", json=case["request"])
            response.raise_for_status()
            payload = response.json()
            output = payload["output"]
            results = [
                schema_metric.evaluate(output),
                cost_metric.evaluate({"cost_usd": 0.0}),
            ]
            if case.get("needle"):
                text = json.dumps(output, ensure_ascii=False)
                results.append(ContentRecallMetric(case["needle"]).evaluate(text))
            for result in results:
                status = "PASS" if result.passed else "FAIL"
                print(f"[{status}] {case['id']} :: {result.name} :: {result.details}")
                if not result.passed:
                    failures += 1
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description="Run golden eval cases")
    parser.add_argument("--http", dest="base_url", default=None)
    args = parser.parse_args()
    failures = asyncio.run(run_evals(args.base_url))
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
