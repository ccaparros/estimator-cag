"""Observable LLM wrapper — returns latency, tokens, and cost per call."""

from __future__ import annotations

import time
from dataclasses import dataclass

import anthropic
import openai

from app.config import settings
from app.schemas import EstimationOutput

Message = dict[str, str]

# USD per 1M tokens (input, output)
MODEL_COSTS: dict[str, dict[str, float]] = {
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "claude-haiku-4-5": {"input": 0.80, "output": 4.00},
    "claude-sonnet-4-5": {"input": 3.00, "output": 15.00},
}


@dataclass(frozen=True)
class LLMCallResult:
    output: EstimationOutput
    latency_ms: float
    tokens_in: int
    tokens_out: int
    cost_usd: float
    model: str
    provider: str


def _estimate_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    rates = MODEL_COSTS.get(model, {"input": 1.0, "output": 3.0})
    return (tokens_in * rates["input"] + tokens_out * rates["output"]) / 1_000_000


async def generate_estimation_from_messages(messages: list[Message]) -> LLMCallResult:
    provider = settings.llm_provider.lower()
    started = time.perf_counter()

    if provider == "openai":
        result = await _call_openai(messages)
    elif provider == "anthropic":
        result = await _call_anthropic(messages)
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{settings.llm_provider}'. "
            "Valid values are 'openai' or 'anthropic'."
        )

    latency_ms = (time.perf_counter() - started) * 1000
    return LLMCallResult(
        output=result.output,
        latency_ms=latency_ms,
        tokens_in=result.tokens_in,
        tokens_out=result.tokens_out,
        cost_usd=result.cost_usd,
        model=result.model,
        provider=provider,
    )


@dataclass(frozen=True)
class _ProviderUsage:
    output: EstimationOutput
    tokens_in: int
    tokens_out: int
    cost_usd: float
    model: str


async def _call_openai(messages: list[Message]) -> _ProviderUsage:
    model = settings.openai_model
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.beta.chat.completions.parse(
        model=model,
        messages=messages,
        response_format=EstimationOutput,
        temperature=0.3,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI no devolvió una respuesta estructurada válida.")

    usage = response.usage
    tokens_in = usage.prompt_tokens if usage else 0
    tokens_out = usage.completion_tokens if usage else 0
    return _ProviderUsage(
        output=parsed,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost_usd=_estimate_cost(model, tokens_in, tokens_out),
        model=model,
    )


async def _call_anthropic(messages: list[Message]) -> _ProviderUsage:
    model = settings.anthropic_model
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    system_prompt = ""
    anthropic_messages: list[Message] = []
    for message in messages:
        if message["role"] == "system":
            system_prompt = message["content"]
        else:
            anthropic_messages.append(message)

    tool_schema = {
        "name": "estimation_output",
        "description": "Salida estructurada de la estimación de software.",
        "input_schema": EstimationOutput.model_json_schema(),
    }
    response = await client.messages.create(
        model=model,
        max_tokens=4096,
        system=system_prompt,
        messages=anthropic_messages,
        tools=[tool_schema],
        tool_choice={"type": "tool", "name": "estimation_output"},
    )
    for block in response.content:
        if block.type == "tool_use" and block.name == "estimation_output":
            tokens_in = response.usage.input_tokens
            tokens_out = response.usage.output_tokens
            return _ProviderUsage(
                output=EstimationOutput.model_validate(block.input),
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                cost_usd=_estimate_cost(model, tokens_in, tokens_out),
                model=model,
            )
    raise ValueError("Anthropic no devolvió un bloque tool_use con la estimación.")
