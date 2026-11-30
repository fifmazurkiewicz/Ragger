import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { IngestStatusPanel } from "./IngestStatusPanel";

const queued = {
  job_id: "job-1",
  batch_id: "b",
  doc_id: "d",
  status: "queued" as const,
  chunks_count: 0,
  error_code: null,
  created_at: "t",
  updated_at: "t",
  queue_position: 2,
  cancel_requested: false,
};

describe("IngestStatusPanel (ING-11, ING-08)", () => {
  it("shows queue position and cancel", () => {
    const onCancel = vi.fn();
    render(
      <IngestStatusPanel
        filename="wait.pdf"
        status={queued}
        selected={false}
        onSelect={() => {}}
        onCancel={onCancel}
      />,
    );
    expect(screen.getByText(/pozycja 2/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Anuluj ingest" }));
    expect(onCancel).toHaveBeenCalled();
  });

  it("lists ingest trace warnings from SSE job", () => {
    render(
      <IngestStatusPanel
        filename="scan.pdf"
        status={{
          ...queued,
          status: "indexing",
          queue_position: null,
          trace: {
            steps: [
              {
                stage: "parsing",
                duration_ms: 100,
                metrics: { pages: 3 },
                warnings: [
                  "3 stron(y) bez warstwy tekstu — rozważ OCR w benchu",
                ],
              },
            ],
          },
        }}
        selected={false}
        onSelect={() => {}}
      />,
    );
    expect(
      screen.getByRole("list", { name: "Ostrzeżenia ingestu" }),
    ).toBeTruthy();
    expect(screen.getByText(/bez warstwy tekstu/)).toBeTruthy();
  });
});
