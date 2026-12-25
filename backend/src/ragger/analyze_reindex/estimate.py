# ruff: noqa: E501
"""D-148: szacunek kosztu planu. Liczy kod (nie LLM): rozmiar korpusu × cennik modelu."""

from __future__ import annotations

# USD za 1 mln tokenów (wejście, wyjście); źródło: OpenRouter, 2026-12-25 (docs/proposals/analizuj-i-indeksuj.md).
PRICES: dict[str, tuple[float, float]] = {
    "anthropic/claude-haiku-5-5": (0.10, 0.50),
    "anthropic/claude-sonnet-5-6": (2.00, 10.00),
    "google/gemini-3.8-flash": (0.825, 4.125),
    "deepseek/deepseek-v4.1-flash": (0.05, 0.24),
}
UNKNOWN_PRICE = (
    3.0,
    15.0,
)  # nieznany model: zakładamy drogo, żeby nie zaniżyć szacunku
CHARS_PER_TOKEN = 3.0


def price(model: str) -> tuple[float, float]:
    return PRICES.get(model, UNKNOWN_PRICE)


def estimate_cost(
    *, chars: int, items: int, model: str, verifier_model: str, uses_llm: bool
) -> dict[str, float | int]:
    """Zakres kosztu joba: generowanie (czytanie + ~60% wyjścia) i weryfikacja sędzią.

    Górna granica ×2 uwzględnia rozumowanie modelu i powtórki; dolna to 50% środka."""
    if not uses_llm or chars <= 0:
        return {"cost_usd_min": 0.0, "cost_usd_max": 0.0, "duration_s": 5}
    tokens = chars / CHARS_PER_TOKEN
    gen_in, gen_out = price(model)
    ver_in, ver_out = price(verifier_model)
    generation = (tokens * 1.3 * gen_in + tokens * 0.6 * gen_out) / 1e6
    verification = (tokens * 1.5 * ver_in + items * 40 * ver_out) / 1e6
    mid = generation + verification
    return {
        "cost_usd_min": round(mid * 0.5, 4),
        "cost_usd_max": round(mid * 2.0, 4),
        "duration_s": int(10 + tokens / 1500),
    }
