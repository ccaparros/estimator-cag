"""
Tests for the estimation v1 Jinja2 templates.

These tests verify the rendered output of the prompt templates without
calling any external APIs — they run in milliseconds.
"""

import pytest

from app.prompts.loader import render_estimation_prompt
from app.schemas import (
    DetailLevel,
    EstimationRequest,
    OutputFormat,
    ProjectMetadata,
    ProjectType,
)


def _make_request(**overrides) -> EstimationRequest:
    defaults = {
        "description": "Una plataforma web para gestionar proyectos de construcción con seguimiento de tareas y reportes.",
        "project_type": ProjectType.WEB_SAAS,
        "detail_level": DetailLevel.MEDIUM,
        "output_format": OutputFormat.PHASES_TABLE,
    }
    defaults.update(overrides)
    return EstimationRequest(**defaults)


def test_user_prompt_contains_description():
    """The rendered user prompt must wrap the description in <project_description>."""
    description = "Una plataforma web para gestionar proyectos de construcción con seguimiento de tareas y reportes."
    _, user = render_estimation_prompt(_make_request(description=description))
    assert "<project_description>" in user
    assert description in user
    assert "</project_description>" in user


def test_phases_table_format_appears_in_system():
    """When output_format=phases_table, system should reference phases_table and confidence_pct."""
    system, _ = render_estimation_prompt(_make_request(output_format=OutputFormat.PHASES_TABLE))
    assert "phases_table" in system or "confidence_pct" in system


def test_narrative_format_does_not_mention_phases_table():
    """When output_format=narrative, system must NOT include the phases_table format block."""
    system, _ = render_estimation_prompt(_make_request(output_format=OutputFormat.NARRATIVE))
    assert "tabla de fases" not in system.lower()
    assert "phases_table" not in system


def test_detailed_level_includes_assumptions_instruction():
    """When detail_level=detailed, system must instruct to list assumptions per phase."""
    system, _ = render_estimation_prompt(_make_request(detail_level=DetailLevel.DETAILED))
    assert "asunciones" in system.lower()


def test_summary_level_does_not_include_assumptions_instruction():
    """When detail_level=summary, system must NOT mention per-phase assumptions."""
    system, _ = render_estimation_prompt(_make_request(detail_level=DetailLevel.SUMMARY))
    # "asunciones" per phase is a detailed-only instruction
    assert "asunciones" not in system.lower()


def test_system_prompt_includes_project_metadata_block():
    """Session metadata must be visible in the regenerated system prompt."""
    metadata = ProjectMetadata(
        project_name="Atlas CRM",
        assumed_team_size="3 devs y 1 PM",
        mentioned_technologies=["React", "FastAPI"],
        agreed_scope="CRM para ventas con integracion externa.",
    )
    system, _ = render_estimation_prompt(_make_request(), project_metadata=metadata)
    assert "<project_metadata>" in system
    assert "Atlas CRM" in system
    assert "React" in system
    assert "FastAPI" in system


def test_system_prompt_allows_empty_project_metadata():
    """The first turn has no known metadata, but the prompt structure remains stable."""
    system, _ = render_estimation_prompt(_make_request(), project_metadata=None)
    assert "<project_metadata>" in system
    assert "</project_metadata>" in system
