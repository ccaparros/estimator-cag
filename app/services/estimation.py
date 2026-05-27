"""Conversational estimation orchestration with per-turn observability."""

from __future__ import annotations

import hashlib
import re

import structlog
from fastapi import UploadFile

from app.prompts.loader import render_estimation_prompt
from app.schemas import (
    DetailLevel,
    EstimationRequest,
    EstimationResponse,
    OutputFormat,
    ProjectType,
    TurnObserved,
)
from app.services.attachment_service import (
    enrich_transcript_with_attachments,
    extract_attachments_text,
)
from app.services.llm_wrapper import LLMCallResult, generate_estimation_from_messages
from app.sessions import Session

logger = structlog.get_logger()

_EXACT_CACHE: dict[str, LLMCallResult] = {}


class EstimationService:
    async def estimate_conversational(
        self,
        session: Session,
        *,
        transcript: str,
        project_type: ProjectType,
        detail_level: DetailLevel,
        output_format: OutputFormat,
        prompt_version: str = "v1",
        attachments: list[UploadFile] | None = None,
    ) -> EstimationResponse:
        attachments_text = await extract_attachments_text(attachments)
        attachments_total_chars = len(attachments_text)
        enriched_transcript = enrich_transcript_with_attachments(transcript, attachments_text)

        request = EstimationRequest(
            description=enriched_transcript,
            project_type=project_type,
            detail_level=detail_level,
            output_format=output_format,
        )
        system, user = render_estimation_prompt(
            request,
            version=prompt_version,
            project_metadata=session.project_metadata,
        )

        session.history.add_user_message(user)
        messages = session.history.to_messages_list(system)
        cache_key = _cache_key(session.session_id, enriched_transcript)
        cache_hit_kind = "none"
        llm_result: LLMCallResult

        if cache_key in _EXACT_CACHE:
            llm_result = _EXACT_CACHE[cache_key]
            cache_hit_kind = "exact"
        else:
            llm_result = await generate_estimation_from_messages(messages)
            _EXACT_CACHE[cache_key] = llm_result

        result = llm_result.output
        session.history.add_assistant_message(result.model_dump_json())
        session.turn_count += 1
        session.update_anchors(enriched_transcript)
        session.update_summary(enriched_transcript)
        session.resolve_tier(detail_level=detail_level)
        project_metadata = session.update_project_metadata(enriched_transcript, result)

        turn_observed = TurnObserved(
            turn_index=session.turn_count,
            session_id=session.session_id,
            enriched_transcript_chars=len(enriched_transcript),
            attachments_total_chars=attachments_total_chars,
            messages_in_window=len(session.history.messages),
            anchors_count=len(session.anchors),
            summary_chars=len(session.summary),
            tokens_in=llm_result.tokens_in,
            tokens_out=llm_result.tokens_out,
            cost_usd=llm_result.cost_usd,
            latency_ms=llm_result.latency_ms,
            cache_hit_kind=cache_hit_kind,
            last_resolved_tier=session.last_resolved_tier,
        )
        session.last_turn_observed = turn_observed

        logger.info(
            "turn_observed",
            turn_index=turn_observed.turn_index,
            session_id=turn_observed.session_id,
            enriched_transcript_chars=turn_observed.enriched_transcript_chars,
            attachments_total_chars=turn_observed.attachments_total_chars,
            messages_in_window=turn_observed.messages_in_window,
            anchors_count=turn_observed.anchors_count,
            summary_chars=turn_observed.summary_chars,
            tokens_in=turn_observed.tokens_in,
            tokens_out=turn_observed.tokens_out,
            cost_usd=turn_observed.cost_usd,
            latency_ms=turn_observed.latency_ms,
            cache_hit_kind=turn_observed.cache_hit_kind,
            last_resolved_tier=turn_observed.last_resolved_tier,
        )

        return EstimationResponse(
            output=result,
            prompt_version=prompt_version,
            session_id=session.session_id,
            project_metadata=project_metadata,
            turn_observed=turn_observed,
        )


def _cache_key(session_id: str, enriched_transcript: str) -> str:
    digest = hashlib.sha256(f"{session_id}:{enriched_transcript}".encode()).hexdigest()
    return digest


def clear_exact_cache() -> None:
    _EXACT_CACHE.clear()
