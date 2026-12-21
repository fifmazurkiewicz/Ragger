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
      updated_at: "2026-11-30T12:00:00Z",
      deleted_at: null,
    },
    ingest_status: "completed",
    job_id: "job-1",
    version: 1,
    title: "Regulamin",
    created_at: "2026-11-30T12:00:00Z",
    updated_at: "2026-11-30T12:00:00Z",
  },
];

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const listTargetProps = {
  listTarget: "all" as const,
  onListTargetChange: () => {},
};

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
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{}}
        {...listTargetProps}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /do kosza/i }));
    expect(onTrash).toHaveBeenCalledWith("doc-1", "Regulamin");
    vi.restoreAllMocks();
  });

  it("shows placement column for private and group documents", () => {
    const items: DocumentSummary[] = [
      sample[0],
      {
        ...sample[0],
        document: {
          ...sample[0].document,
          doc_id: "doc-2",
          group_ids: ["g-hr"],
        },
      },
    ];
    render(
      <DocumentCatalogFeature
        view="active"
        onViewChange={() => {}}
        items={items}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{}}
        catalogGroupNames={{ "g-hr": "HR" }}
        {...listTargetProps}
      />,
    );
    expect(screen.getByRole("cell", { name: "Mój katalog" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Grupa: HR" })).toBeTruthy();
  });

  it("shows chunk count for completed documents", () => {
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
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{ "doc-1": 42 }}
        {...listTargetProps}
      />,
    );
    expect(screen.getByRole("columnheader", { name: /chunki/i })).toBeTruthy();
    expect(screen.getByText("42")).toBeTruthy();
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
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{}}
        {...listTargetProps}
      />,
    );
    fireEvent.click(screen.getByRole("tab", { name: /^Kosz$/i }));
    expect(onViewChange).toHaveBeenCalledWith("trash");
  });

  it("calls purge after confirm on trash tab", () => {
    const onPurge = vi.fn();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const trashed: DocumentSummary[] = [
      {
        ...sample[0]!,
        document: {
          ...sample[0]!.document,
          deleted_at: "2026-11-29T12:00:00Z",
        },
      },
    ];
    render(
      <DocumentCatalogFeature
        view="trash"
        onViewChange={() => {}}
        items={trashed}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={onPurge}
        onReplace={() => {}}
        catalogChunkCounts={{}}
        {...listTargetProps}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /usuń na stałe/i }));
    expect(onPurge).toHaveBeenCalledWith("doc-1", "Regulamin");
  });

  it("calls onReplace when a file is chosen", () => {
    const onReplace = vi.fn();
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
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={() => {}}
        onReplace={onReplace}
        catalogChunkCounts={{}}
        {...listTargetProps}
      />,
    );
    fireEvent.click(
      screen.getByRole("button", { name: /zastąp nową wersją/i }),
    );
    const input = screen.getByTestId(
      "catalog-replace-file",
    ) as HTMLInputElement;
    const file = new File(["%PDF"], "next.pdf", { type: "application/pdf" });
    fireEvent.change(input, { target: { files: [file] } });
    expect(onReplace).toHaveBeenCalledWith("doc-1", file);
  });

  it("changes catalog list target", () => {
    const onListTargetChange = vi.fn();
    render(
      <DocumentCatalogFeature
        view="active"
        onViewChange={() => {}}
        listTarget="all"
        onListTargetChange={onListTargetChange}
        items={[]}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{}}
      />,
    );
    fireEvent.click(screen.getByRole("radio", { name: /dokumenty grup/i }));
    expect(onListTargetChange).toHaveBeenCalledWith("group");
  });

  it("shows empty catalog copy when the active list has no documents", () => {
    render(
      <DocumentCatalogFeature
        view="active"
        onViewChange={() => {}}
        items={[]}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{}}
        {...listTargetProps}
      />,
    );
    expect(
      screen.getByText("Brak dokumentów — wgraj PDF lub DOCX powyżej."),
    ).toBeTruthy();
  });

  it("shows empty trash copy when the trash list has no documents", () => {
    render(
      <DocumentCatalogFeature
        view="trash"
        onViewChange={() => {}}
        items={[]}
        loading={false}
        error={null}
        activeDocId={null}
        busyDocId={null}
        onRefresh={() => {}}
        onSelect={() => {}}
        onTrash={() => {}}
        onRestore={() => {}}
        onPurge={() => {}}
        onReplace={() => {}}
        catalogChunkCounts={{}}
        {...listTargetProps}
      />,
    );
    expect(screen.getByText("Kosz jest pusty.")).toBeTruthy();
  });
});
