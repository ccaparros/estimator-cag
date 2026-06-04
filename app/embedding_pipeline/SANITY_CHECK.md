# Embedding Pipeline — Sanity Check

Results obtained by running `scripts/compare.py` against the three required text pairs
using `text-embedding-3-small` (1536-dimensional vectors).

---

## Pair A — Semantically close texts (expected similarity > 0.6)

| | Text |
|---|---|
| Text 1 | `OAuth 2.0 authentication backend with JWT tokens for fintech mobile app` |
| Text 2 | `Authorization service using JSON Web Tokens for a banking application` |

**Cosine similarity: _TO BE FILLED AFTER RUNNING compare.py_**

---

## Pair B — Unrelated texts (expected similarity < 0.4)

| | Text |
|---|---|
| Text 1 | `OAuth 2.0 authentication backend with JWT tokens for fintech mobile app` |
| Text 2 | `Database migration from MySQL to PostgreSQL with zero downtime` |

**Cosine similarity: _TO BE FILLED AFTER RUNNING compare.py_**

---

## Pair C — Generic and ambiguous texts (no fixed expectation)

| | Text |
|---|---|
| Text 1 | `Backend services` |
| Text 2 | `API development` |

**Cosine similarity: _TO BE FILLED AFTER RUNNING compare.py_**

---

## Commentary

_To be written after collecting the numerical results._

Run the three pairs with:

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
