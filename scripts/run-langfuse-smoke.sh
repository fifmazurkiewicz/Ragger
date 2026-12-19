#!/usr/bin/env bash
# RG-qa10-langfuse-live: 1 case -> named Langfuse experiment -> QA-08 baseline.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND="${LANGFUSE_SMOKE_BACKEND_URL:-http://127.0.0.1:8010}"
API_KEY_ENV="${RAGGER_BENCH_API_KEY_ENV:-RAGGER_API_KEY}"
BASELINE="${LANGFUSE_SMOKE_BASELINE:-reports/qa08-baseline-smoke-1pct.json}"

cd "$ROOT/bench"

echo "Langfuse sync: golden-v1 (stabilne identyfikatory case'ów)"
uv run --env-file ../.env ragger-bench sync

echo "Smoke: 1 case, backend ${BACKEND}, klucz ze zmiennej ${API_KEY_ENV}"
set +e
output="$(uv run --env-file ../.env ragger-bench run \
  --golden golden/golden-smoke-1pct.yaml \
  --backend "$BACKEND" \
  --api-key-env "$API_KEY_ENV" 2>&1)"
status=$?
set -e
printf '%s\n' "$output"
if [[ "$status" -ne 0 ]]; then
  exit "$status"
fi

report="$(printf '%s\n' "$output" | sed -n 's/^[[:space:]]*\(reports\/[^[:space:]]*\.json\)$/\1/p' | tail -1)"
if [[ -z "$report" || ! -f "$report" ]]; then
  echo "Nie znaleziono raportu JSON smoke; porównanie nie zostało wykonane." >&2
  exit 2
fi

echo "Porównanie QA-08: ${BASELINE} -> ${report}"
uv run ragger-bench compare "$BASELINE" "$report"
echo "PASS: eksperyment opublikowany, a smoke porównany z baseline."
