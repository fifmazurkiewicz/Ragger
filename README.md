# Ragger

Samodzielny serwis RAG z wyszukiwaniem hybrydowym (dense + sparse na Qdrant),
rerankingiem i warstwą agentową. Zwraca właściwe fragmenty dokumentów z
cytatami albo jawne „nie wiem”. Jakość mierzymy benchmarkiem.

Status: planowanie. Zakres i kolejność prac: [`docs/roadmap.md`](docs/roadmap.md),
tablica: [`docs/roadmap-kanban.html`](docs/roadmap-kanban.html).

Wizja i kluczowe decyzje: [`docs/vision.md`](docs/vision.md).

Pierwszy klient: [SimplyBot](https://github.com/fifmazurkiewicz/SimplyBot),
bankowy bot telefoniczny. Benchmark: Rag_benchmark.

Standard pracy: agent-toolkit (`AGENTS.md`). Po `git pull` uruchom
`agent-toolkit check`.
