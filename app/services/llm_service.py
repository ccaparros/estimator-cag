"""
LLM Service — CAG Architecture

Receives pre-rendered system and user prompts from the prompt loader and
dispatches them to the configured LLM provider (OpenAI or Anthropic).
Uses Structured Outputs to guarantee a typed EstimationOutput response.
"""

import openai
import anthropic

from app.config import settings
from app.schemas import EstimationOutput

Message = dict[str, str]


async def generate_estimation(system_prompt: str, user_message: str) -> EstimationOutput:
    """
    Generate a software estimation using pre-rendered prompts.

    Args:
        system_prompt: Rendered system prompt from the Jinja2 loader.
        user_message: Rendered user prompt from the Jinja2 loader.

    Returns:
        A validated EstimationOutput instance.
    """
    return await generate_estimation_from_messages(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}]
    )


async def generate_estimation_from_messages(messages: list[Message]) -> EstimationOutput:
    """Generate an estimation from a full conversation message list."""
    provider = settings.llm_provider.lower()

    if provider == "openai":
        return await _call_openai(messages)
    elif provider == "anthropic":
        return await _call_anthropic(messages)
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{settings.llm_provider}'. "
            "Valid values are 'openai' or 'anthropic'."
        )


async def _call_openai(messages: list[Message]) -> EstimationOutput:
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.beta.chat.completions.parse(
        model=settings.openai_model,
        messages=messages,
        response_format=EstimationOutput,
        temperature=0.3,
    )
    parsed = response.choices[0].message.parsed
    if parsed is None:
        raise ValueError("OpenAI no devolvió una respuesta estructurada válida.")
    return parsed


async def _call_anthropic(messages: list[Message]) -> EstimationOutput:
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
        model=settings.anthropic_model,
        max_tokens=4096,
        system=system_prompt,
        messages=anthropic_messages,
        tools=[tool_schema],
        tool_choice={"type": "tool", "name": "estimation_output"},
    )
    for block in response.content:
        if block.type == "tool_use" and block.name == "estimation_output":
            return EstimationOutput.model_validate(block.input)
    raise ValueError("Anthropic no devolvió un bloque tool_use con la estimación.")
