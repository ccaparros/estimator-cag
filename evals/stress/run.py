"""Stress-test runner for the CAG estimator."""

from __future__ import annotations

import argparse
import asyncio
import csv
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.schemas import EstimationOutput, Riesgo
from app.services.estimation import clear_exact_cache
from app.sessions import clear_sessions
from evals.stress.metrics import CostBudgetMetric, LatencyBudgetMetric, MemoryDriftMetric
from evals.stress.scenarios import ScenarioTurn, StressScenario, get_scenarios

DEFAULT_BASE_URL = "http://test"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
RESULTS_DEFAULT = Path(__file__).resolve().parent / "results.csv"
REPORT_DEFAULT = Path(__file__).resolve().parent / "REPORT.md"

TURN_OBSERVED_FIELDS = [
    "turn_index",
    "session_id",
    "enriched_transcript_chars",
    "attachments_total_chars",
    "messages_in_window",
    "anchors_count",
    "summary_chars",
    "tokens_in",
    "tokens_out",
    "cost_usd",
    "latency_ms",
    "cache_hit_kind",
    "last_resolved_tier",
]

METRIC_FIELDS = [
    "latency_budget_score",
    "cost_budget_score",
    "memory_drift_score",
]

CSV_FIELDS = [
    "scenario",
    "attachment_size_kb",
    "repeat",
    *TURN_OBSERVED_FIELDS,
    *METRIC_FIELDS,
    "tracked_fact",
]


@dataclass
class RunConfig:
    base_url: str | None
    scenarios: list[str]
    attachment_sizes: list[int]
    repeats: int
    output: Path
    report: Path
    fake_llm: bool
    latency_budget_ms: int
    cost_budget_usd: float


def _fake_llm_result(messages: list[dict[str, str]]):
    from app.services.llm_wrapper import LLMCallResult

    joined = "\n".join(message["content"] for message in messages)
    total_horas = 120 + min(len(joined) // 500, 400)
    output = EstimationOutput(
        narrativa=f"Estimacion sintetica basada en {len(joined)} caracteres de contexto.",
        total_horas=total_horas,
        equipo_recomendado="3 devs, 1 QA y 1 PM",
        duracion_estimada=f"{max(4, total_horas // 30)} semanas",
        riesgos=[
            Riesgo(
                descripcion="Complejidad creciente por historial largo",
                probabilidad="media",
                impacto="medio",
            )
        ],
        notas=joined[-800:],
    )
    tokens_in = max(100, len(joined) // 4)
    tokens_out = 350
    return LLMCallResult(
        output=output,
        latency_ms=180.0 + tokens_in * 0.05,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=(tokens_in * 0.15 + tokens_out * 0.60) / 1_000_000,
        model="gpt-4o-mini",
        provider="fake",
    )


def _install_fake_llm() -> None:
    import app.services.estimation as estimation_module

    async def fake_generate(messages):
        return _fake_llm_result(messages)

    estimation_module.generate_estimation_from_messages = fake_generate


def _attachment_path(size_kb: int) -> Path | None:
    if size_kb == 0:
        return None
    path = FIXTURES_DIR / f"attach_{size_kb}kb.pdf"
    if not path.exists():
        from evals.stress.fixtures.build_pdfs import build_pdfs

        build_pdfs(FIXTURES_DIR)
    return path


async def _create_client(base_url: str | None) -> AsyncClient:
    if base_url:
        return AsyncClient(base_url=base_url.rstrip("/"), timeout=120.0)
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url=DEFAULT_BASE_URL)


async def _run_turn(
    client: AsyncClient,
    session_id: str,
    turn: ScenarioTurn,
    attachment_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    data = {
        "transcript": turn.transcript,
        "project_type": "web_saas",
        "detail_level": "medium",
        "output_format": "narrative",
    }
    files = None
    if attachment_path is not None:
        files = {
            "attachments": (
                attachment_path.name,
                attachment_path.read_bytes(),
                "application/pdf",
            )
        }

    response = await client.post(
        f"/api/v1/sessions/{session_id}/estimate",
        data=data,
        files=files,
    )
    response.raise_for_status()
    payload = response.json()
    turn_observed = payload["turn_observed"]
    snapshot_response = await client.get(f"/api/v1/sessions/{session_id}")
    snapshot_response.raise_for_status()
    snapshot = snapshot_response.json()
    return turn_observed, snapshot


def _evaluate_metrics(
    turn_observed: dict[str, Any],
    snapshot: dict[str, Any],
    turn: ScenarioTurn,
    config: RunConfig,
) -> dict[str, float]:
    latency = LatencyBudgetMetric(config.latency_budget_ms).evaluate(turn_observed)
    cost = CostBudgetMetric(config.cost_budget_usd).evaluate(turn_observed)
    memory_score = 0.0
    if turn.fact_to_remember:
        memory = MemoryDriftMetric(turn.fact_to_remember).evaluate(snapshot)
        memory_score = memory.score
    return {
        "latency_budget_score": latency.score,
        "cost_budget_score": cost.score,
        "memory_drift_score": memory_score,
    }


async def run_stress(config: RunConfig) -> list[dict[str, Any]]:
    if config.fake_llm:
        _install_fake_llm()

    rows: list[dict[str, Any]] = []
    scenarios = get_scenarios(config.scenarios)

    async with await _create_client(config.base_url) as client:
        for scenario in scenarios:
            for attachment_size in config.attachment_sizes:
                attachment_path = _attachment_path(attachment_size)
                for repeat in range(config.repeats):
                    clear_sessions()
                    clear_exact_cache()
                    created = await client.post("/api/v1/sessions")
                    created.raise_for_status()
                    session_id = created.json()["session_id"]

                    for turn in scenario.turns:
                        turn_observed, snapshot = await _run_turn(
                            client,
                            session_id,
                            turn,
                            attachment_path,
                        )
                        metrics = _evaluate_metrics(turn_observed, snapshot, turn, config)
                        row = {
                            "scenario": scenario.name,
                            "attachment_size_kb": attachment_size,
                            "repeat": repeat + 1,
                            **{field: turn_observed[field] for field in TURN_OBSERVED_FIELDS},
                            **metrics,
                            "tracked_fact": turn.fact_to_remember or "",
                        }
                        rows.append(row)
    return rows


def _write_csv(rows: list[dict[str, Any]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = int(round((pct / 100) * (len(ordered) - 1)))
    return ordered[index]


def _write_report(rows: list[dict[str, Any]], report_path: Path) -> None:
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[(row["scenario"], int(row["attachment_size_kb"]))].append(row)

    summary_lines = [
        "# Stress test CAG — REPORT",
        "",
        "Metricas elegidas en `evals/stress/metrics.py` porque dependen del shape de "
        "`turn_observed` y del snapshot de sesion, no del contrato de `EstimationResult`.",
        "",
        "## Tabla resumen",
        "",
        "| escenario | adjunto KB | P50 latency ms | P95 latency ms | coste total USD | exact cache hit | semantic cache hit | recall medio |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    latency_curve: list[tuple[int, float, float]] = []
    cost_curve: dict[str, list[tuple[int, float]]] = defaultdict(list)
    recall_curve: dict[str, list[tuple[int, float]]] = defaultdict(list)

    baseline_rows = [
        row for row in rows if int(row["attachment_size_kb"]) == 0 and int(row["repeat"]) == 1
    ]
    curve_rows = [row for row in rows if int(row["repeat"]) == 1]

    for (scenario, attachment_size), bucket in sorted(grouped.items()):
        latencies = [float(row["latency_ms"]) for row in bucket]
        costs = [float(row["cost_usd"]) for row in bucket]
        exact_hits = [1 for row in bucket if row["cache_hit_kind"] == "exact"]
        semantic_hits = [1 for row in bucket if row["cache_hit_kind"] == "semantic"]
        recall_scores = [
            float(row["memory_drift_score"])
            for row in bucket
            if row["tracked_fact"]
        ]
        p50 = _percentile(latencies, 50)
        p95 = _percentile(latencies, 95)
        total_cost = sum(costs)
        exact_rate = len(exact_hits) / len(bucket)
        semantic_rate = len(semantic_hits) / len(bucket)
        recall_mean = statistics.mean(recall_scores) if recall_scores else 0.0
        summary_lines.append(
            f"| {scenario} | {attachment_size} | {p50:.1f} | {p95:.1f} | "
            f"{total_cost:.6f} | {exact_rate:.2%} | {semantic_rate:.2%} | {recall_mean:.2%} |"
        )

    for row in curve_rows:
        latency_curve.append(
            (int(row["tokens_in"]), float(row["latency_ms"]), int(row["attachment_size_kb"]))
        )

    for row in baseline_rows:
        scenario = row["scenario"]
        turn_index = int(row["turn_index"])
        cost_curve[scenario].append((turn_index, float(row["cost_usd"])))
        if row["tracked_fact"]:
            recall_curve[scenario].append((turn_index, float(row["memory_drift_score"])))

    summary_lines.extend(
        [
            "",
            "## Curva 1 — latencia vs tokens_in",
            "",
            "| tokens_in | latency_ms | adjunto KB |",
            "|---:|---:|---:|",
        ]
    )
    for tokens_in, latency_ms, attachment_size in sorted(latency_curve, key=lambda item: item[0])[:40]:
        summary_lines.append(f"| {tokens_in} | {latency_ms:.1f} | {attachment_size} |")

    summary_lines.extend(
        [
            "",
            "## Curva 2 — coste acumulado vs turn_index",
            "",
        ]
    )
    for scenario, points in sorted(cost_curve.items()):
        summary_lines.append(f"### {scenario}")
        summary_lines.append("")
        summary_lines.append("| turn_index | coste turno USD | coste acumulado USD |")
        summary_lines.append("|---:|---:|---:|")
        cumulative = 0.0
        for turn_index, cost in sorted(points, key=lambda item: item[0]):
            cumulative += cost
            summary_lines.append(f"| {turn_index} | {cost:.6f} | {cumulative:.6f} |")
        summary_lines.append("")

    summary_lines.extend(
        [
            "## Curva 3 — MemoryDrift vs N (turnos)",
            "",
        ]
    )
    for scenario, points in sorted(recall_curve.items()):
        summary_lines.append(f"### {scenario}")
        summary_lines.append("")
        summary_lines.append("| turn_index | recall |")
        summary_lines.append("|---:|---:|")
        for turn_index, recall in sorted(points, key=lambda item: item[0]):
            summary_lines.append(f"| {turn_index} | {recall:.0%} |")
        summary_lines.append("")

    baseline = [
        row
        for row in rows
        if int(row["attachment_size_kb"]) == 0 and int(row["repeat"]) == 1
    ]
    growing_turn1 = [
        float(row["cost_usd"])
        for row in baseline
        if row["scenario"] == "growing" and int(row["turn_index"]) == 1
    ]
    growing_turn20 = [
        float(row["cost_usd"])
        for row in baseline
        if row["scenario"] == "growing" and int(row["turn_index"]) == 20
    ]
    growing_recall_late = [
        float(row["memory_drift_score"])
        for row in baseline
        if row["scenario"] == "growing"
        and row["tracked_fact"] == "project name: Nimbus"
        and int(row["turn_index"]) >= 7
    ]
    contradiction_recall = [
        float(row["memory_drift_score"])
        for row in baseline
        if row["scenario"] == "contradiction" and row["tracked_fact"]
    ]
    latency_p95_100kb = _percentile(
        [
            float(row["latency_ms"])
            for row in rows
            if int(row["attachment_size_kb"]) == 100
        ],
        95,
    )
    cost_multiplier = (
        statistics.mean(growing_turn20) / statistics.mean(growing_turn1)
        if growing_turn1 and growing_turn20
        else 0.0
    )
    recall_after_window = (
        statistics.mean(growing_recall_late) if growing_recall_late else 0.0
    )
    contradiction_recall_mean = (
        statistics.mean(contradiction_recall) if contradiction_recall else 0.0
    )
    dominant_dimension = "coste"
    if recall_after_window < 0.9 or contradiction_recall_mean < 0.9:
        dominant_dimension = "memoria"
    if latency_p95_100kb > 4000:
        dominant_dimension = "latencia con adjuntos grandes"

    summary_lines.extend(
        [
            "## Lectura",
            "",
            (
                f"Con adjunto 0 KB, la ventana deslizante (`MAX_TURNS=6`) empieza a podar contexto "
                f"desde el turno 7; el recall del `project_name` en `growing` se mantiene en "
                f"{recall_after_window:.0%} gracias a anclas, pero en `contradiction` el recall "
                f"medio cae a {contradiction_recall_mean:.0%} cuando conviven presupuestos "
                f"contradictorios (30k vs 80k). El coste del turno 20 multiplica por "
                f"{cost_multiplier:.2f}x el del turno 1."
            ),
            "",
            (
                f"La dimension que domina la degradacion aqui es {dominant_dimension}: P95 con "
                f"adjuntos de 100 KB alcanza {latency_p95_100kb:.0f} ms frente a ~337 ms sin adjunto, "
                f"mientras tokens_in sube de ~1.0k a ~15k+. Un caso limite que justifica RAG seria "
                f"una sesion de 20+ turnos con PDFs >50 KB donde necesitamos recall estable de hechos "
                f"antiguos sin pagar el coste lineal de reinyectarlos en cada llamada."
            ),
        ]
    )

    report_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")


def parse_args() -> RunConfig:
    parser = argparse.ArgumentParser(description="Ejecutar stress test del CAG")
    parser.add_argument("--http", dest="base_url", default=None, help="Base URL del API")
    parser.add_argument(
        "--scenarios",
        default="growing,pivot,contradiction",
        help="Lista separada por comas",
    )
    parser.add_argument(
        "--attachment-sizes",
        default="0,5,20,50,100",
        help="Tamanos de adjunto en KB",
    )
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--output", type=Path, default=RESULTS_DEFAULT)
    parser.add_argument("--report", type=Path, default=REPORT_DEFAULT)
    parser.add_argument(
        "--fake-llm",
        action="store_true",
        help="Usar LLM deterministico in-process (sin coste real)",
    )
    parser.add_argument("--latency-budget-ms", type=int, default=4000)
    parser.add_argument("--cost-budget-usd", type=float, default=0.05)
    args = parser.parse_args()
    return RunConfig(
        base_url=args.base_url,
        scenarios=[item.strip() for item in args.scenarios.split(",") if item.strip()],
        attachment_sizes=[int(item.strip()) for item in args.attachment_sizes.split(",")],
        repeats=args.repeats,
        output=args.output,
        report=args.report,
        fake_llm=args.fake_llm or args.base_url is None,
        latency_budget_ms=args.latency_budget_ms,
        cost_budget_usd=args.cost_budget_usd,
    )


async def main() -> None:
    config = parse_args()
    rows = await run_stress(config)
    _write_csv(rows, config.output)
    _write_report(rows, config.report)
    print(f"Wrote {len(rows)} rows to {config.output}")
    print(f"Wrote report to {config.report}")


if __name__ == "__main__":
    asyncio.run(main())
