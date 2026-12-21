import type { DocumentChunk, DocumentIngestResponse } from "../../api/types";
import { estimateTokenCount } from "./chunkStats";

export type DocumentChunkAggregate = {
  total: number;
  textCount: number;
  tableCount: number;
  pageSpan: number;
  sectionCount: number;
  totalTokensEst: number;
  avgTokensEst: number;
  maxTokensEst: number;
};

export function aggregateDocumentChunks(
  chunks: DocumentChunk[],
): DocumentChunkAggregate {
  if (chunks.length === 0) {
    return {
      total: 0,
      textCount: 0,
      tableCount: 0,
      pageSpan: 0,
      sectionCount: 0,
      totalTokensEst: 0,
      avgTokensEst: 0,
      maxTokensEst: 0,
    };
  }
  let textCount = 0;
  let tableCount = 0;
  let totalTokensEst = 0;
  let maxTokensEst = 0;
  const pages = new Set<number>();
  const sections = new Set<string>();
  for (const chunk of chunks) {
    if (chunk.kind === "table") tableCount += 1;
    else textCount += 1;
    if (chunk.page != null) pages.add(chunk.page);
    if (chunk.section?.trim()) sections.add(chunk.section.trim());
    const tokens = estimateTokenCount(chunk.text);
    totalTokensEst += tokens;
    maxTokensEst = Math.max(maxTokensEst, tokens);
  }
  return {
    total: chunks.length,
    textCount,
    tableCount,
    pageSpan: pages.size,
    sectionCount: sections.size,
    totalTokensEst,
    avgTokensEst: Math.round(totalTokensEst / chunks.length),
    maxTokensEst,
  };
}

export function ingestTraceChunkCount(
  ingest: DocumentIngestResponse | null,
): number | null {
  const step = ingest?.trace?.steps.find((s) => s.stage === "chunking");
  return step?.metrics.chunks ?? null;
}
