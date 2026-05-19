"""In-process conversational session state for the estimator.

The store is intentionally volatile in this exercise: memory lives only for the
current API process so we can focus on conversational memory mechanics before
adding a database, Redis, or durable storage.
"""

from __future__ import annotations

import re
from uuid import uuid4

from pydantic import BaseModel, Field

from app.schemas import EstimationOutput, ProjectMetadata

MAX_TURNS = 6
TECHNOLOGY_KEYWORDS = [
    "React",
    "Angular",
    "Vue",
    "Next.js",
    "FastAPI",
    "Django",
    "Flask",
    "Python",
    "Node.js",
    "TypeScript",
    "PostgreSQL",
    "MySQL",
    "MongoDB",
    "Redis",
    "Docker",
    "Kubernetes",
    "Azure",
    "AWS",
    "GCP",
    "OpenAI",
    "Anthropic",
    "HubSpot",
    "Stripe",
    "Power BI",
]


class ConversationHistory(BaseModel):
    """Sliding-window conversation history for one estimation session.

    Only the latest N user+assistant turns are kept. The system prompt is not
    stored as raw history because it is regenerated from current project metadata
    on every model call.
    """

    max_turns: int = MAX_TURNS
    messages: list[dict[str, str]] = Field(default_factory=list)

    def add_user_message(self, content: str) -> None:
        self.messages.append({"role": "user", "content": content})
        self._trim_to_window()

    def add_assistant_message(self, content: str) -> None:
        self.messages.append({"role": "assistant", "content": content})
        self._trim_to_window()

    def to_messages_list(self, system_prompt: str) -> list[dict[str, str]]:
        return [{"role": "system", "content": system_prompt}, *self.messages]

    def _trim_to_window(self) -> None:
        max_messages = self.max_turns * 2
        if len(self.messages) <= max_messages:
            return
        self.messages = self.messages[-max_messages:]


class Session(BaseModel):
    """Volatile project session kept in process memory for this exercise phase."""

    session_id: str
    history: ConversationHistory = Field(default_factory=ConversationHistory)
    project_metadata: ProjectMetadata = Field(default_factory=ProjectMetadata)

    def update_project_metadata(
        self, transcript: str, estimation: EstimationOutput
    ) -> ProjectMetadata:
        self.project_metadata = merge_project_metadata(
            self.project_metadata,
            transcript=transcript,
            estimation=estimation,
        )
        return self.project_metadata


_SESSIONS: dict[str, Session] = {}


def create_session() -> Session:
    session = Session(session_id=str(uuid4()))
    _SESSIONS[session.session_id] = session
    return session


def get_session(session_id: str) -> Session | None:
    return _SESSIONS.get(session_id)


def clear_sessions() -> None:
    _SESSIONS.clear()


def merge_project_metadata(
    current: ProjectMetadata,
    transcript: str,
    estimation: EstimationOutput,
) -> ProjectMetadata:
    data = current.model_copy(deep=True)

    project_name = _extract_project_name(transcript)
    if project_name:
        data.project_name = project_name

    technologies = set(data.mentioned_technologies)
    lower_transcript = transcript.lower()
    for technology in TECHNOLOGY_KEYWORDS:
        if technology.lower() in lower_transcript:
            technologies.add(technology)
    data.mentioned_technologies = sorted(technologies, key=str.lower)

    if estimation.equipo_recomendado:
        data.assumed_team_size = estimation.equipo_recomendado

    scope = _extract_scope(transcript)
    if scope:
        data.agreed_scope = scope

    return data


def _extract_project_name(transcript: str) -> str | None:
    patterns = [
        r"(?:proyecto|producto)\s+(?:llamado|denominado)\s+([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ -]{2,50}?)(?:\s+(?:necesita|requiere|busca)|[\.,;\n]|$)",
        r"nombre\s+del\s+proyecto\s*[:\-]\s*([\wÁÉÍÓÚÑáéíóúñ -]{2,50}?)(?:[\.,;\n]|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, transcript, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip(" .,:;\n\t")
    return None


def _extract_scope(transcript: str) -> str | None:
    normalized = " ".join(transcript.strip().split())
    if not normalized:
        return None
    return normalized[:500]
