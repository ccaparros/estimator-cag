# Embedding Pipeline — Sanity Check

Results obtained by running `scripts/compare.py` against the three required text pairs
using `text-embedding-3-small` (1536-dimensional vectors).

---

## Pair A — Semantically close texts (expected similarity > 0.6)

| | Text |
|---|---|
| Text 1 | `OAuth 2.0 authentication backend with JWT tokens for fintech mobile app` |
| Text 2 | `Authorization service using JSON Web Tokens for a banking application` |

**Cosine similarity: 0.5958**

---

## Pair B — Unrelated texts (expected similarity < 0.4)

| | Text |
|---|---|
| Text 1 | `OAuth 2.0 authentication backend with JWT tokens for fintech mobile app` |
| Text 2 | `Database migration from MySQL to PostgreSQL with zero downtime` |

**Cosine similarity: 0.1920**

---

## Pair C — Generic and ambiguous texts (no fixed expectation)

| | Text |
|---|---|
| Text 1 | `Backend services` |
| Text 2 | `API development` |

**Cosine similarity: 0.5408**

---

## Commentary

Los resultados encajan bien con la intuición. La **Pareja B** (textos no relacionados:
autenticación vs. migración de base de datos) da una similitud muy baja de **0.1920**,
claramente por debajo del umbral de 0.4, lo que confirma que los embeddings discriminan
correctamente conceptos lejanos.

La **Pareja A** (auth OAuth/JWT en fintech vs. servicio de autorización con JWT en banca)
obtiene **0.5958**, justo por debajo del umbral orientativo de 0.6. Es un valor alto y
coherente: ambos textos comparten dominio (auth, JWT, banca/fintech), pero el vocabulario es
bastante distinto ("OAuth 2.0 / authentication / mobile app" frente a "authorization / JSON
Web Tokens / banking application"), lo que explica que no supere por poco el 0.6. Buen ejemplo
de que el umbral 0.6 es orientativo, no una frontera dura.

Lo más llamativo es la **Pareja C**: dos textos genéricos ("Backend services" vs. "API
development") alcanzan **0.5408**, casi tan alto como la Pareja A pese a ser frases muy cortas
y abstractas. Esto ilustra un sesgo conocido: los textos genéricos y breves tienden a quedar
agrupados en una región densa del espacio vectorial, generando similitudes moderadas-altas
aunque no aporten información discriminante. Buen material para discutir en directo el efecto
de la longitud y la especificidad del texto sobre la similitud.

---

Comandos ejecutados:

```bash
# Pair A
uv run python scripts/compare.py \
  --text-a "OAuth 2.0 authentication backend with JWT tokens for fintech mobile app" \
  --text-b "Authorization service using JSON Web Tokens for a banking application"

# Pair B
uv run python scripts/compare.py \
  --text-a "OAuth 2.0 authentication backend with JWT tokens for fintech mobile app" \
  --text-b "Database migration from MySQL to PostgreSQL with zero downtime"

# Pair C
uv run python scripts/compare.py \
  --text-a "Backend services" \
  --text-b "API development"
```
