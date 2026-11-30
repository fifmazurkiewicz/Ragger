import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentCatalogFeature } from "./DocumentCatalogFeature";
import type { DocumentSummary } from "../../api/types";

const sample: DocumentSummary[] = [
  {
    document: {
      doc_id: "doc-1",
      filename: "a.pdf",
      title: "Regulamin",
      content_hash: "a".repeat(64),
      owner_id: "local",
      group_ids: [],
      storage_key: "docs/doc-1.pdf",
      created_at: "2026-11-30T12:00:00Z",
      deleted_at: null,
    },
    ingest_status: "completed",
    job_id: "job-1",
  },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("DocumentCatalogFeature", () => {
  it("calls trash after confirm", () => {
    const onTrash = vi.fn();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(
      <DocumentCatalogFeature
        view="active"
        onViewChange={() => {}}
        items={sample}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={onTrash}
        onRestore={() => {}}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /do kosza/i }));
    expect(onTrash).toHaveBeenCalledWith("doc-1", "Regulamin");
    vi.restoreAllMocks();
  });

  it("switches to trash tab", () => {
    const onViewChange = vi.fn();
    render(
      <DocumentCatalogFeature
        view="active"
        onViewChange={onViewChange}
        items={[]}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={() => {}}
        onRestore={() => {}}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: /^Kosz$/i }));
    expect(onViewChange).toHaveBeenCalledWith("trash");
  });
});
