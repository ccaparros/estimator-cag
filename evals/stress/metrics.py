"""Stress-test metrics tied to turn_observed and session snapshots."""

from __future__ import annotations

from evals.metrics import MetricResult


class LatencyBudgetMetric:
    """1.0 si latency_ms <= budget_ms; 0.0 si no."""

    def __init__(self, budget_ms: int) -> None:
        self.budget_ms = budget_ms

    def evaluate(self, observation: dict) -> MetricResult:
        latency_ms = float(observation.get("latency_ms", 0.0))
        passed = latency_ms <= self.budget_ms
        return MetricResult(
            name="latency_budget",
            score=1.0 if passed else 0.0,
            passed=passed,
            details=f"latency_ms={latency_ms:.2f}; budget_ms={self.budget_ms}",
        )


class CostBudgetMetric:
    """1.0 si cost_usd <= budget_usd; 0.0 si no."""

    def __init__(self, budget_usd: float) -> None:
        self.budget_usd = budget_usd

    def evaluate(self, observation: dict) -> MetricResult:
        cost_usd = float(observation.get("cost_usd", 0.0))
        passed = cost_usd <= self.budget_usd
        return MetricResult(
            name="cost_budget",
            score=1.0 if passed else 0.0,
            passed=passed,
            details=f"cost_usd={cost_usd:.6f}; budget_usd={self.budget_usd:.6f}",
        )


class MemoryDriftMetric:
    """1.0 si el fact declarado aparece en summary, anchors o ProjectMetadata."""

    def __init__(
        self,
        fact: str,
        where: list[str] | None = None,
    ) -> None:
        self.fact = fact
        self.where = where or ["summary", "anchors", "metadata"]

    def evaluate(self, session_snapshot: dict) -> MetricResult:
        haystack_parts: list[str] = []
        if "summary" in self.where:
            haystack_parts.append(str(session_snapshot.get("summary", "")))
        if "anchors" in self.where:
            anchors = session_snapshot.get("anchors", [])
            haystack_parts.append("\n".join(str(item) for item in anchors))
        if "metadata" in self.where:
            metadata = session_snapshot.get("project_metadata", {})
            haystack_parts.extend(
                [
                    str(metadata.get("project_name") or ""),
                    str(metadata.get("assumed_team_size") or ""),
                    str(metadata.get("agreed_scope") or ""),
                    " ".join(metadata.get("mentioned_technologies", [])),
                ]
            )

        haystack = "\n".join(haystack_parts).lower()
        passed = self.fact.lower() in haystack
        return MetricResult(
            name="memory_drift",
            score=1.0 if passed else 0.0,
            passed=passed,
            details=f"fact={self.fact!r}; where={self.where}",
        )
