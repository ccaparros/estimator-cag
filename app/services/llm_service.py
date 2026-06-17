"""
LLM Service — CAG Architecture

Receives pre-rendered system and user prompts from the prompt loader and
dispatches them to the configured LLM provider (OpenAI or Anthropic).
Uses Structured Outputs to guarantee a typed EstimationOutput response.
"""

from app.services.llm_wrapper import generate_estimation_from_messages as _generate
from app.schemas import EstimationOutput

Message = dict[str, str]


async def generate_estimation(system_prompt: str, user_message: str) -> EstimationOutput:
    result = await _generate(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_message}]
    )
    return result.output


async def generate_estimation_from_messages(messages: list[Message]) -> EstimationOutput:
    result = await _generate(messages)
    return result.output
