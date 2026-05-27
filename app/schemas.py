from typing import Literal
from enum import Enum
from pydantic import BaseModel, Field


class ProjectType(str, Enum):
    MOBILE_APP = "mobile_app"
    WEB_SAAS = "web_saas"
    INTERNAL_TOOL = "internal_tool"
    DATA_PIPELINE = "data_pipeline"


class DetailLevel(str, Enum):
    SUMMARY = "summary"
    MEDIUM = "medium"
    DETAILED = "detailed"


class OutputFormat(str, Enum):
    PHASES_TABLE = "phases_table"
    LINE_ITEMS = "line_items"
    NARRATIVE = "narrative"


class EstimationRequest(BaseModel):
    description: str = Field(min_length=20, max_length=80000)
    project_type: ProjectType
    detail_level: DetailLevel
    output_format: OutputFormat


class ProjectMetadata(BaseModel):
    project_name: str | None = None
    assumed_team_size: str | None = None
    mentioned_technologies: list[str] = Field(default_factory=list)
    agreed_scope: str | None = None


# ── Structured output models ──────────────────────────────────────────────────

class PhaseRow(BaseModel):
    fase: str
    descripcion: str
    horas: int
    equipo: str
    confidence_pct: int = Field(ge=0, le=100)


class LineItem(BaseModel):
    tarea: str
    horas: int
    responsable: str
    incertidumbre: Literal["bajo", "medio", "alto"]


class Riesgo(BaseModel):
    descripcion: str
    probabilidad: Literal["baja", "media", "alta"]
    impacto: Literal["bajo", "medio", "alto"]


class EstimationOutput(BaseModel):
    fases: list[PhaseRow] | None = None
    tareas: list[LineItem] | None = None
    narrativa: str | None = None
    total_horas: int
    equipo_recomendado: str
    duracion_estimada: str
    riesgos: list[Riesgo]
    notas: str | None = None


class EstimationResponse(BaseModel):
    output: EstimationOutput
    prompt_version: str
    session_id: str | None = None
    project_metadata: ProjectMetadata | None = None
    turn_observed: "TurnObserved | None" = None


class TurnObserved(BaseModel):
    turn_index: int
    session_id: str
    enriched_transcript_chars: int
    attachments_total_chars: int
    messages_in_window: int
    anchors_count: int
    summary_chars: int
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: float
    cache_hit_kind: Literal["none", "exact", "semantic"]
    last_resolved_tier: str


class CreateSessionResponse(BaseModel):
    session_id: str


class SessionStateResponse(BaseModel):
    session_id: str
    project_metadata: ProjectMetadata
    history_messages: int
    message_count: int
    anchors_count: int
    summary_chars: int
    anchors: list[str]
    summary: str
    last_resolved_tier: str
    last_tier_rule: str
    last_turn_observed: TurnObserved | None = None
