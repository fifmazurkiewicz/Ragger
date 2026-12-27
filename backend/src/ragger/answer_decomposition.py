"""RT-04: bounded fan-out with section-local evidence and compatible SSE."""

import json
import logging
import re
from collections.abc import AsyncIterator
from time import perf_counter

from fastapi import Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from ragger.answer_api import (
    GATE_MESSAGES,
    AnswerRequest,
    _below_abstain_threshold,
    _classify,
    _with_answer_timings,
    conversation_owner_key,
    enforce_cited_evidence,
)
from ragger.answer_llm import (
    AnswerComplete,
    AnswerPayload,
    AnswerSource,
    neutralize_links,
)
from ragger.contracts.search import Fragment, SearchRequest, SearchResponse
from ragger.langfuse_trace import set_trace_output, traced_stream
from ragger.qdrant import Principal
from ragger.router import QueryClass
from ragger.search_api import search

LOGGER = logging.getLogger(__name__)


class AnswerSection(AnswerPayload):
    query: str
    query_class: QueryClass


class DecomposedAnswer(AnswerPayload):
    sections: list[AnswerSection]


async def decomposed_response(
    body: AnswerRequest,
    search_body: SearchRequest,
    request: Request,
    principal: Principal,
    parts: list[str],
    trace_id: str,
) -> Response:
    started = perf_counter()
    retrievals: list[SearchResponse] = []
    # Complete retrieval before starting SSE: existing HTTP failure semantics survive.
    request.state.query_prerewritten = True  # parts are model-made: no AG-01 call
    for query in parts:
        label = await _classify(request, query, has_history=False)
        if label in GATE_MESSAGES:
            payload = SearchResponse(
                trace_id=trace_id,
                query_class=label,
                message=GATE_MESSAGES[label],
                abstain=True,
                degraded=[],
                results=[],
                timings_ms={},
            )
        else:
            # Decompose on a part is a retrieval class: no recursive fan-out.
            retrieval = await search(
                search_body.model_copy(update={"query": query}),
                request,
                principal,
                accept="application/json",
                debug=False,
            )
            if not isinstance(retrieval, JSONResponse) or retrieval.status_code != 200:
                return retrieval
            payload = SearchResponse.model_validate_json(bytes(retrieval.body))
            payload.query_class = label
        retrievals.append(payload)

    fragments: list[Fragment] = []
    offsets = []
    for payload in retrievals:
        offsets.append(len(fragments))
        fragments.extend(
            f.model_copy(update={"rank": offsets[-1] + i})
            for i, f in enumerate(payload.results, 1)
        )
    combined = SearchResponse(
        trace_id=trace_id,
        query_class="decompose",
        abstain=not fragments,
        degraded=list(dict.fromkeys(d for p in retrievals for d in p.degraded)),
        results=fragments,
        timings_ms={
            "gemini_decisions": sum(
                p.timings_ms.get("gemini_decisions", 0) for p in retrievals
            ),
            "total": (perf_counter() - started) * 1000,
        },
    )

    async def stream() -> AsyncIterator[str]:
        fragment_data = combined.model_dump(mode="json")
        fragment_data["sections"] = [
            {"query": query, **p.model_dump(mode="json")}
            for query, p in zip(parts, retrievals, strict=True)
        ]
        yield _frame("fragments", fragment_data)
        sections = []
        texts = []
        sources: list[AnswerSource] = []
        generator = getattr(request.app.state, "answer_generator", None)
        ttft = None
        for i, (query, payload, offset) in enumerate(
            zip(parts, retrievals, offsets, strict=True), 1
        ):
            result = AnswerPayload(text=payload.message or "Nie wiem.")
            weak = _below_abstain_threshold(
                payload.results,
                request.app.state.ragger.settings.answer_min_rerank_score,
            )
            if payload.results and not weak:
                if generator is None:
                    result = AnswerPayload(degraded=["answer_unavailable"])
                elif body.stream_tokens:
                    # Buffer until validated completion: never publish ungrounded text
                    # or remap a citation split across provider tokens.
                    result = AnswerPayload(degraded=["answer_unavailable"])
                    async for event in generator.generate_stream(
                        query, payload.results
                    ):
                        if isinstance(event, AnswerComplete):
                            result = event.payload
                else:
                    result = await generator.generate(query, payload.results)
            result = enforce_cited_evidence(
                result,
                payload.results,
                request.app.state.ragger.settings.answer_min_rerank_score,
            )
            result = _with_answer_timings(result, payload.timings_ms, started)
            sections.append(
                AnswerSection(
                    **result.model_dump(),
                    query=query,
                    query_class=payload.query_class,
                )
            )
            text = _global_text(result, offset)
            # A generated heading must not introduce clickable fake source numbers.
            heading = neutralize_links(query).replace("[", "［").replace("]", "］")
            section_text = f"{i}. {heading}\n\n{text}"
            texts.append(("\n\n" if i > 1 else "") + section_text)
            sources.extend(
                s.model_copy(update={"citation": s.citation + offset})
                for s in result.sources
            )
            if body.stream_tokens:
                if ttft is None:
                    ttft = (perf_counter() - started) * 1000
                yield _frame("token", {"text": texts[-1]})
        timings = {
            "gemini_decisions": combined.timings_ms["gemini_decisions"],
            "total_ms": (perf_counter() - started) * 1000,
        }
        # D-151: first section that reached the model (sections run in order).
        first = next(
            (s.timings_ms for s in sections if "generation_ttft" in s.timings_ms), {}
        )
        if first:
            timings["generation_ttft"] = first["generation_ttft"]
        if body.stream_tokens and ttft is not None:
            timings.update(ttft_ms=ttft, ttlt_ms=(perf_counter() - started) * 1000)
        answer = DecomposedAnswer(
            text="".join(texts),
            abstain=all(s.abstain for s in sections),
            sources=sources,
            sections=sections,
            degraded=list(dict.fromkeys(d for s in sections for d in s.degraded)),
            timings_ms=timings,
        )
        set_trace_output("v1/answer", answer.model_dump(mode="json"))
        if body.conversation_id is not None:
            try:
                request.app.state.ragger.store.add_turn(
                    conversation_owner_key(principal),
                    body.conversation_id,
                    question=body.query,
                    answer=answer.text,
                    abstain=answer.abstain,
                    trace_id=trace_id,
                )
            except Exception:
                LOGGER.warning("conversation turn not persisted")
        yield f"event: answer\ndata: {answer.model_dump_json()}\n\n"
        yield _frame("done", {"trace_id": trace_id})

    return StreamingResponse(
        traced_stream(request, stream()),
        media_type="text/event-stream",
        headers={
            "X-Trace-Id": trace_id,
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _frame(name: str, data: object) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _global_text(result: AnswerPayload, offset: int) -> str:
    citations = {s.citation for s in result.sources} if not result.abstain else set()

    def remap(match: re.Match[str]) -> str:
        number = int(match[1])
        if number in citations:
            return f"[{number + offset}]"
        return f"［{match[1]}］"

    return re.sub(r"\[(\d+)\]", remap, result.text)
