"""Explicit paid smoke, outside pytest. Run with uv --env-file ../.env.

Uses three corpus excerpts recorded in golden-v1 (raw PDFs are not in this
worktree). Never prints source text, headers, keys or provider error bodies.
One batch of excerpts, three queries, then a repeated query served from cache.
"""

import asyncio
import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import yaml

from ragger.bm25 import PolishBM25
from ragger.config import Settings
from ragger.embeddings import MODEL, OpenRouterEmbeddings

LIMIT = Decimal("0.19")  # strictly below the owner's 0.20 USD budget
MAX_PRICE = Decimal("0.02") / 1_000_000  # USD/token, enforced at routing


class BudgetTransport(httpx.AsyncBaseTransport):
    def __init__(self):
        self.inner = httpx.AsyncHTTPTransport(retries=0)
        self.cost = Decimal(0)
        self.tokens = 0
        self.calls = 0
        self.usage = []

    async def handle_async_request(self, request):
        if request.method != "POST" or request.url.path != "/api/v1/embeddings":
            raise RuntimeError("unexpected smoke request")
        body = json.loads(request.content)
        # Byte upper bound plus ample protocol allowance; routing caps token price.
        upper_tokens = sum(len(t.encode("utf-8")) for t in body["input"]) + 4096
        if self.calls >= 4 or self.cost + upper_tokens * MAX_PRICE >= LIMIT:
            raise RuntimeError("smoke_budget_exceeded")
        body["provider"] = {"max_price": {"prompt": 0.02}, "allow_fallbacks": False}
        headers = {k: v for k, v in request.headers.items() if k != "content-length"}
        guarded = httpx.Request(
            "POST",
            request.url,
            headers=headers,
            json=body,
            extensions=request.extensions,
        )
        self.calls += 1
        response = await self.inner.handle_async_request(guarded)
        await response.aread()
        if response.status_code != 200:
            raise RuntimeError("smoke_provider_unavailable")
        usage = response.json()["usage"]
        tokens = usage["total_tokens"]
        if type(tokens) is not int or tokens < 0:
            raise RuntimeError("smoke_usage_missing")
        # usage.cost when supplied; otherwise conservative cost at enforced ceiling.
        cost = Decimal(str(usage.get("cost", tokens * MAX_PRICE)))
        if not cost.is_finite() or cost < 0:
            raise RuntimeError("smoke_usage_invalid")
        self.cost += cost
        self.tokens += tokens
        self.usage.append(
            {
                "tokens": tokens,
                "cost_usd": str(cost),
                "basis": "usage.cost"
                if "cost" in usage
                else "usage.tokens * price ceiling",
            }
        )
        if self.cost >= LIMIT:
            raise RuntimeError("smoke_budget_exceeded")
        return response

    async def aclose(self):
        await self.inner.aclose()


async def main():
    root = Path(__file__).resolve().parents[2]
    cases = yaml.safe_load((root / "bench/golden/golden-v1.yaml").read_text())["cases"][
        :3
    ]
    texts = [case["expected_evidence"][0]["quote"] for case in cases]
    queries = [case["query"] for case in cases]
    if any(len(t.encode("utf-8")) > 6000 for t in texts + queries):
        raise RuntimeError("smoke_input_too_large")
    transport = BudgetTransport()
    with TemporaryDirectory() as directory:
        bm = PolishBM25(Path(directory) / "bm25.sqlite")
        sparse = [bm.document(text) for text in texts]
        assert all(v.indices for v in sparse)
        assert all(bm.query(q).indices for q in queries)
        async with httpx.AsyncClient(transport=transport) as client:
            embed = OpenRouterEmbeddings(
                client, Settings().openrouter_api_key.get_secret_value()
            )
            documents = await embed.embed_documents(texts)
            questions = [await embed.embed_query(q) for q in queries]
            assert await embed.embed_query(queries[0]) == questions[0]
        assert len(documents) == 3 and len(questions) == 3
        assert all(len(v) == 1024 for v in documents + questions)
    print(
        json.dumps(
            {
                "model": MODEL,
                "chunks": 3,
                "queries": 3,
                "paid_requests": transport.calls,
                "tokens": transport.tokens,
                "cost_usd": str(transport.cost),
                "usage": transport.usage,
                "source": "PKO corpus excerpts in golden-v1",
                "cache_repeat": "hit",
                "bm25": "PL model + shared dictionary PASS",
            }
        )
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception:
        raise SystemExit(
            "smoke_failed (details suppressed to protect credentials/content)"
        ) from None
