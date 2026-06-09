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
│   ├── context/
│   │   └── examples.py           # Ejemplos estáticos inyectados en el prompt (CAG)
│   ├── embedding_pipeline/
│   │   ├── chunker.py            # JSONStructuralChunker (1 BudgetComponent → 1 Chunk)
│   │   ├── embedder.py           # OpenAIEmbedder (text-embedding-3-small, batched)
│   │   ├── router.py             # POST /embeddings/ingest y /embeddings/search
│   │   └── schemas.py            # Modelos Pydantic del pipeline (request/response)
│   └── db/
│       ├── models.py             # Modelos SQLAlchemy: Document, Chunk (pgvector)
│       └── session.py            # Engine async + factory de sesiones (DATABASE_URL)
├── alembic/                      # Migraciones (plantilla async, tipo `vector` registrado)
│   └── versions/0001_initial_schema.py
├── streamlit_app.py              # Interfaz web con formulario tipado
├── tests/
│   ├── prompts/test_estimation_v1.py   # Tests de renderizado Jinja2 (sin LLM)
│   └── test_sessions.py               # Tests de sesiones con cliente ASGI falso
├── query_examples.py             # Cinco queries representativas contra POST /search
├── transcription_sample.md       # Transcripción de muestra para pruebas manuales
├── docker-compose.yml            # Servicios: postgres (pgvector) + ai_service
├── Dockerfile                    # Imagen del servicio IA (uv + uvicorn)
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
| `DATABASE_URL` | Cadena de conexión async a Postgres (SQLAlchemy + asyncpg) | `postgresql+asyncpg://estimator:estimator@localhost:5432/estimator` |

## Cómo levantar el servicio

### Con Docker Compose (recomendado — incluye Postgres + pgvector)

```bash
docker compose up -d postgres        # 1. Levanta la base de datos
docker compose run --rm ai_service alembic upgrade head   # 2. Aplica migraciones
docker compose up -d ai_service      # 3. Levanta la API
```

La API queda disponible en `http://localhost:8000` y Postgres en `localhost:5432`
(usuario/clave/BD: `estimator` / `estimator` / `estimator`).

### API (FastAPI + uvicorn, fuera de Docker)

```bash
uv run uvicorn app.main:app --reload
```

La API queda disponible en `http://localhost:8000`.  
Documentación interactiva: `http://localhost:8000/docs`

> Requiere un Postgres con pgvector accesible en `DATABASE_URL` (puedes usar
> `docker compose up -d postgres` y dejar el resto del stack corriendo localmente).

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

La sesión 07 introdujo el chunker estructural (`JSONStructuralChunker`, un `BudgetComponent` → un `Chunk`) y el embedder `OpenAIEmbedder` (`text-embedding-3-small`, 1536 dimensiones, batch de hasta 100 textos por llamada). Ambos siguen siendo el corazón del pipeline; la sesión 08 (más abajo) los conecta a una base de datos persistente en lugar de devolver los vectores en la respuesta HTTP.

Los resultados del sanity check inicial de similitud coseno (tres parejas de textos) están en [`app/embedding_pipeline/SANITY_CHECK.md`](app/embedding_pipeline/SANITY_CHECK.md).

## Sesión 08 — Persistencia con pgvector y búsqueda semántica

### Stack

- **PostgreSQL 16 + pgvector** (`pgvector/pgvector:pg16`) como servicio `postgres` en `docker-compose.yml`.
- **SQLAlchemy 2.0 (async) + asyncpg** como capa de acceso a datos (`app/db/session.py`, `app/db/models.py`).
- **Alembic** (plantilla async) para migraciones versionadas (`alembic/`).
- **pgvector** (paquete Python) registra el tipo `Vector` en SQLAlchemy y expone `cosine_distance`, `l2_distance`, `max_inner_product` como métodos del ORM.

### Levantar la base de datos

```bash
docker compose up -d postgres
docker compose exec postgres psql -U estimator -d estimator -c "SELECT version();"
```

### Migraciones

```bash
docker compose run --rm ai_service alembic upgrade head
```

La migración `0001_initial_schema` crea la extensión `vector` y las tablas `documents` y `chunks` (ver justificación de diseño más abajo).

### Endpoint `POST /embeddings/ingest` (refactorizado)

Recibe **un** presupuesto histórico, verifica que `source_path` no esté ya ingestado, lo trocea con el chunker estructural, embeda todos los chunks en una sola llamada batch a OpenAI y persiste `document` + `chunks` en una única transacción async.

```bash
curl -X POST http://localhost:8000/embeddings/ingest \
  -H "Content-Type: application/json" \
  -d '{
        "source_path": "data/budgets/budget_2024_q1_fintech.json",
        "document_type": "historical_budget",
        "content": { "budget_id": "BUD-2024-001", "...": "..." }
      }'
```

**Response (200 OK):**
```json
{
  "document_id": 42,
  "chunks_created": 17,
  "embedding_dimension": 1536,
  "ingestion_time_ms": 1240
}
```

**Response (409 Conflict)** si `source_path` ya existe:
```json
{ "detail": "Document already ingested", "document_id": 42 }
```

### Endpoint `POST /search` (nuevo)

Embeda la query con el mismo modelo usado en la ingesta (`text-embedding-3-small`) y devuelve los `k` chunks más cercanos por **distancia coseno**, vía `Chunk.embedding.cosine_distance(query_vector)` ordenado ascendentemente (sequential scan — sin índice vectorial, ver justificación abajo).

```bash
curl -X POST http://localhost:8000/embeddings/search \
  -H "Content-Type: application/json" \
  -d '{"query": "REST API with OAuth authentication for fintech sector", "k": 5}'
```

```json
{
  "query": "REST API with OAuth authentication for fintech sector",
  "k": 5,
  "search_time_ms": 87,
  "results": [
    {
      "chunk_id": 156,
      "document_id": 12,
      "chunk_type": "budget_component",
      "content": "Backend service implementation with JWT-based authentication...",
      "distance": 0.231,
      "metadata": { "budget_id": "...", "client_sector": "fintech", "...": "..." }
    }
  ]
}
```

### Script `query_examples.py`

Reemplaza `scripts/compare.py` (que medía similitud entre pares de textos sueltos): invoca `/embeddings/search` directamente sobre la app FastAPI (vía `httpx.ASGITransport`, sin necesitar el servidor levantado por separado) con cinco queries que ejercitan el corpus desde ángulos distintos — componente directo conocido, reformulación semántica, dominio distinto, consulta ambigua y consulta técnica muy específica — e imprime el top-5 de cada una con `chunk_id`, `distance`, `chunk_type` y un preview del contenido.

```bash
docker compose run --rm ai_service python query_examples.py
```

La salida de una ejecución contra el corpus de ejemplo está en [`output_examples.txt`](output_examples.txt).

### Decisiones de schema

**(a) Dos tablas (`documents` y `chunks`) en vez de una.** Un presupuesto produce N chunks; una sola tabla obligaría a duplicar la metadata del documento (sector, tecnología, fecha de ingesta...) en cada fila, lo que rompe la integridad referencial y desperdicia espacio. Con dos tablas y `ON DELETE CASCADE`, borrar un `document` elimina automáticamente todos sus `chunks` sin lógica adicional, y un mismo documento puede crecer o encogerse en número de chunks sin tocar su fila padre.

**(b) `metadata` como JSONB en ambas tablas, no columnas tipadas.** Los campos estables y consultados con frecuencia (`document_type`, `chunk_type`, fechas) viven en columnas tipadas, indexables y validables por el esquema. Pero la metadata que el chunker puede enriquecer con el tiempo —tags, scope, tecnologías mencionadas, sector del cliente— es variable y no queremos migrar el esquema cada vez que aparece una clave nueva. JSONB permite esa flexibilidad y el índice GIN (`ix_chunks_metadata_gin`) habilita consultas eficientes por claves arbitrarias (`metadata->>'sector' = 'fintech'`) sin pagar el coste de un sequential scan sobre texto.

**(c) `cosine_distance` (operador `<=>`) y no `l2_distance` ni `max_inner_product`.** Los embeddings de `text-embedding-3-small` vienen normalizados por OpenAI, así que distancia coseno y producto interno son matemáticamente equivalentes para rankear resultados — la elección no cambia el orden. Se eligió coseno por ser la convención más extendida en literatura y tooling RAG (más legible para quien lea el código o el plan de ejecución), y, sobre todo, porque cuando en directo se añada un índice HNSW con `vector_cosine_ops`, el operador de la query y la *operator class* del índice deben coincidir: si no coinciden, Postgres ignora el índice silenciosamente y cae a sequential scan sin avisar. Usar `cosine_distance` desde ya deja la query alineada con el índice que se construirá después.

**(d) Deliberadamente no hay índice vectorial todavía.** Sin índice, Postgres resuelve la query con un sequential scan completo sobre `chunks.embedding`. Para el volumen de este ejercicio (decenas de documentos, cientos de chunks) eso es perfectamente aceptable — el endpoint responde en cientos de ms — y es precisamente el baseline que se necesita para medir, en directo, el impacto real de añadir un índice HNSW o IVFFlat (en latencia, en el plan de ejecución `EXPLAIN ANALYZE`, y en el riesgo de que la query "pierda" el índice por una *operator class* incompatible). Construir el índice ahora habría anticipado la mitad del valor de esa sesión.
