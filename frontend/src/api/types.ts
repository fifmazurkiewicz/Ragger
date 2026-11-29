/** Typy zgodne z docs/api/search.openapi.yaml (szkic SH-04). */

export type SearchRequest = {
  query: string;
  scope?: { group_ids?: string[]; doc_ids?: string[] };
  top_k?: number;
  include_stages?: boolean;
};

export type StagePos = {
  rank: number | null;
  score: number | null;
};

export type Stages = {
  bm25?: StagePos;
  knn?: StagePos;
  rrf?: StagePos;
};

export type Fragment = {
  rank: number;
  chunk_id: string;
  doc_id: string;
  title: string;
  page: number;
  page_end?: number | null;
  section?: string | null;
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
    | "drex_skipped"
    | "rerank_skipped"
  >;
  results: Fragment[];
  timings_ms: Record<string, number>;
};

export type DocumentUploadItem = {
  filename: string;
  doc_id: string;
  version: number;
  status: "queued" | "rejected" | "unchanged";
  job_id?: string;
};

export type DocumentUploadResponse = {
  batch_id: string;
  items: DocumentUploadItem[];
};

export type IngestJobStatus = {
  job_id: string;
  doc_id: string;
  filename: string;
  status: "queued" | "processing" | "completed" | "failed";
  progress: number;
  step?: string;
  error?: string;
};

export type DocumentChunk = {
  chunk_id: string;
  page: number;
  section: string | null;
  text: string;
  tokens: number;
};

export type DocumentChunksResponse = {
  doc_id: string;
  title: string;
  chunks: DocumentChunk[];
};
