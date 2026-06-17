from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from app.schemas import EstimationRequest, ProjectMetadata

_PROMPTS_DIR = Path(__file__).parent


def render_estimation_prompt(
    request: EstimationRequest,
    version: str = "v1",
    project_metadata: ProjectMetadata | dict | None = None,
) -> tuple[str, str]:
    """Render system and user prompt templates for an estimation request.

    Args:
        request: The typed estimation request with all parameters.
        version: Prompt version folder to use (e.g. "v1", "v2").
        project_metadata: Known facts for the active conversational session.

    Returns:
        A tuple of (system_prompt, user_prompt) ready to send to the model.
    """
    templates_dir = _PROMPTS_DIR / "estimation" / version
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )

    context = request.model_dump()
    if isinstance(project_metadata, ProjectMetadata):
        context["project_metadata"] = project_metadata.model_dump()
    else:
        context["project_metadata"] = project_metadata or {}

    system = env.get_template("system.j2").render(**context)
    user = env.get_template("user.j2").render(**context)

    return system, user
