import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { DocumentIngestTracePanel } from "./DocumentIngestTracePanel";

describe("DocumentIngestTracePanel", () => {
  it("renders parsing step", () => {
    render(
      <DocumentIngestTracePanel
        loading={false}
        error={null}
        ingest={{
          doc_id: "d1",
          job_id: "j1",
          status: "completed",
          trace: {
            steps: [
              {
                stage: "parsing",
                duration_ms: 42,
                metrics: { pages: 3, tables: 1, chunks: null },
                warnings: ["warn-a"],
              },
            ],
          },
        }}
      />,
    );
    expect(screen.getByText(/Docling/)).toBeTruthy();
    expect(screen.getByText(/42 ms/)).toBeTruthy();
    expect(screen.getByText("warn-a")).toBeTruthy();
  });
});
