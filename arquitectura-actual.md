# Diagnóstico arquitectónico del servicio IA — Pre-work Sesión 09

> Estado del repositorio: cierre de **Sesión 08** (rama base `pre-session-08`).
> Objetivo: mapear lo que el servicio IA puede hacer hoy, observar su comportamiento
> real frente a una transcripción cruda, diagnosticar por qué todavía no produce una
> estimación, y proponer cómo debe evolucionar la arquitectura para cerrar el bucle.

---

## Sección 1 — Diagrama de la arquitectura actual (cierre S08)

Tres capas (frontend, backend de negocio, servicio IA). El servicio IA está
desglosado a nivel de módulos (`ingest`/`embedding_pipeline`, `storage`/`db`) y de los
endpoints HTTP expuestos hoy. En **verde** lo implementado y operativo; en **rojo
discontinuo** el punto donde el flujo se queda corto si llegara una transcripción.

```mermaid
flowchart TB
  subgraph FE["CAPA FRONTEND"]
    ST["streamlit_app.py<br/>formulario tipado + adjuntos"]
  end

  subgraph BE["BACKEND DE NEGOCIO — FastAPI /api/v1 (flujo CAG, S05-S06)"]
    EST["routers/estimations.py<br/>POST /estimate<br/>POST /sessions/{id}/estimate"]
    SESS["sessions.py<br/>memoria conversacional en proceso"]
    ATT["services/attachment_service.py<br/>extrae texto PDF/DOCX"]
    PROM["prompts/loader.py<br/>templates Jinja2 v1"]
    CTX["context/examples.py<br/>ejemplos ESTÁTICOS (CAG)"]
    LLMW["services/llm_wrapper.py<br/>structured outputs"]
  end

  subgraph IA["SERVICIO IA — pipeline de embeddings (S07-S08)"]
    ING["embedding_pipeline/router.py<br/>POST /embeddings/ingest"]
    SEA["embedding_pipeline/router.py<br/>POST /embeddings/search"]
    CHU["chunker.py<br/>JSONStructuralChunker<br/>1 BudgetComponent → 1 Chunk"]
    EMB["embedder.py<br/>OpenAIEmbedder<br/>text-embedding-3-small (1536d)"]
    DB[("storage = db/ + Postgres+pgvector<br/>documents, chunks (Vector 1536)")]
  end

  subgraph EXT["PROVEEDORES EXTERNOS"]
    OAI["OpenAI<br/>embeddings + chat"]
    ANT["Anthropic<br/>chat"]
  end

  SEED[("data/budgets_sample.json<br/>presupuestos históricos")]

  %% --- Flujo CAG de estimación (existe, pero NO usa retrieval) ---
  ST -->|"transcript + params (multipart)"| EST
  EST --> SESS
  EST --> ATT
  EST --> PROM
  PROM --> CTX
  EST --> LLMW
  LLMW -->|"prompt + ejemplos estáticos"| OAI
  LLMW -.-> ANT
  OAI -->|"EstimationOutput (JSON)"| EST

  %% --- Flujo de ingesta (existe) ---
  SEED -->|"1 Budget JSON"| ING
  ING --> CHU
  CHU --> EMB
  EMB -->|"vectores 1536d"| OAI
  ING -->|"document + chunks"| DB

  %% --- Flujo de búsqueda (existe, pero termina en el aire) ---
  SEA -->|"embebe la query"| EMB
  SEA -->|"cosine_distance, ORDER BY, LIMIT k"| DB
  DB -->|"k chunks + distancias"| SEA
  SEA -.->|"chunks crudos: NADIE los consume"| GAP{{"HUECO:<br/>no hay etapa que convierta<br/>chunks → estimación"}}

  classDef impl fill:#d4edda,stroke:#28a745,color:#155724;
  classDef ext fill:#e2e3e5,stroke:#6c757d,color:#383d41;
  classDef gap fill:#f8d7da,stroke:#dc3545,stroke-dasharray:6 4,color:#721c24;
  class ST,EST,SESS,ATT,PROM,CTX,LLMW,ING,SEA,CHU,EMB,DB,SEED impl;
  class OAI,ANT ext;
  class GAP gap;
```

**Lectura del diagrama.** Hay **dos flujos que no se hablan entre sí**:

1. **Flujo CAG de estimación** (`/api/v1/estimate`): sí produce un `EstimationOutput`
   estructurado, pero se alimenta de **ejemplos estáticos** escritos a mano en
   `context/examples.py`. No consulta la base de datos vectorial.
2. **Flujo de embeddings** (`/embeddings/ingest` + `/embeddings/search`): ingesta y
   recupera chunks reales por distancia coseno, pero la respuesta de `/search` es el
   **final de la línea**: devuelve chunks crudos y nadie los inyecta en una generación.

El punto rojo marca exactamente dónde acaba lo implementado: **no existe ninguna pieza
que tome la transcripción, recupere presupuestos relevantes y genere una estimación
fundamentada en ellos.** Eso es lo que la Sesión 09 tiene que construir.

---

## Sección 2 — Trace anotado de `02_ambiguous.txt`

Transcripción usada: `examples/transcripts/02_ambiguous.txt` (2.252 caracteres). Es una
reunión exploratoria con una **cooperativa agrícola** que divaga (trazabilidad, relevo
generacional, "una app", la nube) y solo da dos pistas concretas: un **portal de socios
para ver liquidaciones**, **pagos online** de cuotas y **notificaciones**.

Entorno del trace (reproducible):

```bash
# 1. Postgres + pgvector con el corpus ya ingestado (9 chunks / 3 documentos)
docker compose up -d postgres
docker compose exec postgres psql -U estimator -d estimator -c "SELECT count(*) FROM chunks;"
#  count
# -------
#      9

# 2. Cliente de trace (embedding + búsqueda) — ver examples/trace_ambiguous.py
$env:PYTHONPATH="."; uv run python examples/trace_ambiguous.py
```

> **Nota de entorno.** La red corporativa hace inspección TLS con una CA autofirmada;
> sin confiar en el almacén de certificados de Windows, las llamadas a `api.openai.com`
> fallan con `CERTIFICATE_VERIFY_FAILED`. El script usa `truststore.inject_into_ssl()`
> para resolverlo (es configuración de TLS, no lógica de aplicación).

### Paso 1 — Embedding de la transcripción completa

Comando ejecutado (módulo de embeddings del servicio IA, `OpenAIEmbedder.embed_one`):

```python
vector = await OpenAIEmbedder().embed_one(transcript)   # transcript = 02_ambiguous.txt completo
```

**Respuesta cruda observada hoy:**

```text
2026-06-17 [warning] openai_rate_limit attempt=1 retry_in_seconds=1
2026-06-17 [warning] openai_rate_limit attempt=2 retry_in_seconds=2
2026-06-17 [warning] openai_rate_limit attempt=3 retry_in_seconds=4
openai.RateLimitError: Error code: 429 - {'error': {'message': 'You exceeded your
current quota, please check your plan and billing details.', 'type':
'insufficient_quota', 'code': 'insufficient_quota'}}
```

**Observación.** El sistema **hoy no puede ni siquiera vectorizar la transcripción**: la
clave de OpenAI está sin cuota (`insufficient_quota`) y el `embedder` agota sus 3
reintentos y propaga el 429. Es el primer hallazgo del trace: el pipeline tiene una
**dependencia dura y sin fallback** de un único proveedor de embeddings.

Como referencia de **qué forma tiene un embedding real de este sistema** cuando hay
cuota, consulto un vector ya persistido en pgvector (chunk `id=1`, presupuesto fintech):

```sql
SELECT vector_dims(embedding), left(embedding::text, 45) FROM chunks WHERE id=1;
-- 1536 | [-0.025741577,0.015312195,0.052001953,-0.0273...
```

**Comentario.** El espacio es de **1536 dimensiones** (`text-embedding-3-small`) y los
vectores vienen normalizados por OpenAI (norma ≈ 1, por eso coseno ≡ producto interno).
Lo relevante para el diagnóstico: cuando se pueda embeber la transcripción, **2.252
caracteres de charla mezclada se comprimirán en un único punto de 1536 dimensiones** —
un "promedio" de trazabilidad + facturación + pagos + nube + aceituna. Ese promedio
diluye las dos pistas útiles (portal de socios, pagos) entre mucho ruido.

### Paso 2 — Búsqueda semántica (k=5)

Comando ejecutado (la query es la transcripción cruda; `/search` la embebe internamente):

```python
POST /embeddings/search  { "query": "<02_ambiguous.txt completo>", "k": 5 }
```

**Respuesta cruda observada hoy:** el endpoint embebe la query con el mismo
`text-embedding-3-small`, por lo que falla con el **mismo `429 insufficient_quota`**
antes de poder rankear. No hay resultados en vivo para esta transcripción.

**Evidencia real de recuperación disponible** (capturada en S08 con cuota activa,
`output_examples.txt`, contra **este mismo corpus de 9 chunks**). La query "ambiguous"
es el proxy más fiel al comportamiento esperado con una transcripción divagante:

```text
=== Ambiguous query ===
Query: 'integration with external system'
 chunk_id  distance  chunk_type        content
        8    0.6585  budget_component  [Multi-tenant e-commerce ... Stripe payment integration] [e-commerce]
        4    0.6591  budget_component  [Patient management portal ... FHIR/telemedicine]        [healthcare]
        5    0.6764  budget_component  [Patient management portal ... FHIR/telemedicine]        [healthcare]
        3    0.6930  budget_component  [Mobile banking API ... OAuth 2.0 / PSD2]                [finance]
        2    0.6948  budget_component  [Mobile banking API ... OAuth 2.0 / PSD2]                [finance]
```

Y, como contraste, una query *fuera de dominio* (restaurante) devuelve casi las mismas
distancias que una buena (`Different domain`: 0.6488–0.6761), señal de que el sistema
**no distingue bien lo relevante de lo irrelevante**.

### Comentario por chunk (qué se recuperaría y si es relevante)

| chunk | presupuesto | sector | ¿relevante para una cooperativa agrícola que pide portal de socios + pagos + avisos? |
|---|---|---|---|
| 8 | BUD-2023-003 | e-commerce | **Parcialmente.** Es lo más cercano: "Stripe payment integration" conecta con los pagos online de cuotas. Útil como referencia de la pieza de pagos, nada más. |
| 4 | BUD-2024-002 | healthcare | **No.** Portal de pacientes FHIR/telemedicina; comparte la palabra "portal" pero el dominio (sanidad, datos clínicos) no tiene nada que ver. |
| 5 | BUD-2024-002 | healthcare | **No.** Mismo presupuesto sanitario; ruido. |
| 3 | BUD-2024-001 | finance | **Marginal.** Banca/PSD2; solo conecta de forma muy indirecta vía "pagos". El alcance regulatorio es ajeno a la cooperativa. |
| 2 | BUD-2024-001 | finance | **No.** Componente de pagos PSD2 de banca; sobredimensionado e irrelevante. |

**Honestidad del resultado.** El top-5 es **mediocre tirando a malo**: de 5 chunks, solo
1 (el de pagos Stripe) tiene valor parcial, y aun así viene a distancia 0.66, casi
indistinguible del ruido sanitario y bancario. El corpus **no contiene ningún
presupuesto del sector agroalimentario ni nada parecido a un portal de socios con
liquidaciones**, así que el retriever devuelve "lo menos lejano", no "lo relevante".

---

## Sección 3 — Diagnóstico: cinco fallos identificados

**Fallo 1 — La transcripción entera se embebe como un único vector y se diluye.**
- *Problema observado.* En el Paso 1, 2.252 caracteres de conversación divagante (6+
  temas distintos) se colapsan en un solo vector de 1536d.
- *Causa probable.* No existe ninguna etapa de **extracción/estructuración previa**: la
  query de retrieval es el texto bruto, así que las dos pistas útiles (portal de socios,
  pagos) quedan promediadas con trazabilidad, relevo generacional, ContaPlus y "la nube".
- *Propuesta de solución.* Una etapa de **construcción de query** que destile la
  transcripción en intención + features concretas antes de embeber (una o varias queries
  focalizadas en lugar de un único bloque ruidoso).

**Fallo 2 — Las distancias coseno no separan lo relevante de lo irrelevante.**
- *Problema observado.* En el Paso 2 (evidencia real), el top-5 cae en 0.6585–0.6948, y
  una query fuera de dominio (restaurante) puntúa 0.6488–0.6761: prácticamente el mismo
  rango. No hay frontera entre "buen match" y "ruido".
- *Causa probable.* `cosine_distance` rankea por cercanía geométrica, pero sin **umbral
  ni reranking** cualquier consulta devuelve siempre `k` resultados con scores
  comprimidos; el endpoint no tiene noción de "esto no es relevante".
- *Propuesta de solución.* Un **gate de relevancia** (umbral de distancia + fallback
  "sin match suficiente") y/o un **reranker** que reordene el top-k por relevancia real.

**Fallo 3 — El corpus no cubre el dominio del cliente y aun así devuelve resultados.**
- *Problema observado.* Para una cooperativa agrícola, el retriever devuelve chunks de
  banca, sanidad y e-commerce (tabla del Paso 2); ninguno es del sector ni del tipo de
  proyecto solicitado.
- *Causa probable.* Solo hay 3 presupuestos (finance, healthcare, e-commerce = 9 chunks)
  y **ninguna señal de cobertura**: el sistema no avisa de que está fuera de su
  competencia, simplemente entrega "lo menos lejano".
- *Propuesta de solución.* **Filtrado/etiquetado por metadata** (sector, tipo) antes o
  después del ANN, y una política explícita cuando no hay cobertura (ampliar corpus o
  degradar a estimación genérica avisada).

**Fallo 4 — No existe etapa de generación: el sistema devuelve chunks, no una estimación.**
- *Problema observado.* `/embeddings/search` termina devolviendo chunks crudos + 
  distancias (Sección 1, punto rojo). En ningún momento del trace aparece un
  `EstimationOutput`.
- *Causa probable.* El flujo de retrieval y el flujo CAG de estimación están
  **desconectados**: la estimación (`/api/v1/estimate`) usa ejemplos estáticos de
  `context/examples.py`, no los chunks recuperados.
- *Propuesta de solución.* Una etapa de **Augmentation + Generation** que monte el prompt
  con los chunks recuperados y llame al LLM para producir el `EstimationOutput`
  estructurado, sustituyendo los ejemplos estáticos por contexto recuperado.

**Fallo 5 — Desajuste idioma query/corpus (cross-lingual) que degrada el match.**
- *Problema observado.* La transcripción está en **español** ("portal de socios",
  "liquidaciones", "cuotas") y los chunks están construidos en **inglés** (`chunker.py`:
  `[Project: ...] Component: ... Tech stack: ...`). El único match parcial fue por la
  palabra técnica compartida "payment/Stripe".
- *Causa probable.* El chunker normaliza el contenido a inglés y la query entra en
  español sin traducción; aunque el modelo es multilingüe, el retrieval cross-lingual es
  más débil y penaliza términos de negocio en español.
- *Propuesta de solución.* Normalizar idioma en la etapa de construcción de query
  (traducir/normalizar la intención al idioma del corpus) o unificar el idioma de
  indexación, para que la comparación sea intra-idioma.

**Otros (no entran en el top-5):** (a) dependencia de un único proveedor de embeddings
sin fallback ni caché — el `429` tumba todo el flujo; (b) sin índice vectorial (sequential
scan), aceptable hoy pero no a escala; (c) `embed_one` reembebe la misma query cada vez,
sin caché de embeddings de consulta.

---

## Sección 4 — Propuesta de evolución arquitectónica

Misma arquitectura de tres capas; en **azul (NUEVO)** las piezas que añadiría al servicio
IA para cerrar el bucle transcripción → estimación. Las piezas verdes ya existen.

```mermaid
flowchart TB
  subgraph FE["CAPA FRONTEND"]
    ST["streamlit_app.py"]
  end

  subgraph BE["BACKEND DE NEGOCIO — FastAPI /api/v1"]
    EST["routers/estimations.py"]
    LLMW["services/llm_wrapper.py"]
  end

  subgraph IA["SERVICIO IA — flujo RAG end-to-end"]
    QB["QueryBuilder / Intent Extractor<br/>transcripción ruidosa → intención + features<br/>+ normalización de idioma"]
    SEA["POST /embeddings/search<br/>(ya existe)"]
    EMB["embedder.py (ya existe)"]
    DB[("Postgres + pgvector (ya existe)")]
    FILT["Relevance Gate + Metadata Filter<br/>umbral de distancia, filtro por sector,<br/>fallback si no hay cobertura"]
    RER["Reranker<br/>reordena top-k por relevancia real"]
    AUG["Context Assembler (Augmentation)<br/>monta prompt con chunks recuperados<br/>(sustituye context/examples.py estático)"]
    GEN["Generation<br/>LLM → EstimationOutput fundamentado<br/>con citación de presupuestos fuente"]
  end

  subgraph EXT["PROVEEDORES EXTERNOS"]
    OAI["OpenAI / Anthropic"]
  end

  ST -->|"transcript"| EST
  EST --> QB
  QB -->|"query(s) focalizada(s)"| SEA
  SEA --> EMB --> OAI
  SEA --> DB
  DB -->|"k chunks + distancias"| FILT
  FILT -->|"chunks con cobertura"| RER
  RER -->|"top-n reordenado"| AUG
  AUG -->|"prompt + contexto recuperado"| GEN
  GEN --> LLMW --> OAI
  GEN -->|"EstimationOutput + fuentes"| EST
  EST -->|"estimación fundamentada"| ST

  classDef impl fill:#d4edda,stroke:#28a745,color:#155724;
  classDef nuevo fill:#cce5ff,stroke:#004085,color:#004085;
  classDef ext fill:#e2e3e5,stroke:#6c757d,color:#383d41;
  class ST,EST,LLMW,SEA,EMB,DB impl;
  class QB,FILT,RER,AUG,GEN nuevo;
  class OAI ext;
```

**Responsabilidad y datos.** El **QueryBuilder** convierte la transcripción cruda en una
o varias queries focalizadas (intención + features, normalizadas al idioma del corpus) —
ataca los fallos 1 y 5. El **Relevance Gate + Metadata Filter** recibe los `k` chunks con
sus distancias y descarta los que no superan umbral o no encajan por sector, devolviendo
solo contexto con cobertura real (fallos 2 y 3). El **Reranker** reordena ese conjunto
por relevancia fina (fallo 2). El **Context Assembler** toma los chunks supervivientes y
construye el prompt (reemplazando los ejemplos estáticos), y la **Generation** llama al
LLM para emitir un `EstimationOutput` fundamentado y con cita de los presupuestos fuente
(fallo 4). El dato que fluye es: `transcripción → query(s) → chunks+distancias → chunks
filtrados → chunks reordenados → prompt aumentado → estimación estructurada`.

**Pieza más crítica (la que construiría primero).** El bridge **Augmentation +
Generation**. Razón desde el trace: hoy el retrieval ya devuelve *algo* (chunks con
distancias), pero ese resultado **muere en `/search`** y el sistema no entrega lo que el
proyecto persigue desde el día uno: una estimación. Sin la etapa de generación, mejorar
la calidad del retrieval (reranking, filtros) optimiza un resultado que nadie consume.
Construir primero el bridge convierte el sistema de "devuelve chunks" a "devuelve una
estimación fundamentada" end-to-end —aunque sea mediocre—, y solo entonces los fallos de
calidad (1, 2, 3, 5) se vuelven medibles sobre la estimación final y priorizables con
evidencia. Es el dominó que desbloquea la medición de todos los demás.
