# Ragger frontend

Widok R0 (UI-12): upload PDF, status ingestu, lista chunków, wyszukiwanie z
etapami BM25/kNN/RRF.

## Dev

```bash
npm install
npm run dev
```

- Proxy Vite: `/health` i `/v1` → `BACKEND_URL` (domyślnie `http://127.0.0.1:8000`).
- Mock API w dev (middleware Vite) obsługuje `/v1/*` gdy `VITE_MOCK_API` nie jest
  `0` (domyślnie włączony). Wyłączenie mocka: `VITE_MOCK_API=0 npm run dev` — wtedy
  `/v1` idzie wyłącznie przez proxy do backendu.

Pełne podpięcie wymaga SH-13 (kontrakty ingestu) oraz ING-01 / API-11 po stronie
backendu.
