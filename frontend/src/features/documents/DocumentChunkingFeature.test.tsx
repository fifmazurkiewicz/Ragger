import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DocumentChunkingFeature } from "./DocumentChunkingFeature";

describe("DocumentChunkingFeature", () => {
  it("shows structural profile as available", () => {
    render(
      <DocumentChunkingFeature
        activeDocId="doc-1"
        activeDocCompleted
        stats={{
          total: 2,
          textCount: 1,
          tableCount: 1,
          pageSpan: 1,
          sectionCount: 1,
          totalTokensEst: 10,
          avgTokensEst: 5,
          maxTokensEst: 6,
        }}
        statsLoading={false}
        ingestChunkCount={2}
        activeProfile="structural"
        onProfileChange={vi.fn()}
      />,
    );
    expect(screen.getByText(/Strukturalny/)).toBeTruthy();
    expect(screen.getByText(/Chunki łącznie/)).toBeTruthy();
  });
});
