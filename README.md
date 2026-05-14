# Estimador CAG

Servicio FastAPI con arquitectura **CAG (Context-Augmented Generation)** que recibe la transcripción de una reunión con un cliente y devuelve una estimación de software detallada generada por un LLM.

## ¿Por qué CAG?

El contexto de referencia (ejemplos de estimaciones previas) cabe en la ventana de contexto del modelo. No necesitamos base de datos ni retrieval — el contexto viaja directamente en cada llamada. Esto nos permite centrarnos en la lógica de negocio y la calidad del prompt.

```
[Transcripción] → [system prompt + ejemplos inyectados] → [LLM] → [Estimación]
```

## Estructura del proyecto

```
estimador-cag/
├── app/
│   ├── main.py              # FastAPI app + /health
│   ├── config.py            # Pydantic Settings (carga .env)
│   ├── routers/
│   │   └── estimations.py  # POST /api/v1/estimate
│   ├── services/
│   │   └── llm_service.py  # Lógica de llamada al LLM
│   └── context/
│       └── examples.py     # Ejemplos estáticos inyectados en el prompt
├── scripts/
│   └── validate.sh         # Script de validación local
├── .github/
│   └── workflows/
│       └── validate.yml    # Pipeline CI (GitHub Actions)
├── transcription_sample.md # Transcripción de muestra para pruebas
├── .env                    # Variables de entorno (NO commitear)
├── .env.example            # Plantilla de variables (sí commitear)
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

## Arrancar el servidor

```bash
uv run uvicorn app.main:app --reload
```

El servidor estará disponible en `http://localhost:8000`.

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

Recibe una transcripción y devuelve una estimación generada por el LLM.

```bash
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "transcription": "En la reunión con el equipo de marketing, el cliente explicó que necesita una landing page con formulario de contacto, integración con su CRM actual (HubSpot), y una sección de blog con editor WYSIWYG. El plazo ideal sería tenerlo listo en 4 semanas. El diseño ya existe en Figma."
  }'
```

**Response:**

```json
{
  "estimation": "## Estimación: Landing Page con Blog...\n\n### Desglose de tareas\n...",
  "model": "gpt-4o-mini",
  "provider": "openai"
}
```

### Swagger UI

Accede a la documentación interactiva en: [http://localhost:8000/docs](http://localhost:8000/docs)

## Validación automática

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
