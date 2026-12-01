#!/usr/bin/env bash
# Smoke golden-smoke-1pct: backend na :8000, klucz z .env (RAGGER_API_KEY → X-API-Key).
# Po runie: zakładka Jakość → Odśwież (API czyta bench/reports bez rebuildu frontendu).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

BACKEND="${SMOKE_BACKEND_URL:-http://127.0.0.1:8000}"
API_KEY_ENV="${RAGGER_BENCH_API_KEY_ENV:-RAGGER_API_KEY}"
ARGS=(run --golden golden/golden-smoke-1pct.yaml --backend "$BACKEND")
if [[ -n "${!API_KEY_ENV:-}" ]]; then
  ARGS+=(--api-key-env "$API_KEY_ENV")
fi

echo "Backend: ${BACKEND} (klucz: zmienna ${API_KEY_ENV})"
set +e
output="$(cd bench && uv run ragger-bench "${ARGS[@]}" 2>&1)"
status=$?
set -e
printf '%s\n' "$output"
if [[ "$status" -ne 0 ]]; then
  exit "$status"
fi

json_path="$(printf '%s\n' "$output" | grep -Eo "${ROOT}/bench/reports/[^[:space:]]+\.json|reports/[^[:space:]]+\.json" | tail -1 || true)"
if [[ -z "$json_path" ]]; then
  json_path="$(ls -t bench/reports/*.json 2>/dev/null | head -1 || true)"
fi
if [[ -n "$json_path" ]]; then
  echo "Raport JSON: ${json_path}"
fi
echo "UI: http://127.0.0.1:5173/quality — kliknij Odśwież po zakończeniu runu."
