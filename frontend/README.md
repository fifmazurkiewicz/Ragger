# Ragger frontend

Widok R0 (UI-12): upload PDF, status ingestu, lista chunków, wyszukiwanie z
etapami BM25/kNN/RRF.

## Dev

```bash
npm install
npm run dev
```

- Proxy Vite: `/health` i `/v1` → `BACKEND_URL` (domyślnie `http://127.0.0.1:8000`).
- Ingest (`/v1/documents`, joby, chunki) zawsze przez proxy do backendu (ING-01).
- Mock (middleware Vite) obsługuje tylko `POST /v1/search` jako SSE po jawnym
  `VITE_MOCK_API=1` (domyślnie wyłączony). UI pokazuje baner „Dane przykładowe
  (mock)". W `docker-compose` ustawiono `VITE_MOCK_API=0` — search idzie do
  backendu (wymaga API-11).
