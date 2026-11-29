#!/usr/bin/env bash
# Faza A: smoke POST /v1/search (JSON + SSE). Wymaga healthy backend na BASE (domyślnie 127.0.0.1:8000).
set -euo pipefail
BASE="${SMOKE_BACKEND_URL:-http://127.0.0.1:8000}"
BODY='{"query":"rachunek oszczędnościowy warunki","top_k":5}'

curl -sf "${BASE}/health" | grep -q '"status":"ok"'

JSON=$(curl -sf -X POST "${BASE}/v1/search" -H 'Content-Type: application/json' -d "$BODY")
echo "$JSON" | grep -q '"results"'
echo "$JSON" | grep -q '"stages"'
echo "$JSON" | grep -q '"bm25"'
echo "$JSON" | grep -q '"knn"'
echo "$JSON" | grep -q '"rrf"'
echo "JSON smoke OK"

SSE=$(curl -sf -X POST "${BASE}/v1/search" \
  -H 'Content-Type: application/json' \
  -H 'Accept: text/event-stream' \
  -d "$BODY")
echo "$SSE" | grep -q 'event: stage'
echo "$SSE" | grep -q 'bm25_knn'
echo "$SSE" | grep -q 'event: stage'
echo "$SSE" | grep -q 'event: result'
echo "$SSE" | grep -q '"stages"'
echo "SSE smoke OK"