"""
LLM Service — CAG Architecture

Receives pre-rendered system and user prompts from the prompt loader and
dispatches them to the configured LLM provider (OpenAI or Anthropic).
"""

import openai
import anthropic

from app.config import settings


async def generate_estimation(system_prompt: str, user_message: str) -> dict:
    """
    Generate a software estimation using pre-rendered prompts.

    Args:
        system_prompt: Rendered system prompt from the Jinja2 loader.
        user_message: Rendered user prompt from the Jinja2 loader.

    Returns:
        A dict with keys: text, model, provider.
    """
    provider = settings.llm_provider.lower()

    if provider == "openai":
        return await _call_openai(system_prompt, user_message)
    elif provider == "anthropic":
        return await _call_anthropic(system_prompt, user_message)
    else:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{settings.llm_provider}'. "
            "Valid values are 'openai' or 'anthropic'."
        )


async def _call_openai(system_prompt: str, user_message: str) -> dict:
    client = openai.AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        temperature=0.3,
    )
    return {
        "text": response.choices[0].message.content or "",
        "model": settings.openai_model,
        "provider": "openai",
    }


async def _call_anthropic(system_prompt: str, user_message: str) -> dict:
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    response = await client.messages.create(
        model=settings.anthropic_model,
        max_tokens=2048,
        system=system_prompt,
        messages=[
            {"role": "user", "content": user_message},
        ],
        temperature=0.3,
    )
    return {
        "text": response.content[0].text if response.content else "",
        "model": settings.anthropic_model,
        "provider": "anthropic",
    }
