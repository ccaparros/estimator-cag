import pytest

from evals.metrics import MetricResult
from evals.stress.metrics import CostBudgetMetric, LatencyBudgetMetric, MemoryDriftMetric


def test_latency_budget_metric_passes_within_budget():
    metric = LatencyBudgetMetric(budget_ms=4000)
    result = metric.evaluate({"latency_ms": 2500.0})
    assert result.passed is True
    assert result.score == 1.0


def test_latency_budget_metric_fails_above_budget():
    metric = LatencyBudgetMetric(budget_ms=4000)
    result = metric.evaluate({"latency_ms": 4000.1})
    assert result.passed is False
    assert result.score == 0.0


def test_cost_budget_metric_boundary():
    metric = CostBudgetMetric(budget_usd=0.01)
    passing = metric.evaluate({"cost_usd": 0.01})
    failing = metric.evaluate({"cost_usd": 0.0100001})
    assert isinstance(passing, MetricResult)
    assert passing.passed is True
    assert failing.passed is False


def test_memory_drift_metric_finds_fact_in_anchors():
    metric = MemoryDriftMetric("project name: Nimbus")
    snapshot = {
        "summary": "resumen corto",
        "anchors": ["project name: Nimbus", "stack includes React"],
        "project_metadata": {"project_name": None, "mentioned_technologies": []},
    }
    result = metric.evaluate(snapshot)
    assert result.passed is True


def test_memory_drift_metric_fails_when_fact_missing():
    metric = MemoryDriftMetric("budget locked: 30000 EUR")
    snapshot = {
        "summary": "sin presupuesto",
        "anchors": ["project name: Ledger"],
        "project_metadata": {
            "project_name": "Ledger",
            "mentioned_technologies": [],
            "agreed_scope": "alcance inicial",
        },
    }
    result = metric.evaluate(snapshot)
    assert result.passed is False
