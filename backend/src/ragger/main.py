import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from ragger.analyze_reindex.llm import OpenRouterJson
from ragger.analyze_reindex.service import AnalyzeReindexService
from ragger.analyze_reindex.store import AnalyzeStore
from ragger.analyze_reindex.trace import SessionTracer
from ragger.answer_api import router as answer_router
from ragger.answer_llm import OpenRouterAnswer
from ragger.api.admin import router as admin_router
from ragger.api.admin_login import router as admin_login_router
from ragger.api.admin_quality import router as admin_quality_router
from ragger.api.admin_users import members_router as admin_members_router
from ragger.api.admin_users import router as admin_users_router
from ragger.api.analyze_reindex import document_router as analyze_reindex_doc_router
from ragger.api.analyze_reindex import group_router as analyze_reindex_router
from ragger.api.auth import router as auth_router
from ragger.api.conversations import router as conversations_router
from ragger.api.groups import router as groups_router
from ragger.api.ingest import router as ingest_router
from ragger.api.ingest import (
    starlette_http_exception_handler,
    validation_exception_handler,
)
from ragger.api.logs import router as logs_router
from ragger.api.records import router as records_router
from ragger.app_state import build_state
from ragger.auth.bootstrap import ensure_admin_user, ensure_env_api_key
from ragger.auth.keys import ApiKeyService
from ragger.bm25 import PolishBM25
from ragger.config import Settings
from ragger.db.prompts import PromptOverrideStore
from ragger.db.users import UserStore
from ragger.decisions import OpenRouterDecisions
from ragger.decompose import QuestionDecomposer
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.ingest.group_audit import report_documents_without_group
from ragger.ingest.trash import purge_expired_trash
from ragger.langfuse_trace import LangfuseTracer
from ragger.logging_safety import install_log_redaction, secret_values
from ragger.logs import RequestLogMiddleware, install_log_buffer
from ragger.mcp_api import router as mcp_router
from ragger.monitoring import init_monitoring
from ragger.prompt_loader import PromptLoader
from ragger.query_rewrite import OpenRouterQueryRewriter
from ragger.rerank import OpenRouterRerank
from ragger.router import DecisionsRouter
from ragger.search import SearchPipeline
from ragger.search_api import router as search_router
from ragger.spend import SpendMiddleware
from ragger.warmup import shared_http_client, warmup_search_stack


class Health(BaseModel):
    status: Literal["ok"] = "ok"


async def _build_chunk_indexer(
    settings: Settings, http: httpx.AsyncClient, client: AsyncQdrantClient
) -> tuple[TextChunkIndexer, bool, SearchPipeline | None]:
    api_key = settings.openrouter_api_key.get_secret_value()
    embeddings = OpenRouterEmbeddings(http, api_key)
    decisions = OpenRouterDecisions(http, api_key)
    indexer = TextChunkIndexer(
        client, embeddings, PolishBM25(settings.resolved_bm25_dictionary_path())
    )
    if settings.qdrant_collection:
        indexer.collection_name = settings.qdrant_collection
    if settings.qdrant_collection_alias:
        indexer.collection_name = settings.qdrant_collection_alias
    search: SearchPipeline | None = None
    try:
        if settings.qdrant_collection_alias:
            aliases = await client.get_aliases()
            if indexer.collection_name not in {
                entry.alias_name for entry in aliases.aliases
            }:
                raise ValueError("configured Qdrant alias missing")
        await indexer.provision()
        search = SearchPipeline(
            indexer,
            indexer.bm25,
            embeddings,
            decisions,
            OpenRouterRerank(http, api_key, settings.rerank_top_n),
            retrieval_top_k=settings.retrieval_top_k,
        )
        return indexer, True, search
    except Exception:
        logging.getLogger(__name__).warning("index_unavailable")
        return indexer, False, None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    http = shared_http_client()
    qdrant = AsyncQdrantClient(
        url=str(settings.qdrant_url), timeout=2, check_compatibility=False
    )
    restore_logging = None
    uninstall_logs = None
    try:
        indexer, index_ready, search = await _build_chunk_indexer(
            settings, http, qdrant
        )
        state = build_state(settings, indexer=indexer)
        prompt_overrides = PromptOverrideStore(settings.sqlite_path())
        prompt_loader = PromptLoader(settings, http, override_get=prompt_overrides.get)
        app.state.prompt_overrides = prompt_overrides
        app.state.prompt_loader = prompt_loader
        api_key = settings.openrouter_api_key.get_secret_value()
        app.state.answer_generator = OpenRouterAnswer(
            http, api_key, prompt_loader=prompt_loader
        )
        app.state.query_rewriter = OpenRouterQueryRewriter(
            http, api_key, prompt_loader=prompt_loader
        )
        app.state.query_router = DecisionsRouter(http, api_key)
        app.state.question_decomposer = QuestionDecomposer(
            http, api_key, prompt_loader=prompt_loader
        )
        app.state.embeddings = search.embeddings if search else None
        app.state.index = indexer
        app.state.index_ready = index_ready
        app.state.search = search
        app.state.langfuse = LangfuseTracer.from_settings(settings, http)
        await warmup_search_stack(
            bm25=indexer.bm25,
            qdrant=qdrant,
            collection_name=indexer.collection_name,
            http=http,
            api_key=api_key,
            embeddings=app.state.embeddings,
        )
        purged = await purge_expired_trash(state)
        if purged:
            logging.getLogger(__name__).info(
                "purged %s expired trash document(s)", purged
            )
        report_documents_without_group(state.store)
        restore_logging = install_log_redaction(state.settings)
        app.state.log_buffer, uninstall_logs = install_log_buffer(
            secret_values(state.settings),
            file=state.settings.ragger_data_dir / "logs" / "ragger.jsonl"
            if state.settings.ragger_log_file
            else None,
        )
        init_monitoring(state.settings)
        pepper = settings.ragger_api_key_pepper.get_secret_value()
        app.state.api_keys = (
            ApiKeyService(
                settings.sqlite_path(),
                pepper,
                daily_cost_budget_usd=settings.ragger_daily_cost_budget_usd,
            )
            if pepper
            else None
        )
        if app.state.api_keys is not None:
            ensure_env_api_key(
                app.state.api_keys,
                settings.ragger_api_key.get_secret_value(),
                extra_groups=settings.ragger_api_key_groups.split(","),
                explicit_scopes=settings.ragger_api_key_scopes.split(","),
            )
        user_store = UserStore(settings.sqlite_path())
        app.state.user_store = user_store
        ensure_admin_user(
            user_store,
            settings.admin_login,
            settings.admin_password.get_secret_value(),
        )
        app.state.settings = settings
        app.state.admin_login = settings.admin_login.strip()
        app.state.admin_password = settings.admin_password.get_secret_value()
        app.state.admin_session_secret = settings.admin_session_secret()

        app.state.api_key_rotation_grace_seconds = (
            settings.ragger_api_key_rotation_grace_seconds
        )
        analyze_store = AnalyzeStore(settings.sqlite_path())
        app.state.analyze_reindex = AnalyzeReindexService(
            store=analyze_store,
            state=state,
            llm=OpenRouterJson(http, api_key),
            tracer=SessionTracer(app.state.langfuse),
            settings=settings,
        )
        await app.state.analyze_reindex.recover()
        state.worker.start()
        app.state.ragger = state
        try:
            yield
        finally:
            await state.worker.stop()
            state.store.close()
            prompt_overrides.close()
            user_store.close()
            analyze_store.close()
            if app.state.api_keys is not None:
                app.state.api_keys.close()
    finally:
        if uninstall_logs is not None:
            uninstall_logs()
        if restore_logging is not None:
            restore_logging()
        await qdrant.close()
        await http.aclose()


def create_app() -> FastAPI:
    application = FastAPI(title="Ragger", lifespan=lifespan)
    application.add_middleware(SpendMiddleware)
    application.add_middleware(RequestLogMiddleware)  # outermost: times everything
    application.include_router(ingest_router)
    application.include_router(records_router)
    application.include_router(conversations_router)
    application.include_router(search_router)
    application.include_router(answer_router)
    application.include_router(mcp_router)
    application.include_router(auth_router)
    application.include_router(groups_router)
    application.include_router(analyze_reindex_router)
    application.include_router(analyze_reindex_doc_router)
    application.include_router(admin_login_router)
    application.include_router(admin_router)
    application.include_router(logs_router)
    application.include_router(admin_quality_router)
    application.include_router(admin_users_router)
    application.include_router(admin_members_router)
    application.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,  # type: ignore[arg-type]
    )
    application.add_exception_handler(HTTPException, _http_exception_handler)  # type: ignore[arg-type]
    application.add_exception_handler(
        StarletteHTTPException,
        starlette_http_exception_handler,  # type: ignore[arg-type]
    )
    return application


def _http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict):
        return JSONResponse(
            status_code=exc.status_code, content=exc.detail, headers=exc.headers
        )
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": "error", "detail": str(exc.detail)},
    )


app = create_app()


@app.get("/health", tags=["health"])
def health() -> Health:
    """Process liveness only; external providers are not checked."""
    return Health()
