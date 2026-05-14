#!/usr/bin/env bash
# validate.sh — Local validation script for estimador-cag
# Usage: bash scripts/validate.sh
# Exits 0 if all checks pass, 1 otherwise.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PASS=0
FAIL=0
SERVER_PID=""

pass() { echo "[PASS] $1"; ((PASS++)); }
fail() { echo "[FAIL] $1"; ((FAIL++)); }

cleanup() {
  if [[ -n "$SERVER_PID" ]]; then
    kill "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

echo "============================================"
echo " Estimador-CAG — Validation Script"
echo "============================================"
echo ""

# ── 1. Folder structure ──────────────────────────────────────────────────────
echo "── 1. Checking folder structure ──"
required_paths=(
  "app/__init__.py"
  "app/main.py"
  "app/config.py"
  "app/routers/__init__.py"
  "app/routers/estimations.py"
  "app/services/__init__.py"
  "app/services/llm_service.py"
  "app/context/__init__.py"
  "app/context/examples.py"
  ".env.example"
  ".gitignore"
  "pyproject.toml"
)
for path in "${required_paths[@]}"; do
  if [[ -f "$path" ]]; then
    pass "$path exists"
  else
    fail "$path MISSING"
  fi
done

# ── 2. .env in .gitignore ────────────────────────────────────────────────────
echo ""
echo "── 2. Checking .env is in .gitignore ──"
if grep -q "^\.env$" .gitignore; then
  pass ".env is listed in .gitignore"
else
  fail ".env is NOT in .gitignore — security risk!"
fi

# ── 3. API keys not hardcoded in source ─────────────────────────────────────
echo ""
echo "── 3. Checking no hardcoded API keys in source ──"
if grep -rn "sk-" app/ 2>/dev/null | grep -qv "__pycache__"; then
  fail "Possible hardcoded OpenAI key found in app/"
else
  pass "No hardcoded OpenAI keys detected in app/"
fi

# ── 4. Start server ──────────────────────────────────────────────────────────
echo ""
echo "── 4. Starting server ──"
uv run uvicorn app.main:app --port 8099 --log-level warning &
SERVER_PID=$!
echo "   Server PID: $SERVER_PID — waiting for startup..."
sleep 4

# ── 5. Health check ──────────────────────────────────────────────────────────
echo ""
echo "── 5. GET /health ──"
HTTP_STATUS=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8099/health)
if [[ "$HTTP_STATUS" == "200" ]]; then
  pass "GET /health returned 200"
else
  fail "GET /health returned $HTTP_STATUS (expected 200)"
fi

# ── 6. Estimate endpoint (structure check only) ──────────────────────────────
echo ""
echo "── 6. POST /api/v1/estimate (structure check) ──"
TRANSCRIPTION="En la reunión con el equipo de marketing, el cliente explicó que necesita \
una landing page con formulario de contacto, integración con su CRM actual (HubSpot), \
y una sección de blog con editor WYSIWYG. El plazo ideal sería tenerlo listo en 4 semanas. \
El diseño ya existe en Figma."

RESPONSE=$(curl -s -X POST http://localhost:8099/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d "{\"transcription\": \"$TRANSCRIPTION\"}" \
  --max-time 60)

HTTP_ESTIMATE=$(curl -s -o /dev/null -w "%{http_code}" -X POST http://localhost:8099/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d "{\"transcription\": \"$TRANSCRIPTION\"}" \
  --max-time 60)

if [[ "$HTTP_ESTIMATE" == "200" ]]; then
  pass "POST /api/v1/estimate returned 200"
else
  fail "POST /api/v1/estimate returned $HTTP_ESTIMATE"
fi

if echo "$RESPONSE" | grep -q '"estimation"'; then
  pass "Response contains 'estimation' key"
else
  fail "Response does NOT contain 'estimation' key"
  echo "   Raw response: $RESPONSE"
fi

if echo "$RESPONSE" | grep -q '"model"'; then
  pass "Response contains 'model' key"
else
  fail "Response does NOT contain 'model' key"
fi

if echo "$RESPONSE" | grep -q '"provider"'; then
  pass "Response contains 'provider' key"
else
  fail "Response does NOT contain 'provider' key"
fi

# ── Summary ──────────────────────────────────────────────────────────────────
echo ""
echo "============================================"
echo " Results: $PASS passed, $FAIL failed"
echo "============================================"

if [[ $FAIL -gt 0 ]]; then
  echo "STATUS: FAIL ❌"
  exit 1
else
  echo "STATUS: PASS ✅"
  exit 0
fi
