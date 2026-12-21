import { describe, expect, it } from "vitest";
import { ingestErrorLabel, ingestQueueHint } from "./ingestLabels";

describe("ingestQueueHint", () => {
  const base = {
    job_id: "j",
    batch_id: "b",
    doc_id: "d",
    chunks_count: 0,
    error_code: null,
    created_at: "t",
    updated_at: "t",
  } as const;

  it("describes queue position", () => {
    expect(
      ingestQueueHint({ ...base, status: "queued", queue_position: 2 }),
    ).toBe("W kolejce — pozycja 2");
    expect(
      ingestQueueHint({ ...base, status: "queued", queue_position: 1 }),
    ).toBe("W kolejce — następny na start");
  });

  it("returns null when not queued", () => {
    expect(ingestQueueHint({ ...base, status: "parsing" })).toBeNull();
  });
});

describe("ingestErrorLabel", () => {
  it("labels cancelled", () => {
    expect(ingestErrorLabel("cancelled")).toBe("Ingest anulowany.");
  });
});

describe("ingestErrorLabel docx", () => {
  it("explains a rejected DOCX", () => {
    expect(ingestErrorLabel("invalid_docx")).toMatch(/DOCX/);
  });
});
