import { describe, expect, it } from "vitest";
import type { DocumentChunk } from "../../api/types";
import { aggregateDocumentChunks } from "./documentChunkAggregates";

const base: Omit<
  DocumentChunk,
  "chunk_id" | "kind" | "text" | "page" | "section"
> = {
  doc_id: "d",
  title: "T",
  page_end: null,
  path: "/",
  content_hash: "h",
  owner_id: "o",
  group_ids: [],
};

describe("aggregateDocumentChunks", () => {
  it("returns zeros for empty", () => {
    expect(aggregateDocumentChunks([]).total).toBe(0);
  });

  it("counts kinds and pages", () => {
    const chunks: DocumentChunk[] = [
      {
        ...base,
        chunk_id: "1",
        kind: "text",
        text: "abcd",
        page: 1,
        section: "A",
      },
      {
        ...base,
        chunk_id: "2",
        kind: "table",
        text: "xy",
        page: 2,
        section: "A",
      },
    ];
    const s = aggregateDocumentChunks(chunks);
    expect(s.total).toBe(2);
    expect(s.textCount).toBe(1);
    expect(s.tableCount).toBe(1);
    expect(s.pageSpan).toBe(2);
    expect(s.sectionCount).toBe(1);
  });
});
