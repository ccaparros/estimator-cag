"""Shared evaluation metric primitives."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MetricResult:
    name: str
    score: float
    passed: bool
    details: str


class SchemaAdherenceMetric:
    """1.0 if required keys exist in the estimation output."""

    def evaluate(self, output: dict) -> MetricResult:
        required = {"total_horas", "equipo_recomendado", "duracion_estimada", "riesgos"}
        missing = sorted(required - set(output.keys()))
        passed = not missing
        return MetricResult(
            name="schema_adherence",
            score=1.0 if passed else 0.0,
            passed=passed,
            details=f"missing={missing}" if missing else "ok",
        )


class CostBoundsMetric:
    """1.0 if cost_usd is within the configured budget."""

    def __init__(self, budget_usd: float) -> None:
        self.budget_usd = budget_usd

    def evaluate(self, observation: dict) -> MetricResult:
        cost = float(observation.get("cost_usd", 0.0))
        passed = cost <= self.budget_usd
        return MetricResult(
            name="cost_bounds",
            score=1.0 if passed else 0.0,
            passed=passed,
            details=f"cost_usd={cost:.6f}; budget={self.budget_usd:.6f}",
        )


class ContentRecallMetric:
    """1.0 if needle appears in the model output text."""

    def __init__(self, needle: str) -> None:
        self.needle = needle

    def evaluate(self, output_text: str) -> MetricResult:
        passed = self.needle.lower() in output_text.lower()
        return MetricResult(
            name="content_recall",
            score=1.0 if passed else 0.0,
            passed=passed,
            details=f"needle={self.needle!r}",
        )
