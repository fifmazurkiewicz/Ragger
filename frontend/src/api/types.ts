/** Typy z docs/api/search.openapi.yaml i docs/api/ingest.openapi.yaml (SH-13). */

export type ApiError = {
  error: string;
  detail?: string | null;
  trace_id?: string | null;
};

export type HistoryTurn = {
  role: "user" | "assistant";
  content: string;
};

export type SearchPipelineStages = {
  bm25?: boolean;
  knn?: boolean;
  drex?: boolean;
  rerank?: boolean;
};

export type SearchPipelineBody = {
  stages?: SearchPipelineStages;
  decider?: "drex_max" | "gemini_decisions" | "none";
  gemini_model?: string;
};

export type SearchRequest = {
  query: string;
  scope?: { group_ids?: string[]; doc_ids?: string[] };
  top_k?: number;
  history?: HistoryTurn[];
  pipeline?: SearchPipelineBody;
};

/** API-09: `/v1/answer` — `conversation_id` zamiast `history`. */
export type AnswerRequest = SearchRequest & {
  conversation_id?: string | null;
  stream_tokens?: boolean;
};

export type ConversationSummary = {
  conversation_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  turns: number;
};

export type ConversationTurn = {
  seq: number;
  question: string;
  answer: string;
  abstain: boolean;
  trace_id: string | null;
  created_at: string;
};

export type ConversationDetail = {
  conversation: ConversationSummary;
  items: ConversationTurn[];
};

export type ConversationListResponse = {
  items: ConversationSummary[];
};

export type CreatedConversationResponse = {
  conversation_id: string;
};

export type StagePos = {
  rank: number | null;
  score: number | null;
};

export type DrexStage = {
  p_yes: number | null;
  rank?: number | null;
};

export type GeminiDecisionsStage = DrexStage;

export type Stages = {
  bm25?: StagePos;
  knn?: StagePos;
  rrf?: StagePos;
  gemini_decisions?: GeminiDecisionsStage;
  rerank?: StagePos;
};

/** Propozycja UX (mock R1) — lista odrzuconych na Drex Max; docelowo SH-13. */
export type DrexRejectedItem = {
  chunk_id: string;
  source: { label: string };
  page: number | null;
  p_yes: number;
};

/** D-122: treść chunka z GET /v1/chunks/{id} (poza trace, z ACL). */
export type ChunkContent = {
  chunk_id: string;
  doc_id: string;
  title: string;
  page: number | null;
  page_end?: number | null;
  section?: string | null;
  kind: "text" | "table";
  text: string;
  path: string;
};

/** IDX-07: ślad kandydatów w JSON przy ?debug=true (bez tekstu chunków). */
export type TraceCandidate = {
  chunk_id: string;
  rank: number;
  score: number;
  p_yes?: number | null;
  bm25?: StagePos;
  knn?: StagePos;
};

export type SearchTrace = {
  bm25: TraceCandidate[];
  knn: TraceCandidate[];
  rrf: TraceCandidate[];
  gemini_decisions?: TraceCandidate[] | null;
  gemini_decisions_skipped?: boolean | null;
  rerank?: TraceCandidate[] | null;
  rerank_skipped?: boolean;
};

export type Fragment = {
  rank: number;
  chunk_id: string;
  doc_id: string;
  title: string;
  page: number | null;
  page_end?: number | null;
  section?: string | null;
  /** SHA-256 of `text` — version of the cited passage (RG-CITATION-SCHEMA). */
  content_hash?: string;
  text: string;
  score: number;
  source: { label: string; url?: string | null };
  stages?: Stages;
};

export type SearchResponse = {
  trace_id: string;
  query_class: "retrieve" | "decompose" | "clarify" | "refuse";
  rewritten_query?: string | null;
  abstain: boolean;
  message?: string | null;
  degraded: Array<
    | "router_timeout"
    | "embedding_unavailable"
    | "gemini_decisions_skipped"
    | "rerank_skipped"
  >;
  results: Fragment[];
  timings_ms: Record<string, number>;
  trace?: SearchTrace | null;
  gemini_decisions_rejected?: DrexRejectedItem[];
};

export type StageEvent = {
  stage: "router" | "bm25_knn" | "rrf" | "drex" | "gemini_decisions" | "rerank";
  elapsed_ms: number;
  candidates: number;
  status?: "ok" | "disabled" | "skipped" | "error" | "timeout" | null;
  reason?: string | null;
  model?: string | null;
  /** D-128: decision stage passed the soft 5 s budget (result still used). */
  soft_budget_exceeded?: boolean | null;
  /** D-128: seconds waited before the single retry after a provider 429. */
  retry_after_s?: number | null;
  /** D-129: osobne liczby list przed RRF (stage=bm25_knn). */
  bm25_candidates?: number | null;
  knn_candidates?: number | null;
};

export type AnswerSource = {
  citation: number;
  chunk_id: string;
  doc_id: string;
  title: string;
  page: number | null;
  /** Link do oryginału na stronie banku (manifest); `null`/brak, gdy nieznany. */
  source_url?: string | null;
};

/** Źródło nazwane w przypisaniu „Na podstawie …” na początku odpowiedzi. */
export type AnswerAttribution = { title: string; url?: string | null };

/** Ramka `answer` z API-02 (`POST /v1/answer`). */
export type AnswerPayload = {
  text: string;
  abstain: boolean;
  stub?: boolean;
  sources?: AnswerSource[];
  attribution?: AnswerAttribution[];
  degraded?: Array<"answer_unavailable" | "answer_invalid" | "answer_timeout">;
  /** Generation + merged search timings (`gemini_decisions`, `ttft_ms`, `ttlt_ms`, `total_ms`). */
  timings_ms?: Record<string, number>;
};

export type AnswerStreamResult = {
  trace_id: string;
  fragments: SearchResponse;
  answer: AnswerPayload;
};

export type QueuedUploadItem = {
  filename: string;
  status: "queued";
  doc_id: string;
  job_id: string;
  version?: number;
  replaces_version?: number | null;
};

export type RejectedUploadItem = {
  filename: string;
  status: "rejected";
  error: ApiError;
};

/** ING-09: ta sama nazwa i treść co aktywny, zaindeksowany dokument; bez joba. */
export type UnchangedUploadItem = {
  filename: string;
  status: "unchanged";
  doc_id: string;
};

export type DocumentUploadItem =
  QueuedUploadItem | RejectedUploadItem | UnchangedUploadItem;

export type DocumentUploadResponse = {
  batch_id: string;
  items: DocumentUploadItem[];
};

export type IngestJobStatus = {
  job_id: string;
  batch_id: string;
  doc_id: string;
  status:
    "queued" | "parsing" | "chunking" | "indexing" | "completed" | "failed";
  chunks_count: number;
  error_code:
    | "invalid_pdf"
    | "invalid_docx"
    | "parse_failed"
    | "index_unavailable"
    | "embedding_unavailable"
    | "interrupted"
    | "cancelled"
    | null;
  created_at: string;
  updated_at: string;
  queue_position?: number | null;
  cancel_requested?: boolean;
  /** ING-08: kroki i ostrzeżenia (SSE/GET job), uzupełniane w trakcie ingestu. */
  trace?: IngestJobTrace | null;
};

export type DocumentChunk = {
  chunk_id: string;
  doc_id: string;
  title: string;
  page: number | null;
  page_end: number | null;
  section: string | null;
  path: string;
  kind: "text" | "table";
  text: string;
  content_hash: string;
  owner_id: string;
  group_ids: string[];
};

export type DocumentChunksResponse = {
  doc_id: string;
  items: DocumentChunk[];
  next_offset: number | null;
};

export type CatalogDocument = {
  doc_id: string;
  filename: string;
  title: string;
  content_hash: string;
  owner_id: string;
  group_ids: string[];
  storage_key: string;
  created_at: string;
  updated_at: string;
  deleted_at?: string | null;
};

export type DocumentVersionRecord = {
  version: number;
  job_id: string;
  ingested_at: string;
};

export type DocumentSummary = {
  document: CatalogDocument;
  ingest_status: string | null;
  job_id: string | null;
  version?: number;
  title: string;
  created_at: string;
  updated_at: string;
};

export type DocumentDetailResponse = DocumentSummary & {
  version_history?: DocumentVersionRecord[];
};

export type ReplaceVersionQueued = {
  doc_id: string;
  status: "queued";
  job_id: string;
  version: number;
  replaces_version?: number | null;
};

export type ReplaceVersionUnchanged = {
  doc_id: string;
  status: "unchanged";
};

export type ReplaceVersionResponse =
  ReplaceVersionQueued | ReplaceVersionUnchanged;

export type DocumentListResponse = {
  items: DocumentSummary[];
};

export type TrashDocumentResponse = {
  doc_id: string;
  deleted_at: string;
};

export type RestoreDocumentResponse = {
  doc_id: string;
  restored: boolean;
};

export type IngestStage = "parsing" | "chunking" | "indexing";

export type IngestStepMetrics = {
  pages?: number | null;
  tables?: number | null;
  chunks?: number | null;
};

export type IngestStepRecord = {
  stage: IngestStage;
  duration_ms: number;
  metrics: IngestStepMetrics;
  warnings: string[];
};

export type IngestJobTrace = {
  steps: IngestStepRecord[];
};

export type DocumentIngestResponse = {
  doc_id: string;
  job_id: string | null;
  status: string | null;
  trace: IngestJobTrace | null;
};
