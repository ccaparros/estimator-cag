# Estimador CAG

Servicio FastAPI con arquitectura **CAG (Context-Augmented Generation)** que recibe la transcripción de una reunión con un cliente y devuelve una estimación de software detallada generada por un LLM.

Desde la sesión 05 también soporta **memoria conversacional en proceso**: una sesión conserva los últimos turnos de conversación, separa los hechos estables del proyecto en `project_metadata` y acepta adjuntos PDF/DOCX para enriquecer la transcripción.

## ¿Por qué CAG?

El contexto de referencia (ejemplos de estimaciones previas) cabe en la ventana de contexto del modelo. No necesitamos base de datos ni retrieval — el contexto viaja directamente en cada llamada. Esto nos permite centrarnos en la lógica de negocio y la calidad del prompt.

```
[Transcripción + adjuntos] → [system prompt + ejemplos + project_metadata] → [LLM] → [Estimación estructurada]
```

La memoria de esta fase es volátil: vive en un diccionario del proceso FastAPI. Si el servidor se reinicia, las sesiones se pierden. Esto es intencional para aislar el patrón de memoria conversacional antes de introducir BBDD, Redis o RAG.

## Estructura del proyecto

```
estimador-cag/
├── app/
│   ├── main.py                   # FastAPI app + /health
│   ├── config.py                 # Pydantic Settings (carga .env)
│   ├── schemas.py                # Modelos Pydantic: request, output estructurado, sesión
│   ├── sessions.py               # Memoria conversacional en proceso + extracción de metadata
│   ├── routers/
│   │   └── estimations.py        # POST /estimate, /sessions y /sessions/{id}/estimate
│   ├── services/
│   │   ├── attachment_service.py # Extracción local de texto PDF/DOCX
│   │   └── llm_service.py        # Llamadas a OpenAI / Anthropic con Structured Outputs
│   ├── prompts/
│   │   └── estimation/v1/        # Templates Jinja2 versionados
│   └── context/
│       └── examples.py           # Ejemplos estáticos inyectados en el prompt (CAG)
├── streamlit_app.py              # Interfaz web con formulario tipado
├── tests/
│   ├── prompts/test_estimation_v1.py   # Tests de renderizado Jinja2 (sin LLM)
│   └── test_sessions.py               # Tests de sesiones con cliente ASGI falso
├── transcription_sample.md       # Transcripción de muestra para pruebas manuales
├── .env.example                  # Plantilla de variables de entorno
└── pyproject.toml
```

## Setup

### 1. Requisitos previos

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) instalado

### 2. Instalar dependencias

```bash
uv sync
```

### 3. Configurar variables de entorno

Copia `.env.example` a `.env` y rellena tus API keys:

```bash
cp .env.example .env
```

Variables disponibles:

| Variable | Descripción | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | Proveedor LLM: `openai` o `anthropic` | `openai` |
| `OPENAI_API_KEY` | API key de OpenAI | — |
| `OPENAI_MODEL` | Modelo de OpenAI | `gpt-4o-mini` |
| `ANTHROPIC_API_KEY` | API key de Anthropic | — |
| `ANTHROPIC_MODEL` | Modelo de Anthropic | `claude-haiku-4-5` |
| `APP_ENV` | Entorno de ejecución | `development` |

## Cómo levantar el servicio

### API (FastAPI + uvicorn)

```bash
uv run uvicorn app.main:app --reload
```

La API queda disponible en `http://localhost:8000`.  
Documentación interactiva: `http://localhost:8000/docs`

### Interfaz web (Streamlit)

Con la API corriendo en otro terminal:

```bash
uv run streamlit run streamlit_app.py
```

La interfaz abre en `http://localhost:8501`.

## Cómo ejecutar los tests

```bash
# Todos los tests
uv run pytest

# Solo tests de prompts (sin LLM, < 1 s)
uv run pytest tests/prompts/ -v

# Solo tests de sesiones (sin LLM, con cliente ASGI)
uv run pytest tests/test_sessions.py -v

# Con cobertura
uv run pytest --cov=app
```

## Structured Outputs

La respuesta del LLM es un objeto Pydantic validado (`EstimationOutput`), no texto libre:

| Campo | Cuándo se rellena |
|---|---|
| `fases` | `output_format = phases_table` |
| `tareas` | `output_format = line_items` |
| `narrativa` | `output_format = narrative` |
| `total_horas`, `duracion_estimada`, `equipo_recomendado`, `riesgos`, `notas` | Siempre |

- **OpenAI**: se usa `client.beta.chat.completions.parse(response_format=EstimationOutput)`. El SDK convierte el modelo Pydantic a JSON Schema y valida la respuesta automáticamente.
- **Anthropic**: se usa `tools` con el schema de `EstimationOutput` y `tool_choice` forzado — equivalente a structured outputs en la API de Anthropic.

## Adjuntos: camino elegido (extracción local)

Se eligió **extracción local de texto** frente a otras alternativas (Document Intelligence, LlamaParse, etc.) porque:

- Sin dependencias externas ni costes adicionales por documento.
- Suficiente para transcripciones y especificaciones en texto plano.
- Fácil de sustituir en el futuro si se necesita OCR o tablas complejas.

### Bibliotecas usadas

| Formato | Biblioteca | Motivo |
|---|---|---|
| PDF | `pypdf` | Ligera, sin dependencias nativas, extrae texto de PDFs generados digitalmente |
| DOCX | `python-docx` | Estándar de facto para documentos Word, lee párrafos directamente |

### Flujo de los adjuntos

```
POST /sessions/{id}/estimate  (multipart/form-data)
  ├── transcript   (campo de texto)
  └── attachments  (lista de ficheros PDF/DOCX, opcional)
        │
        ▼  attachment_service.extract_attachments_text()
        │  - Lee bytes de cada fichero
        │  - Extrae texto (pypdf / python-docx)
        │  - Trunca a MAX_ATTACHMENT_CHARS (12 000) para no saturar el contexto
        │
        ▼  enrich_transcript_with_attachments(transcript, attachments_text)
        │  - Concatena el texto extraído al final de la transcripción
        │
        ▼  render_estimation_prompt(enriched_transcript, ...)
           - El LLM recibe transcripción + adjuntos en un único bloque de contexto
```

## Extracción de `project_metadata`

`project_metadata` es un objeto que acumula hechos estables del proyecto a lo largo de los turnos de una sesión. Se actualiza tras cada estimación en `sessions.merge_project_metadata()`.

### Campos y cómo se extraen

| Campo | Método de extracción |
|---|---|
| `project_name` | Regex sobre la transcripción: detecta patrones como _"proyecto llamado X"_ o _"nombre del proyecto: X"_ |
| `mentioned_technologies` | Lista de keywords conocidas (`React`, `FastAPI`, `PostgreSQL`, `Azure`…) buscadas por coincidencia en el texto. Se acumulan entre turnos. |
| `assumed_team_size` | Se toma directamente de `EstimationOutput.equipo_recomendado` devuelto por el LLM en cada turno. |
| `agreed_scope` | Primeros 500 caracteres normalizados de la transcripción del turno actual. |

### Por qué extracción basada en reglas y no LLM

El `project_metadata` se extrae **sin llamada adicional al LLM** para:
- No añadir latencia ni coste en cada turno.
- Mantener la lógica determinista y testable.
- El campo más rico (`assumed_team_size`) ya viene gratis en la respuesta estructurada del LLM.

La extracción regex puede mejorarse con un LLM de extracción dedicado (p. ej. una llamada secundaria con función/tool) si se necesita más precisión en producción.

## Endpoints principales

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Health check |
| `POST` | `/api/v1/sessions` | Crea una nueva sesión conversacional |
| `GET` | `/api/v1/sessions/{id}` | Estado de la sesión y `project_metadata` |
| `POST` | `/api/v1/estimate` | Estimación sin sesión (stateless) |
| `POST` | `/api/v1/sessions/{id}/estimate` | Estimación con memoria conversacional y adjuntos |


El servidor estará disponible en `http://localhost:8000`.

## Arrancar el cliente Streamlit

```bash
uv run streamlit run streamlit_app.py
```

El cliente crea una sesión conversacional al cargar, permite subir varios adjuntos PDF/DOCX y muestra el `project_metadata` en la barra lateral.

## Endpoints

### `GET /health`

Comprueba que el servicio está activo.

```bash
curl http://localhost:8000/health
```

```json
{
  "status": "ok",
  "provider": "openai",
  "model": "gpt-4o-mini",
  "env": "development"
}
```

### `POST /api/v1/estimate`

Endpoint transaccional original. Recibe parámetros tipados en JSON y devuelve una estimación generada por el LLM, sin memoria entre llamadas.

```bash
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "description": "En la reunión con el equipo de marketing, el cliente explicó que necesita una landing page con formulario de contacto, integración con HubSpot y una sección de blog.",
    "project_type": "web_saas",
    "detail_level": "medium",
    "output_format": "phases_table"
  }'
```

**Response:**

```json
{
  "output": {
    "fases": [],
    "tareas": null,
    "narrativa": null,
    "total_horas": 120,
    "equipo_recomendado": "2 devs y 1 PM",
    "duracion_estimada": "4 semanas",
    "riesgos": [],
    "notas": null
  },
  "prompt_version": "v1",
  "session_id": null,
  "project_metadata": null
}
```

### `POST /api/v1/sessions`

Crea una sesión conversacional vacía.

```bash
curl -X POST http://localhost:8000/api/v1/sessions
```

```json
{
  "session_id": "4a8b03ac-1b31-48fa-a454-b2b196fbfd1b"
}
```

### `GET /api/v1/sessions/{session_id}`

Devuelve el estado visible de una sesión: metadata del proyecto y número de mensajes conservados en la ventana.

```bash
curl http://localhost:8000/api/v1/sessions/4a8b03ac-1b31-48fa-a454-b2b196fbfd1b
```

### `POST /api/v1/sessions/{session_id}/estimate`

Endpoint multi-turno. Acepta `multipart/form-data` con la transcripción, parámetros tipados y adjuntos opcionales.

Campos:

- `transcript`: texto de la transcripción.
- `project_type`: `mobile_app`, `web_saas`, `internal_tool` o `data_pipeline`.
- `detail_level`: `summary`, `medium` o `detailed`.
- `output_format`: `phases_table`, `line_items` o `narrative`.
- `prompt_version`: opcional, por defecto `v1`.
- `attachments`: lista opcional de PDF/DOCX.

```bash
curl -X POST http://localhost:8000/api/v1/sessions/4a8b03ac-1b31-48fa-a454-b2b196fbfd1b/estimate \
  -F "transcript=El proyecto llamado Atlas CRM necesita una plataforma web con React y FastAPI." \
  -F "project_type=web_saas" \
  -F "detail_level=medium" \
  -F "output_format=narrative" \
  -F "attachments=@specs.pdf"
```

La respuesta conserva el schema de estimación y añade `session_id` y `project_metadata`.

## Memoria conversacional

La memoria se divide en dos piezas:

- `ConversationHistory`: guarda solo los últimos 6 turnos user+assistant mediante ventana deslizante. El system prompt se regenera en cada llamada y no se conserva como historial bruto.
- `ProjectMetadata`: guarda hechos estables del proyecto: `project_name`, `assumed_team_size`, `mentioned_technologies` y `agreed_scope`.

La ventana deslizante es el punto de partida razonable porque controla el coste y evita reenviar todo el historial. Más adelante puede sustituirse por resumen acumulativo, anclas o estrategias híbridas.

## Adjuntos

Se eligió el **Camino B: extracción local**.

- PDF: extracción con `pypdf`.
- Word: extracción con `python-docx` para `.docx`.
- `.doc` binario clásico no está soportado; el endpoint devuelve un error claro y pide PDF o DOCX.

La razón de esta decisión es mantener independencia del proveedor LLM. El mismo prompt enriquecido funciona con OpenAI o Anthropic y prepara el proyecto para chunking/RAG sin acoplarse a una Files API concreta.

Los adjuntos se concatenan a la transcripción con separadores claros:

```text
--- attachment: specs.pdf ---
Contenido extraído...
```

## Extracción de `project_metadata`

Para esta fase se usa una heurística simple, no una segunda llamada al LLM. La heurística detecta:

- Nombre de proyecto con patrones como `proyecto llamado ...` o `nombre del proyecto: ...`.
- Tecnologías mediante una lista de palabras clave extensible.
- Equipo asumido desde `equipo_recomendado` de la estimación estructurada.
- Alcance acordado como una síntesis corta de la última transcripción enriquecida.

Esta opción es barata, rápida y suficiente para visualizar la separación entre historial conversacional y hechos del proyecto.

### Swagger UI

Accede a la documentación interactiva en: [http://localhost:8000/docs](http://localhost:8000/docs)

## Validación automática

### Tests

```bash
uv run pytest
```

Los tests cubren renderizado de prompts, metadata en el system prompt, creación de sesiones, adjuntos vía multipart y ventana deslizante.

### Script local

```bash
bash scripts/validate.sh
```

Verifica la estructura del proyecto, arranca el servidor, comprueba `/health` y prueba el endpoint `/api/v1/estimate`.

### GitHub Actions

El workflow `.github/workflows/validate.yml` se ejecuta automáticamente en cada push a `main` y en pull requests.

Configura los siguientes secrets en tu repositorio:
- `OPENAI_API_KEY`
- `ANTHROPIC_API_KEY` (opcional si usas solo OpenAI)

## Transcripción de muestra

Ver [`transcription_sample.md`](transcription_sample.md) para una transcripción de ejemplo que puedes usar en las pruebas.

---

## Sesión 07 — Embedding pipeline

### Endpoint `POST /embeddings/ingest`

Recibe una lista de presupuestos históricos en formato JSON, los parte en chunks estructurales (un componente = un chunk), genera embeddings con `text-embedding-3-small` de OpenAI y devuelve los vectores en memoria.

```bash
curl -X POST http://localhost:8000/embeddings/ingest \
  -H "Content-Type: application/json" \
  -d @data/budgets_sample.json_wrapped
```

O usa el cuerpo directamente:

```bash
curl -X POST http://localhost:8000/embeddings/ingest \
  -H "Content-Type: application/json" \
  -d '{"budgets": [...]}'
```

También disponible en la Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs) → sección **embeddings**.

**Response schema:**
```json
{
  "chunks": [
    {
      "chunk_id": "BUD-2024-001::AUTH-001",
      "text": "...",
      "metadata": { "budget_id": "...", "component_id": "...", ... },
      "token_count": 87,
      "embedding": [0.012, -0.034, ...]
    }
  ],
  "stats": {
    "total_budgets": 3,
    "total_chunks": 9,
    "total_tokens": 1234,
    "estimated_cost_usd": 0.0000247
  }
}
```

### Script `scripts/compare.py`

Toma dos textos, los embeda con `text-embedding-3-small` y devuelve la similitud coseno entre ambos.

**Fuera del contenedor** (requiere `.env` en la raíz del proyecto):

```bash
uv run python scripts/compare.py \
  --text-a "OAuth 2.0 authentication backend with JWT tokens for fintech mobile app" \
  --text-b "Authorization service using JSON Web Tokens for a banking application"
```

**Dentro del contenedor:**

```bash
docker compose exec servicio_ia python scripts/compare.py \
  --text-a "OAuth 2.0 authentication backend with JWT tokens for fintech mobile app" \
  --text-b "Authorization service using JSON Web Tokens for a banking application"
```

**Salida esperada:**
```
Text A: OAuth 2.0 authentication backend with JWT tokens for fintech mobile app
Text B: Authorization service using JSON Web Tokens for a banking application
Cosine similarity: 0.8XXX
```

Los resultados del sanity check con tres parejas de textos están en [`app/embedding_pipeline/SANITY_CHECK.md`](app/embedding_pipeline/SANITY_CHECK.md).
