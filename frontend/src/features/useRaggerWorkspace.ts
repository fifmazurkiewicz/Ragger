import { useCallback, useEffect, useRef, useState } from "react";
import {
  streamAnswerQuestion,
  createConversation,
  deleteConversation,
  fetchHealth,
  fetchQdrantReady,
  getConversation,
  getDocumentChunks,
  getDocumentIngest,
  listConversations,
  listDocuments,
  purgeDocument,
  replaceDocumentVersion,
  restoreDocument,
  searchDocuments,
  trashDocument,
  uploadDocuments,
  cancelIngestJob,
  watchJobEvents,
} from "../api/client";
import type {
  AnswerPayload,
  ConversationDetail,
  ConversationSummary,
  DocumentChunk,
  DocumentIngestResponse,
  DocumentSummary,
  DecisionRejectedItem,
  Fragment,
  QueuedUploadItem,
  SearchTrace,
  StageEvent,
} from "../api/types";
import type { CatalogView } from "./documents/DocumentCatalogFeature";
import { TERMINAL_JOB } from "./ingest/ingestLabels";
import type { UploadRow } from "./ingest/types";
import { newUploadIdempotencyKey } from "./ingest/uploadIdempotencyKey";
import type { UploadTarget } from "./ingest/uploadTarget";
import {
  privateUploadTarget,
  serializeUploadTarget,
  uploadBlockedReason,
} from "./ingest/uploadTarget";
import { DIAGNOSTIC_PREF_KEY, readDiagnosticPref } from "./search/searchLabels";
import {
  readSearchFeedback,
  saveSearchFeedback,
  type SearchFeedbackVote,
} from "./search/searchFeedbackStorage";
import {
  isPipelineValid,
  readQueryPipelineSettings,
  saveQueryPipelineSettings,
  toApiPipeline,
  type QueryPipelineSettings,
} from "./search/queryPipelineSettings";
import type { AnswerPhase } from "./answer/answerLabels";
import {
  readAnswerStreamTokensPref,
  saveAnswerStreamTokensPref,
} from "./answer/answerStreamTokensPref";
import type { AppNavId } from "../shell/nav";
import {
  readActiveChunkProfile,
  saveActiveChunkProfile,
  type ChunkProfileId,
} from "./documents/chunkingProfiles";
import { chunksLoadIssueFromError } from "./documents/chunkLoadMessages";
import { ingestTraceChunkCount } from "./documents/documentChunkAggregates";
import type { CatalogListTarget } from "./documents/catalogListTarget";
import {
  catalogListTargetAfterUpload,
  catalogListTargetQuery,
} from "./documents/catalogListTarget";
import { prefetchCatalogChunkCounts } from "./documents/prefetchCatalogChunkCounts";

const MOCK_SEARCH_ENABLED = import.meta.env.VITE_MOCK_API === "1";

type BackendHealth = "loading" | "ok" | "down";
type QdrantHealth = "loading" | "ok" | "down" | "skipped";

export function useRaggerWorkspace() {
  const searchAbortRef = useRef<AbortController | null>(null);
  const answerAbortRef = useRef<AbortController | null>(null);
  const uploadAbortRef = useRef<AbortController | null>(null);
  const jobUnsubRef = useRef<Map<string, () => void>>(new Map());
  const chunksAbortRef = useRef<AbortController | null>(null);
  const chunksRequestRef = useRef(0);
  const ingestAbortRef = useRef<AbortController | null>(null);
  const ingestRequestRef = useRef(0);
  const conversationsAbortRef = useRef<AbortController | null>(null);
  const pendingAutoLoadDocIdRef = useRef<string | null>(null);
  const catalogHintsAbortRef = useRef<AbortController | null>(null);

  const [activeNav, setActiveNav] = useState<AppNavId>("search");
  const [backendHealth, setBackendHealth] = useState<BackendHealth>("loading");
  const [qdrantHealth, setQdrantHealth] = useState<QdrantHealth>("loading");
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [cancelBusyJobId, setCancelBusyJobId] = useState<string | null>(null);
  const [uploadRows, setUploadRows] = useState<UploadRow[]>([]);
  const [uploadBatchId, setUploadBatchId] = useState<string | null>(null);
  const [uploadIdempotencyReplayed, setUploadIdempotencyReplayed] =
    useState(false);
  const [uploadTarget, setUploadTarget] = useState<UploadTarget>(
    privateUploadTarget(),
  );
  const [catalogItems, setCatalogItems] = useState<DocumentSummary[]>([]);
  const [catalogChunkCounts, setCatalogChunkCounts] = useState<
    Record<string, number | null | undefined>
  >({});
  const [catalogView, setCatalogView] = useState<CatalogView>("active");
  const [catalogListTarget, setCatalogListTarget] =
    useState<CatalogListTarget>("all");
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [catalogBusyDocId, setCatalogBusyDocId] = useState<string | null>(null);
  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [chunksNextOffset, setChunksNextOffset] = useState<number | null>(null);
  const [chunksLoading, setChunksLoading] = useState(false);
  const [chunksError, setChunksError] = useState<string | null>(null);
  const [chunksPendingIngest, setChunksPendingIngest] = useState(false);
  const [chunksInTrash, setChunksInTrash] = useState(false);
  const [documentIngest, setDocumentIngest] =
    useState<DocumentIngestResponse | null>(null);
  const [documentIngestLoading, setDocumentIngestLoading] = useState(false);
  const [documentIngestError, setDocumentIngestError] = useState<string | null>(
    null,
  );
  const [query, setQuery] = useState(
    "ile kosztuje wypłata z bankomatu za granicą",
  );
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [fragments, setFragments] = useState<Fragment[]>([]);
  const [searchStages, setSearchStages] = useState<StageEvent[]>([]);
  const [traceId, setTraceId] = useState<string | null>(null);
  const [searchQueryClass, setSearchQueryClass] = useState("retrieve");
  const [searchAbstain, setSearchAbstain] = useState(false);
  const [searchAbstainMessage, setSearchAbstainMessage] = useState<
    string | null
  >(null);
  const [searchDegraded, setSearchDegraded] = useState<string[]>([]);
  const [searchTimingsMs, setSearchTimingsMs] = useState<
    Record<string, number>
  >({});
  const [searchDecisionRejected, setSearchDecisionRejected] = useState<
    DecisionRejectedItem[]
  >([]);
  const [searchTrace, setSearchTrace] = useState<SearchTrace | null>(null);
  const [diagnosticMode, setDiagnosticMode] = useState(readDiagnosticPref);
  const [queryPipeline, setQueryPipeline] = useState(readQueryPipelineSettings);
  const onQueryPipelineChange = useCallback((next: QueryPipelineSettings) => {
    setQueryPipeline(next);
    saveQueryPipelineSettings(next);
  }, []);
  const [answerStreamTokens, setAnswerStreamTokens] = useState(
    readAnswerStreamTokensPref,
  );
  const [searchMockBanner, setSearchMockBanner] = useState(MOCK_SEARCH_ENABLED);
  const [searchScopeDocOnly, setSearchScopeDocOnly] = useState(false);
  const [searchResultsAnnounced, setSearchResultsAnnounced] = useState("");
  const [searchFeedbackVote, setSearchFeedbackVote] =
    useState<SearchFeedbackVote | null>(null);
  const [answerBusy, setAnswerBusy] = useState(false);
  const [answerError, setAnswerError] = useState<string | null>(null);
  const [answerFragments, setAnswerFragments] = useState<Fragment[]>([]);
  const [answerPayload, setAnswerPayload] = useState<AnswerPayload | null>(
    null,
  );
  const [answerTraceId, setAnswerTraceId] = useState<string | null>(null);
  const [answerSearchTrace, setAnswerSearchTrace] =
    useState<SearchTrace | null>(null);
  const [answerDecisionRejected, setAnswerDecisionRejected] = useState<
    DecisionRejectedItem[]
  >([]);
  const [answerQueryClass, setAnswerQueryClass] = useState("retrieve");
  const [answerPhase, setAnswerPhase] = useState<AnswerPhase>("idle");
  const [answerStreamText, setAnswerStreamText] = useState("");
  const [answerRewrittenQuery, setAnswerRewrittenQuery] = useState<
    string | null
  >(null);
  const [answerTimingsMs, setAnswerTimingsMs] = useState<
    Record<string, number>
  >({});
  const [answerDegraded, setAnswerDegraded] = useState<string[]>([]);
  const [pendingAnswerQuestion, setPendingAnswerQuestion] = useState<
    string | null
  >(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [conversationsError, setConversationsError] = useState<string | null>(
    null,
  );
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [conversationDetail, setConversationDetail] =
    useState<ConversationDetail | null>(null);
  const [conversationDetailLoading, setConversationDetailLoading] =
    useState(false);
  const [chunkProfile, setChunkProfile] = useState<ChunkProfileId>(
    readActiveChunkProfile,
  );

  const activeDocRow = uploadRows.find(
    (r): r is Extract<UploadRow, { kind: "job" }> =>
      r.kind === "job" && r.doc_id === activeDocId,
  );
  const activeCatalogItem = catalogItems.find(
    (item) => item.document.doc_id === activeDocId,
  );
  const activeDocCompleted =
    activeDocRow?.job?.status === "completed" ||
    activeCatalogItem?.ingest_status === "completed";
  const activeDocFailed =
    activeDocRow?.job?.status === "failed" ||
    activeCatalogItem?.ingest_status === "failed";
  const activeDocFilename =
    activeDocRow?.filename ?? activeCatalogItem?.document.filename ?? null;

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    let active = true;
    async function checkServices() {
      try {
        const data = await fetchHealth(controller.signal);
        if (active) {
          const ok = data.status === "ok";
          setBackendHealth(ok ? "ok" : "down");
          if (ok) {
            const qdrant = await fetchQdrantReady(controller.signal);
            if (active) {
              setQdrantHealth(qdrant.status === "ok" ? "ok" : "down");
            }
          } else {
            setQdrantHealth("skipped");
          }
        }
      } catch {
        if (active) {
          setBackendHealth("down");
          setQdrantHealth("skipped");
        }
      } finally {
        clearTimeout(timeout);
      }
    }
    void checkServices();
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  const loadChunks = useCallback(
    async (docId: string, offset = 0, append = false) => {
      chunksAbortRef.current?.abort();
      const controller = new AbortController();
      chunksAbortRef.current = controller;
      const requestId = ++chunksRequestRef.current;

      setChunksLoading(true);
      setChunksError(null);
      setChunksPendingIngest(false);
      setChunksInTrash(false);
      try {
        const data = await getDocumentChunks(
          docId,
          offset,
          100,
          controller.signal,
        );
        if (requestId !== chunksRequestRef.current) return;
        setChunks((prev) => (append ? [...prev, ...data.items] : data.items));
        setChunksNextOffset(data.next_offset);
      } catch (error) {
        if (requestId !== chunksRequestRef.current) return;
        if (error instanceof DOMException && error.name === "AbortError")
          return;
        const { message, issue } = chunksLoadIssueFromError(error);
        setChunksError(message);
        setChunksPendingIngest(issue === "pending_ingest");
        setChunksInTrash(issue === "in_trash");
        if (!append) setChunks([]);
        setChunksNextOffset(null);
      } finally {
        if (requestId === chunksRequestRef.current) {
          setChunksLoading(false);
        }
      }
    },
    [],
  );

  const loadDocumentIngest = useCallback(async (docId: string) => {
    ingestAbortRef.current?.abort();
    const controller = new AbortController();
    ingestAbortRef.current = controller;
    const requestId = ++ingestRequestRef.current;

    setDocumentIngestLoading(true);
    setDocumentIngestError(null);
    try {
      const data = await getDocumentIngest(docId, controller.signal);
      if (requestId !== ingestRequestRef.current) return;
      setDocumentIngest(data);
      const chunkCount = ingestTraceChunkCount(data);
      if (chunkCount != null) {
        setCatalogChunkCounts((prev) => ({
          ...prev,
          [docId]: chunkCount,
        }));
      }
    } catch (error) {
      if (requestId !== ingestRequestRef.current) return;
      if (error instanceof DOMException && error.name === "AbortError") return;
      setDocumentIngest(null);
      setDocumentIngestError(
        error instanceof Error
          ? error.message
          : "Nie udało się pobrać śladu ingestu.",
      );
    } finally {
      if (requestId === ingestRequestRef.current) {
        setDocumentIngestLoading(false);
      }
    }
  }, []);

  const loadCatalog = useCallback(
    async (view: CatalogView, listTarget: CatalogListTarget) => {
      setCatalogLoading(true);
      setCatalogError(null);
      try {
        const data = await listDocuments({
          includeDeleted: view === "trash",
          target: catalogListTargetQuery(listTarget),
        });
        setCatalogItems(data.items);
        setCatalogChunkCounts({});
      } catch (error) {
        setCatalogError(
          error instanceof Error
            ? error.message
            : "Nie udało się załadować katalogu.",
        );
      } finally {
        setCatalogLoading(false);
      }
    },
    [],
  );

  const fetchCatalog = useCallback(
    () => loadCatalog(catalogView, catalogListTarget),
    [catalogListTarget, catalogView, loadCatalog],
  );

  useEffect(() => {
    if (catalogView !== "active" || catalogLoading) return;
    catalogHintsAbortRef.current?.abort();
    const controller = new AbortController();
    catalogHintsAbortRef.current = controller;
    void prefetchCatalogChunkCounts(
      catalogItems,
      (docId, count) => {
        setCatalogChunkCounts((prev) => {
          if (prev[docId] !== undefined) return prev;
          return { ...prev, [docId]: count };
        });
      },
      controller.signal,
    );
    return () => {
      controller.abort();
    };
  }, [catalogItems, catalogLoading, catalogView]);

  useEffect(() => {
    if (!chunksPendingIngest || !activeDocId) return;
    const timer = window.setInterval(() => {
      void loadChunks(activeDocId, 0, false);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [activeDocId, chunksPendingIngest, loadChunks]);

  const refreshCatalog = useCallback(() => fetchCatalog(), [fetchCatalog]);

  const setCatalogViewAndLoad = useCallback(
    (view: CatalogView) => {
      setCatalogView(view);
      void loadCatalog(view, catalogListTarget);
    },
    [catalogListTarget, loadCatalog],
  );

  const setCatalogListTargetAndLoad = useCallback(
    (listTarget: CatalogListTarget) => {
      setCatalogListTarget(listTarget);
      void loadCatalog(catalogView, listTarget);
    },
    [catalogView, loadCatalog],
  );

  const fetchConversations = useCallback(async () => {
    conversationsAbortRef.current?.abort();
    const controller = new AbortController();
    conversationsAbortRef.current = controller;
    setConversationsLoading(true);
    setConversationsError(null);
    try {
      const data = await listConversations(controller.signal);
      setConversations(data.items);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      setConversationsError(
        error instanceof Error
          ? error.message
          : "Nie udało się załadować rozmów.",
      );
    } finally {
      setConversationsLoading(false);
    }
  }, []);

  const loadConversationDetail = useCallback(async (conversationId: string) => {
    setConversationDetailLoading(true);
    try {
      const data = await getConversation(conversationId);
      setConversationDetail(data);
    } catch (error) {
      setConversationDetail(null);
      setConversationsError(
        error instanceof Error
          ? error.message
          : "Nie udało się wczytać rozmowy.",
      );
    } finally {
      setConversationDetailLoading(false);
    }
  }, []);

  const navigate = useCallback(
    (nav: AppNavId) => {
      setActiveNav(nav);
      if (nav === "documents") void fetchCatalog();
      if (nav === "answer") void fetchConversations();
    },
    [fetchCatalog, fetchConversations],
  );

  const newConversation = useCallback(async () => {
    try {
      const created = await createConversation();
      setActiveConversationId(created.conversation_id);
      setConversationDetail(null);
      await fetchConversations();
    } catch (error) {
      setConversationsError(
        error instanceof Error
          ? error.message
          : "Nie udało się utworzyć rozmowy.",
      );
    }
  }, [fetchConversations]);

  const selectConversation = useCallback(
    (id: string) => {
      setActiveConversationId(id);
      setAnswerFragments([]);
      setAnswerPayload(null);
      setAnswerTraceId(null);
      setAnswerStreamText("");
      setAnswerRewrittenQuery(null);
      setAnswerTimingsMs({});
      setAnswerDegraded([]);
      setAnswerPhase("idle");
      setAnswerError(null);
      void loadConversationDetail(id);
    },
    [loadConversationDetail],
  );

  const deleteConversationById = useCallback(
    async (id: string) => {
      const conv = conversations.find((c) => c.conversation_id === id);
      const ok = window.confirm(
        `Usunąć rozmowę „${conv?.title ?? id}”? Tej operacji nie cofniesz.`,
      );
      if (!ok) return;
      try {
        await deleteConversation(id);
        if (activeConversationId === id) {
          setActiveConversationId(null);
          setConversationDetail(null);
        }
        await fetchConversations();
      } catch (error) {
        setConversationsError(
          error instanceof Error
            ? error.message
            : "Usunięcie rozmowy nie powiodło się.",
        );
      }
    },
    [activeConversationId, conversations, fetchConversations],
  );

  const ensureConversationId = useCallback(async (): Promise<string> => {
    if (activeConversationId) return activeConversationId;
    const created = await createConversation();
    const id = created.conversation_id;
    setActiveConversationId(id);
    await fetchConversations();
    return id;
  }, [activeConversationId, fetchConversations]);

  const selectDocument = useCallback(
    (docId: string) => {
      // Explicit choice wins over an auto-load whose effect has not run yet.
      pendingAutoLoadDocIdRef.current = null;
      setActiveDocId(docId);
      const row = uploadRows.find(
        (r): r is Extract<UploadRow, { kind: "job" }> =>
          r.kind === "job" && r.doc_id === docId,
      );
      const catalog = catalogItems.find(
        (item) => item.document.doc_id === docId,
      );
      const completed =
        row?.job?.status === "completed" ||
        catalog?.ingest_status === "completed";
      setChunks([]);
      setChunksNextOffset(null);
      setChunksError(null);
      setChunksPendingIngest(false);
      setChunksInTrash(false);
      setDocumentIngest(null);
      setDocumentIngestError(null);
      setDocumentIngestLoading(false);
      ingestAbortRef.current?.abort();
      if (completed) {
        void loadChunks(docId, 0, false);
        void loadDocumentIngest(docId);
      }
    },
    [catalogItems, loadChunks, loadDocumentIngest, uploadRows],
  );

  const trashCatalogDocument = useCallback(
    async (docId: string, title: string) => {
      const ok = window.confirm(
        `Przenieść „${title}” do kosza? Wyszukiwanie przestanie zwracać ten dokument.`,
      );
      if (!ok) return;
      setCatalogBusyDocId(docId);
      try {
        await trashDocument(docId);
        if (activeDocId === docId) {
          setActiveDocId(null);
          setChunks([]);
          setChunksNextOffset(null);
          setDocumentIngest(null);
          setDocumentIngestError(null);
        }
        await refreshCatalog();
      } catch (error) {
        setCatalogError(
          error instanceof Error
            ? error.message
            : "Usunięcie do kosza nie powiodło się.",
        );
      } finally {
        setCatalogBusyDocId(null);
      }
    },
    [activeDocId, refreshCatalog],
  );

  const restoreCatalogDocument = useCallback(
    async (docId: string) => {
      setCatalogBusyDocId(docId);
      try {
        await restoreDocument(docId);
        await refreshCatalog();
      } catch (error) {
        setCatalogError(
          error instanceof Error
            ? error.message
            : "Przywracanie nie powiodło się.",
        );
      } finally {
        setCatalogBusyDocId(null);
      }
    },
    [refreshCatalog],
  );

  const purgeCatalogDocument = useCallback(
    async (docId: string, title: string) => {
      const ok = window.confirm(
        `Trwale usunąć „${title}” z kosza? Zniknie plik, metadane i chunki — bez odwracania.`,
      );
      if (!ok) return;
      setCatalogBusyDocId(docId);
      try {
        await purgeDocument(docId);
        if (activeDocId === docId) {
          setActiveDocId(null);
          setChunks([]);
          setChunksNextOffset(null);
          setDocumentIngest(null);
          setDocumentIngestError(null);
        }
        await refreshCatalog();
      } catch (error) {
        setCatalogError(
          error instanceof Error
            ? error.message
            : "Trwałe usunięcie nie powiodło się.",
        );
      } finally {
        setCatalogBusyDocId(null);
      }
    },
    [activeDocId, refreshCatalog],
  );

  const attachJobWatch = useCallback(
    (item: QueuedUploadItem) => {
      if (jobUnsubRef.current.has(item.job_id)) return;

      const clearSub = () => {
        jobUnsubRef.current.get(item.job_id)?.();
        jobUnsubRef.current.delete(item.job_id);
      };

      const stop = watchJobEvents(
        item.job_id,
        (status) => {
          setUploadRows((rows) =>
            rows.map((row) =>
              row.kind === "job" && row.job_id === item.job_id
                ? {
                    ...row,
                    job: status,
                    streamError: null,
                    connectingHint: null,
                  }
                : row,
            ),
          );
          if (status.status === "completed") {
            setActiveDocId((current) => {
              if (current === null) {
                pendingAutoLoadDocIdRef.current = status.doc_id;
                return status.doc_id;
              }
              return current;
            });
            setCatalogItems((items) =>
              items.map((item) =>
                item.document.doc_id === status.doc_id
                  ? { ...item, ingest_status: "completed" }
                  : item,
              ),
            );
            const traceChunks = status.trace?.steps.find(
              (s) => s.stage === "chunking",
            )?.metrics.chunks;
            if (traceChunks != null) {
              setCatalogChunkCounts((prev) => ({
                ...prev,
                [status.doc_id]: traceChunks,
              }));
            }
            void refreshCatalog();
          }
          if (TERMINAL_JOB.has(status.status)) {
            clearSub();
          }
        },
        (message) => {
          setUploadRows((rows) =>
            rows.map((row) =>
              row.kind === "job" && row.job_id === item.job_id
                ? { ...row, streamError: message, connectingHint: null }
                : row,
            ),
          );
          clearSub();
        },
        () => {
          setUploadRows((rows) =>
            rows.map((row) =>
              row.kind === "job" && row.job_id === item.job_id
                ? { ...row, connectingHint: "Łączenie ponowne…" }
                : row,
            ),
          );
        },
      );
      jobUnsubRef.current.set(item.job_id, stop);
    },
    [refreshCatalog],
  );

  const replaceCatalogDocument = useCallback(
    async (docId: string, file: File) => {
      setCatalogBusyDocId(docId);
      setCatalogError(null);
      try {
        const result = await replaceDocumentVersion(docId, file);
        if (result.status === "unchanged") {
          setCatalogError(
            "Bez zmian — ten sam hash treści co bieżąca wersja dokumentu.",
          );
          return;
        }
        const watchItem: QueuedUploadItem = {
          filename: file.name,
          status: "queued",
          doc_id: result.doc_id,
          job_id: result.job_id,
          version: result.version,
          replaces_version: result.replaces_version,
        };
        setUploadRows((rows) => [
          ...rows,
          {
            filename: file.name,
            kind: "job",
            doc_id: result.doc_id,
            job_id: result.job_id,
            job: null,
            connectingHint: "Otwieranie strumienia SSE…",
          },
        ]);
        attachJobWatch(watchItem);
        selectDocument(docId);
        await refreshCatalog();
      } catch (error) {
        setCatalogError(
          error instanceof Error
            ? error.message
            : "Zastąpienie wersji nie powiodło się.",
        );
      } finally {
        setCatalogBusyDocId(null);
      }
    },
    [attachJobWatch, refreshCatalog, selectDocument],
  );

  useEffect(() => {
    const docId = pendingAutoLoadDocIdRef.current;
    if (!docId) return;
    pendingAutoLoadDocIdRef.current = null;
    void loadChunks(docId, 0, false);
    void loadDocumentIngest(docId);
  }, [activeDocId, loadChunks, loadDocumentIngest]);

  useEffect(() => {
    const unsubs = jobUnsubRef;
    const searchAbort = searchAbortRef;
    const answerAbort = answerAbortRef;
    const uploadAbort = uploadAbortRef;
    return () => {
      for (const stop of unsubs.current.values()) stop();
      unsubs.current.clear();
      searchAbort.current?.abort();
      answerAbort.current?.abort();
      uploadAbort.current?.abort();
      chunksAbortRef.current?.abort();
      ingestAbortRef.current?.abort();
      conversationsAbortRef.current?.abort();
      catalogHintsAbortRef.current?.abort();
    };
  }, []);

  const onUpload = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList?.length) return;
      const blocked = uploadBlockedReason(uploadTarget);
      if (blocked) {
        setUploadError(blocked);
        return;
      }
      for (const stop of jobUnsubRef.current.values()) stop();
      jobUnsubRef.current.clear();
      uploadAbortRef.current?.abort();
      const controller = new AbortController();
      uploadAbortRef.current = controller;

      setUploadBusy(true);
      setUploadError(null);
      setUploadBatchId(null);
      setUploadIdempotencyReplayed(false);
      setFragments([]);
      setSearchStages([]);
      setTraceId(null);
      setSearchAbstain(false);
      setSearchAbstainMessage(null);
      setSearchDegraded([]);
      try {
        const response = await uploadDocuments(Array.from(fileList), {
          signal: controller.signal,
          idempotencyKey: newUploadIdempotencyKey(),
          target: serializeUploadTarget(uploadTarget),
        });
        setUploadBatchId(response.batch_id);
        setUploadIdempotencyReplayed(response.idempotencyReplayed);
        const rows: UploadRow[] = [];
        for (const item of response.items) {
          if (item.status === "rejected") {
            rows.push({
              filename: item.filename,
              kind: "rejected",
              detail: item.error.detail ?? item.error.error,
            });
            continue;
          }
          if (item.status === "unchanged") {
            rows.push({
              filename: item.filename,
              kind: "unchanged",
              doc_id: item.doc_id,
            });
            continue;
          }
          rows.push({
            filename: item.filename,
            kind: "job",
            doc_id: item.doc_id,
            job_id: item.job_id,
            job: null,
            connectingHint: "Otwieranie strumienia SSE…",
          });
          attachJobWatch(item);
        }
        setUploadRows(rows);
        if (activeNav === "documents") {
          const nextListTarget = catalogListTargetAfterUpload(
            uploadTarget.kind === "group" ? "group" : "private",
          );
          setCatalogListTarget(nextListTarget);
          void loadCatalog(catalogView, nextListTarget);
        }
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError")
          return;
        setUploadError(
          error instanceof Error ? error.message : "Upload nie powiódł się.",
        );
      } finally {
        setUploadBusy(false);
        uploadAbortRef.current = null;
      }
    },
    [activeNav, attachJobWatch, catalogView, loadCatalog, uploadTarget],
  );

  const onCancelIngestJob = useCallback(async (jobId: string) => {
    setCancelBusyJobId(jobId);
    try {
      const status = await cancelIngestJob(jobId);
      setUploadRows((rows) =>
        rows.map((row) =>
          row.kind === "job" && row.job_id === jobId
            ? { ...row, job: status, streamError: null }
            : row,
        ),
      );
      if (TERMINAL_JOB.has(status.status)) {
        jobUnsubRef.current.get(jobId)?.();
        jobUnsubRef.current.delete(jobId);
      }
    } catch (error) {
      setUploadRows((rows) =>
        rows.map((row) =>
          row.kind === "job" && row.job_id === jobId
            ? {
                ...row,
                streamError:
                  error instanceof Error
                    ? error.message
                    : "Anulowanie nie powiodło się.",
              }
            : row,
        ),
      );
    } finally {
      setCancelBusyJobId(null);
    }
  }, []);

  const onSearch = useCallback(async () => {
    const trimmed = query.trim();
    if (!trimmed) return;
    if (!isPipelineValid(queryPipeline)) {
      setSearchError("Włącz co najmniej jeden z etapów BM25 lub kNN.");
      return;
    }
    searchAbortRef.current?.abort();
    const controller = new AbortController();
    searchAbortRef.current = controller;
    setSearchBusy(true);
    setSearchError(null);
    setSearchStages([]);
    setFragments([]);
    setSearchAbstain(false);
    setSearchAbstainMessage(null);
    setSearchDegraded([]);
    setSearchResultsAnnounced("");
    setSearchFeedbackVote(null);
    setSearchQueryClass("retrieve");
    setSearchTrace(null);
    try {
      const scopeDocId =
        searchScopeDocOnly &&
        activeDocId &&
        activeDocCompleted &&
        !activeDocFailed
          ? activeDocId
          : undefined;
      const data = await searchDocuments(
        {
          query: trimmed,
          scope: scopeDocId ? { doc_ids: [scopeDocId] } : undefined,
          pipeline: toApiPipeline(queryPipeline),
        },
        { signal: controller.signal, debug: diagnosticMode },
      );
      setFragments(data.results);
      setSearchStages(data.stage_events);
      setTraceId(data.trace_id);
      setSearchQueryClass(data.query_class ?? "retrieve");
      setSearchFeedbackVote(readSearchFeedback(data.trace_id));
      setSearchAbstain(data.abstain);
      setSearchAbstainMessage(data.message ?? null);
      setSearchDegraded(data.degraded ?? []);
      setSearchTimingsMs(data.timings_ms ?? {});
      setSearchDecisionRejected(data.gemini_decisions_rejected ?? []);
      setSearchTrace(diagnosticMode ? (data.trace ?? null) : null);
      if (data.mock) setSearchMockBanner(true);
      const count = data.results.length;
      setSearchResultsAnnounced(
        data.abstain && count === 0
          ? data.message
            ? `Abstain: ${data.message}`
            : "Brak trafień (abstain)."
          : `Znaleziono ${count} wyników.`,
      );
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      setSearchError(
        error instanceof Error
          ? error.message
          : "Wyszukiwanie nie powiodło się.",
      );
    } finally {
      setSearchBusy(false);
    }
  }, [
    activeDocCompleted,
    activeDocFailed,
    activeDocId,
    query,
    queryPipeline,
    diagnosticMode,
    searchScopeDocOnly,
  ]);

  const onAnswer = useCallback(async () => {
    const trimmed = query.trim();
    if (!trimmed) return;
    if (!isPipelineValid(queryPipeline)) {
      setAnswerError("Włącz co najmniej jeden z etapów BM25 lub kNN.");
      return;
    }
    let conversationId: string;
    try {
      conversationId = await ensureConversationId();
    } catch (error) {
      setAnswerError(
        error instanceof Error
          ? error.message
          : "Nie udało się przygotować rozmowy.",
      );
      return;
    }
    answerAbortRef.current?.abort();
    const controller = new AbortController();
    answerAbortRef.current = controller;
    setAnswerBusy(true);
    setAnswerError(null);
    setAnswerFragments([]);
    setAnswerPayload(null);
    setAnswerTraceId(null);
    setAnswerSearchTrace(null);
    setAnswerDecisionRejected([]);
    setAnswerQueryClass("retrieve");
    setAnswerStreamText("");
    setAnswerRewrittenQuery(null);
    setAnswerTimingsMs({});
    setAnswerDegraded([]);
    setPendingAnswerQuestion(trimmed);
    setAnswerPhase("retrieval");
    setQuery("");
    try {
      await streamAnswerQuestion(
        {
          query: trimmed,
          conversation_id: conversationId,
          stream_tokens: answerStreamTokens,
          pipeline: toApiPipeline(queryPipeline),
        },
        {
          onFragments: (payload) => {
            setAnswerFragments(payload.results);
            setAnswerTraceId(payload.trace_id);
            setAnswerQueryClass(payload.query_class ?? "retrieve");
            setAnswerRewrittenQuery(payload.rewritten_query ?? null);
            setAnswerTimingsMs(payload.timings_ms ?? {});
            setAnswerDegraded(payload.degraded ?? []);
            setAnswerSearchTrace(
              diagnosticMode ? (payload.trace ?? null) : null,
            );
            setAnswerDecisionRejected(
              diagnosticMode ? (payload.gemini_decisions_rejected ?? []) : [],
            );
            setAnswerPhase("generating");
          },
          onToken: (delta) => {
            setAnswerStreamText((prev) => prev + delta);
            setAnswerPhase("generating");
          },
          onAnswer: (payload) => {
            setAnswerPayload(payload);
            // The `answer` frame is authoritative: tokens are only a preview and may
            // carry text the server removed (e.g. rates in a clarifying question).
            setAnswerStreamText(payload.text);
            if (payload.timings_ms) {
              setAnswerTimingsMs((prev) => ({
                ...prev,
                ...payload.timings_ms,
              }));
            }
            setAnswerPhase("ready");
          },
          onDone: (traceId) => setAnswerTraceId(traceId),
        },
        controller.signal,
        { debug: diagnosticMode },
      );
      setPendingAnswerQuestion(null);
      await loadConversationDetail(conversationId);
      await fetchConversations();
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      setAnswerPhase("idle");
      setPendingAnswerQuestion(null);
      setAnswerError(
        error instanceof Error ? error.message : "Odpowiedź nie powiodła się.",
      );
    } finally {
      setAnswerBusy(false);
    }
  }, [
    answerStreamTokens,
    diagnosticMode,
    ensureConversationId,
    fetchConversations,
    loadConversationDetail,
    query,
    queryPipeline,
  ]);

  const onSearchFeedback = useCallback(
    (vote: SearchFeedbackVote) => {
      if (!traceId) return;
      saveSearchFeedback({
        trace_id: traceId,
        query: query.trim(),
        vote,
      });
      setSearchFeedbackVote(vote);
    },
    [query, traceId],
  );

  const onChunkProfileChange = useCallback((id: ChunkProfileId) => {
    setChunkProfile(id);
    saveActiveChunkProfile(id);
  }, []);

  const onAnswerStreamTokensChange = useCallback((enabled: boolean) => {
    setAnswerStreamTokens(enabled);
    saveAnswerStreamTokensPref(enabled);
  }, []);

  const onDiagnosticModeChange = useCallback((enabled: boolean) => {
    setDiagnosticMode(enabled);
    try {
      if (enabled) localStorage.setItem(DIAGNOSTIC_PREF_KEY, "1");
      else localStorage.removeItem(DIAGNOSTIC_PREF_KEY);
    } catch {
      /* preferencje opcjonalne */
    }
  }, []);

  const searchTitleSuffix = searchMockBanner
    ? "wyszukiwanie (mock / SSE)"
    : "wyszukiwanie (SSE)";

  return {
    activeNav,
    setActiveNav: navigate,
    backendHealth,
    qdrantHealth,
    envMockEnabled: MOCK_SEARCH_ENABLED,
    uploadBusy,
    uploadError,
    uploadRows,
    uploadBatchId,
    uploadIdempotencyReplayed,
    uploadTarget,
    setUploadTarget,
    catalogView,
    catalogListTarget,
    setCatalogListTarget: setCatalogListTargetAndLoad,
    catalogChunkCounts,
    setCatalogView: setCatalogViewAndLoad,
    catalogItems,
    catalogLoading,
    catalogError,
    catalogBusyDocId,
    refreshCatalog,
    trashCatalogDocument,
    restoreCatalogDocument,
    purgeCatalogDocument,
    replaceCatalogDocument,
    activeDocId,
    activeDocCompleted,
    activeDocRow,
    activeDocFilename,
    chunks,
    chunksNextOffset,
    chunksLoading,
    chunksError,
    chunksPendingIngest,
    chunksInTrash,
    documentIngest,
    documentIngestLoading,
    documentIngestError,
    query,
    setQuery,
    queryPipeline,
    onQueryPipelineChange,
    searchBusy,
    searchError,
    fragments,
    searchStages,
    traceId,
    searchQueryClass,
    answerQueryClass,
    searchAbstain,
    searchAbstainMessage,
    searchDegraded,
    searchTimingsMs,
    searchDecisionRejected,
    searchTrace,
    diagnosticMode,
    searchMockBanner,
    searchScopeDocOnly,
    setSearchScopeDocOnly,
    searchResultsAnnounced,
    searchTitleSuffix,
    searchFeedbackVote,
    onSearchFeedback,
    onUpload,
    onCancelIngestJob,
    cancelBusyJobId,
    onSearch,
    onAnswer,
    answerStreamTokens,
    onAnswerStreamTokensChange,
    onDiagnosticModeChange,
    selectDocument,
    loadChunks,
    answerBusy,
    answerError,
    answerFragments,
    answerPayload,
    answerTraceId,
    answerSearchTrace,
    answerDecisionRejected,
    answerPhase,
    answerStreamText,
    answerRewrittenQuery,
    answerTimingsMs,
    answerDegraded,
    pendingAnswerQuestion,
    conversations,
    conversationsLoading,
    conversationsError,
    activeConversationId,
    conversationDetail,
    conversationDetailLoading,
    newConversation,
    selectConversation,
    deleteConversationById,
    fetchConversations,
    chunkProfile,
    onChunkProfileChange,
  };
}
